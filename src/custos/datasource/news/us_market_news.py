"""0905 / 1700 共用的「美股重要动态」筛选与渲染（v0.640）。

只消费当日已落盘的规范化新闻，不新增网络请求。脚本负责北京时间窗口、重要性、
跨源去重与行业影响；不调用 LLM，不改变任何交易权限。无重要新增与源不可用分开。
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from custos.core.paths import CN_TZ, DATA, RSS_FILTER_CONFIG_FILE, read_json_or
from custos.core.runtime_guards import previous_confirmed_trading_day
from custos.datasource.news.cls_priority import cls_collection_issue, render_cls_article
from custos.datasource.news.industry_news import impact_narrative, industry_assessment

INDEX_TERMS = (
    "纳斯达克",
    "纳指",
    "标普500",
    "道琼斯",
    "道指",
    "费城半导体",
    "纳斯达克中国金龙",
)
COMPANIES = (
    "英伟达",
    "特斯拉",
    "苹果",
    "微软",
    "谷歌",
    "亚马逊",
    "Meta",
    "AMD",
    "博通",
    "台积电",
    "奈飞",
    "英特尔",
    "Anthropic",
    "SpaceX",
)
MOVES = (
    "收涨",
    "收跌",
    "大涨",
    "大跌",
    "涨超",
    "跌超",
    "涨幅",
    "跌幅",
    "上涨",
    "下跌",
    "走强",
    "走弱",
    "高开",
    "低开",
    "跳水",
    "反弹",
    "回升",
    "创新高",
    "创新低",
    "收高",
    "收低",
    "翻红",
    "转涨",
    "转跌",
    "累涨",
    "累跌",
    "涨",
    "跌",
)
MACRO_TERMS = (
    "加息",
    "降息",
    "利率",
    "通胀",
    "CPI",
    "PPI",
    "非农",
    "就业",
    "逆回购",
    "缩表",
    "货币政策",
    "国债收益率",
    "资本方案",
)
FORECAST_TERMS = ("看好", "预计", "预测", "有望", "建议", "或将")


def _movement(title: str) -> bool:
    return any(word in title for word in MOVES)


def _noise(title: str) -> bool:
    """排除标普中国 A 股等非美国证券；真正同时提到美股的内容不排除。"""
    return any(word in title for word in ("标普中国", "中国A股")) and not any(
        word in title for word in ("美股", "美国", "纳斯达克", "道琼斯")
    )


def _percent_bonus(title: str) -> float:
    values = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*%", title)]
    return min(10.0, max(values, default=0.0))


def _index_score(title: str) -> float | None:
    if _noise(title) or not _movement(title):
        return None
    if "美股收盘" in title:
        return 100.0 + _percent_bonus(title)
    known_index = any(term in title for term in INDEX_TERMS)
    actual_marker = any(
        term in title
        for term in (
            "盘前",
            "盘中",
            "期指",
            "期货",
            "现涨",
            "现跌",
            "开盘",
            "高开",
            "低开",
            "收涨",
            "收跌",
            "大涨",
            "大跌",
        )
    )
    if known_index:
        if any(term in title for term in FORECAST_TERMS) and not actual_marker:
            return None
        return 70.0 + (8.0 if "费城半导体" in title else 0.0) + _percent_bonus(title)
    if "美股" in title and actual_marker:
        # 纯机构预测不是当前涨跌事实；带盘前/收盘等事实标记的复合标题仍可保留。
        if any(term in title for term in FORECAST_TERMS) and not any(
            term in title for term in ("盘前", "盘中", "收盘", "期指", "期货")
        ):
            return None
        return 65.0 + _percent_bonus(title)
    return None


def _company_score(title: str) -> float | None:
    if _noise(title):
        return None
    for company in COMPANIES:
        # 公司名后同一句内必须出现价格动作，避免「特斯拉演示…机器人 ETF 上涨」误配。
        pattern = re.escape(company) + r"[^，。；]{0,20}?(?:" + "|".join(MOVES) + ")"
        if re.search(pattern, title, re.I):
            return 55.0 + _percent_bonus(title)
    return None


def _macro_score(title: str) -> float | None:
    if _noise(title):
        return None
    # 只认美联储；地区联储须有明确美国语境，不能把澳洲联储等其他国家央行混入。
    fed = "美联储" in title or ("联储" in title and "美国" in title)
    if fed and any(term in title for term in MACRO_TERMS):
        return 70.0 + _percent_bonus(title)
    if "美元指数" in title and _movement(title):
        return 65.0 + _percent_bonus(title)
    if ("美债" in title or "美国国债" in title) and (
        _movement(title) or "收益率" in title
    ):
        return 65.0 + _percent_bonus(title)
    return None


def _candidate(row: dict[str, Any]) -> tuple[str, float] | None:
    title = str(row.get("title") or "").strip()
    if not title:
        return None
    if "美股收盘" in title:
        return "美股收盘", 100.0 + _percent_bonus(title)
    macro = _macro_score(title)
    if macro is not None:
        return "美联储与宏观", macro
    company = _company_score(title)
    if company is not None:
        return "科技巨头", company
    index = _index_score(title)
    if index is not None:
        return "指数与行业涨跌", index
    return None


def _event_key(title: str) -> str:
    """同一宏观事件跨媒体只留一条；其他内容按规范化标题精确去重。"""
    fed = re.search(
        r"美联储.*?(\d{1,2})月.*?(加|降)息\s*(\d+(?:\.\d+)?)\s*个基点.*?([\d.]+)\s*%",
        title,
    )
    if fed:
        return "fed:" + ":".join(fed.groups())
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", title.lower())


def _local_time(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=CN_TZ)
    return parsed.astimezone(CN_TZ)


def _impact(row: dict[str, Any], category: str, cfg: dict[str, Any]) -> str:
    text = f"{row.get('title') or ''} {row.get('summary') or ''}".lower()
    themes = [
        theme
        for theme, words in (cfg.get("theme_keywords") or {}).items()
        if any(str(word).lower() in text for word in words)
    ]
    assessed = industry_assessment(
        themes=themes, category=str(row.get("category") or ""), text=text, cfg=cfg
    )
    if assessed["matched_industries"]:
        names = "、".join(assessed["matched_industries"])
        return f"{names}：{impact_narrative({**row, **assessed})}"
    if category == "美联储与宏观":
        return "全球风险偏好与成长板块估值；仅作信息分析，不改变交易权限"
    return "A 股同行业与科技成长情绪映射；仅作信息分析，不改变交易权限"


def _window(day: str, session: str) -> tuple[datetime | None, datetime | None]:
    if session == "1700":
        start = datetime.fromisoformat(f"{day}T08:50:00").replace(tzinfo=CN_TZ)
        end = datetime.fromisoformat(f"{day}T17:00:00").replace(tzinfo=CN_TZ)
        return start, end
    if session != "0905":
        raise ValueError(f"不支持的美股报告时点: {session}")
    previous = previous_confirmed_trading_day(day)
    if not previous:
        return None, None
    return (
        datetime.fromisoformat(f"{previous}T17:00:00").replace(tzinfo=CN_TZ),
        datetime.fromisoformat(f"{day}T08:50:00").replace(tzinfo=CN_TZ),
    )


def build_us_market_report(
    day: str,
    session: str,
    *,
    rows: list[dict[str, Any]] | None = None,
    news_path: Path | None = None,
    max_items: int = 5,
) -> dict[str, Any]:
    """构造单时点小节数据；测试可直接注入 rows，生产只读 normalized JSON。"""
    start, end = _window(day, session)
    issue = cls_collection_issue(day)
    if rows is None:
        path = (
            news_path
            or DATA / "news" / "rss" / "normalized" / f"{day}_rss_evidence.json"
        )
        rows = read_json_or(path, None)
    if not isinstance(rows, list):
        return {
            "date": day,
            "session": session,
            "status": "unavailable",
            "reason": "normalized_news_unavailable",
            "window_start": start.isoformat() if start else None,
            "window_end": end.isoformat() if end else None,
            "collection_issue": issue,
            "items": [],
        }
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        selected = _candidate(row)
        local = _local_time(row.get("published_at"))
        if selected is None or local is None:
            continue
        if start is None or end is None or not (start <= local <= end):
            continue
        category, score = selected
        title = str(row.get("title") or "").strip()
        key = _event_key(title)
        source_id = str(row.get("source_id") or "unknown")
        source_name = str(row.get("source_name") or source_id)
        if key not in grouped:
            grouped[key] = {
                **row,
                "title": title,
                "published_at": local.isoformat(timespec="seconds"),
                "category": category,
                "importance_score": score,
                "source_ids": {source_id},
                "source_names": {source_name},
            }
            continue
        current = grouped[key]
        current["source_ids"].add(source_id)
        current["source_names"].add(source_name)
        if (score, local.isoformat(), source_id == "cls_telegraphs") > (
            current["importance_score"],
            current["published_at"],
            current.get("source_id") == "cls_telegraphs",
        ):
            sources = (current["source_ids"], current["source_names"])
            grouped[key] = {
                **row,
                "title": title,
                "published_at": local.isoformat(timespec="seconds"),
                "category": category,
                "importance_score": score,
                "source_ids": sources[0],
                "source_names": sources[1],
            }
    items = list(grouped.values())
    items.sort(
        key=lambda item: (item["importance_score"], item["published_at"]),
        reverse=True,
    )
    cfg = read_json_or(RSS_FILTER_CONFIG_FILE, {})
    for item in items:
        item["source_ids"] = sorted(item["source_ids"])
        item["source_names"] = sorted(item["source_names"])
        item["source_count"] = len(item["source_ids"])
        item["impact"] = _impact(item, item["category"], cfg)
    return {
        "date": day,
        "session": session,
        "status": "degraded" if issue else "ok",
        "window_start": start.isoformat() if start else None,
        "window_end": end.isoformat() if end else None,
        "collection_issue": issue,
        "candidate_count": len(items),
        "items": items[: max(0, max_items)],
    }


def render_us_market_news(
    lines: list[str],
    day: str,
    *,
    session: str,
    report: dict[str, Any] | None = None,
) -> None:
    """就地追加同一小节；0905 / 1700 不各写一份表格模板。"""
    report = report or build_us_market_report(day, session)
    lines += [
        "",
        "### 美股重要动态",
        "",
        f"> 窗口：{report.get('window_start') or '待确认'}～{report.get('window_end') or '待确认'}（北京时间）；最多展示 5 条，不影响交易权限。",
        "",
    ]
    if report.get("collection_issue"):
        lines.append(f"- ⚠️ {report['collection_issue']}。")
    if report.get("status") == "unavailable":
        lines.append("- 美股规范化消息源不可用，本节不作空窗推断。")
        return
    items = report.get("items") or []
    if not items:
        lines.append("- 当前窗口无符合重要性门槛的新增美股动态。")
        return
    lines += [
        "| 时间 | 动态 | 行业影响 |",
        "|---|---|---|",
    ]
    for row in items:
        local = _local_time(row.get("published_at"))
        time_text = local.strftime("%m-%d %H:%M") if local else "待确认"
        title = str(row.get("title") or "待确认").replace("|", "／")
        impact = str(row.get("impact") or "待确认").replace("|", "／")
        source = "、".join(row.get("source_names") or [])
        lines.append(
            f"| {time_text} | {render_cls_article({**row, 'title': title})}"
            f"<br>{source} | {impact} |"
        )
