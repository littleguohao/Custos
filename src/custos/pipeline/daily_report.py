# -*- coding: utf-8 -*-
"""Render the unified daily report from structured ChiefDecision.

ChiefDecision is the only final-action authority. Upstream market, sector and
position artifacts may add evidence, but cannot override its permissions.
"""

from __future__ import annotations
import argparse, math
from datetime import datetime
from pathlib import Path
from typing import Any


from custos.datasource.news.premarket_intel_schema import (
    validate_premarket_intelligence,
)
from custos.datasource.news.cls_priority import cls_collection_issue, render_cls_article
from custos.datasource.news.us_market_news import render_us_market_news

from custos.core.paths import DATA, PLANS, REVIEW_DIR, REVIEWS, cn_now, daily_report_dir
from custos.core.paths import read_json as load
from custos.core.code_utils import bare_code, fnum
from custos.core import report_audit
from custos.core.runtime_guards import previous_confirmed_trading_day

# 2026-08-07 架构审查：这两个访问器已移到 `news/premarket_intel_schema`——
# 它们读的是 `data/news/premarket/`，而 `news/postclose_news_digest`
# 也要用；放在本模块（根层报告生成器）里会让 news/（L1）反向依赖根层。
from custos.datasource.news.premarket_intel_schema import (  # noqa: E402
    load_premarket_intelligence,
    premarket_intelligence_path,
)
from custos.core.paths import positions_file  # noqa: E402  v0.627 单一定义

PLAN = PLANS
# 前日 final_review.json 的新落点（v0.179 起 data/review/，与报告分层）——模块常量，
# 测试 monkeypatch 改道 tmp；直接读 paths.REVIEW_DIR 会绕过改道、读真实 data/。
REVIEW_JSON_DIR = REVIEW_DIR
WEEKDAY = "一二三四五六日"


def clean(v: Any, d="待确认"):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return d
    s = str(v).strip()
    return s if s else d


def code(v: Any):
    return bare_code(v)


def num(v: Any, digits=2):
    try:
        return f"{float(v):,.{digits}f}"
    except (TypeError, ValueError):
        return "待确认"


def pct_point(v: Any):
    try:
        return f"{float(v):+.2f}%"
    except (TypeError, ValueError):
        return "待确认"


def premarket_schema_note(check: dict[str, Any]) -> str:
    # schema 不合规时的降级标注,插在 2.1 节首行,让情报失效在报告中显式可见
    if check.get("valid"):
        return ""
    return f"> ⚠️ 盘前情报 schema 不合规（{'；'.join(check.get('errors') or ['未知'])}），已降级为 RSS 候选展示"


def premarket_schema_marker(check: dict[str, Any]) -> str:
    # 第 7 节"盘前情报"行的 schema 状态标记;valid 且无 warnings 时为空串,输出逐字不变
    if not check.get("valid"):
        return f"（schema invalid: {'；'.join(check.get('errors') or ['未知'])}）"
    if check.get("warnings"):
        return f"（schema warnings: {len(check['warnings'])}）"
    return ""


def previous_review(day: str) -> dict[str, Any]:
    candidates = []
    # v0.179 起 .json 机器接口落 data/review/（glob 后缀 *_final_review.json，
    # 新路径优先）；找不到再回退 reports/daily/ 旧位置——历史产物不搬，
    # 搬目录次日读前一交易日预案不能断。
    for path in REVIEW_JSON_DIR.glob("*_final_review.json"):
        file_day = path.name[:10]
        if file_day < day:
            candidates.append((file_day, path))
    if not candidates:
        review_dir = REVIEWS / "daily"
        # 旧位置回退：{day}/{day}_1700_final_review.json + 旧名 {day}_final_review.json
        # （2026-08-29 文件名带时点标记前）+ 旧平铺 *_final_review.json（迁移期兼容，
        # 读历史日前一批是旧布局）——glob 后缀 *_final_review.json 对新旧名都命中，
        # 同一文件会被两种模式各命中一次的形态不存在，放心并集。
        for path in list(review_dir.glob("*/*_final_review.json")) + list(
            review_dir.glob("*_final_review.json")
        ):
            file_day = path.name[:10]
            if file_day < day:
                candidates.append((file_day, path))
    return load(max(candidates)[1], {}) if candidates else {}


def direction_label(v: Any) -> str:
    s = str(v or "").lower()
    if s in {"positive", "bullish", "利好"}:
        return "利好"
    if s in {"negative", "bearish", "利空"}:
        return "利空"
    if s in {"neutral", "中性"}:
        return "中性"
    if s in {"mixed", "divergent", "分化"}:
        return "分化"
    return "待确认"


def fallback_rss_events(day: str) -> list[dict[str, Any]]:
    # relevance_score = 信源/主题 + 新闻热度 + 重点行业影响（不读取持仓代码），
    # 按 >=60 排序取 top3；只作候选风险证据，不放宽交易权限。
    path = DATA / "news" / "rss" / "filtered" / f"{day}_premarket_rss_candidates.json"
    items = load(path, [])
    ranked = sorted(
        items, key=lambda x: int(x.get("relevance_score") or 0), reverse=True
    )
    selected = []
    for item in ranked:
        if int(item.get("relevance_score") or 0) >= 60:
            selected.append(
                {
                    "published_at": item.get("published_at"),
                    "title": item.get("title"),
                    "direction": item.get("direction"),
                    "impact": "仅作候选风险证据",
                    "source": item.get("source_name"),
                    "quality": item.get("quality", "candidate"),
                }
            )
    return selected[:3]


def _gather_inputs(day: str, cal_day: str) -> dict[str, Any]:
    """输入装载段：ChiefDecision/市场/前次复盘/盘前情报。

    模块级常量 DATA/REVIEWS 与被 monkeypatch 的访问器一律**运行时**读取，
    不得在函数默认值里捕获。

    双口径：`day`=数据日（chief/技术/前次复盘——休市模式下回退到最近已确认交易日）；
    `cal_day`=日历日（隔夜情报/RSS/海外行情按它取——休市日早晨的新消息正是报告价值）。
    交易日两者相等。
    """
    chief = load(DATA / "decisions" / f"{day}_chief_decision.json", {})
    market = load(DATA / "market" / f"{cal_day}_market_timing_input.json", {})
    prior = previous_review(day)
    prior_day = prior.get("date", "待确认")
    intel_path = premarket_intelligence_path(cal_day)
    intel = load_premarket_intelligence(cal_day)
    intel_check = (
        validate_premarket_intelligence(intel)
        if intel_path
        else {"valid": True, "errors": [], "warnings": []}
    )
    if not intel_check["valid"]:
        intel = {}
    market_events = intel.get("market_events") or fallback_rss_events(cal_day)
    holding_events = intel.get("holding_events") or []
    # v0.599：报告头部与 RSS 实际过滤一致；上一交易日不能由“最近复盘日”代替。
    news_previous_day = previous_confirmed_trading_day(cal_day) or prior_day
    window_start = f"{news_previous_day}T17:00:00+08:00"
    window_end = f"{cal_day}T08:50:00+08:00"
    # v0.587：重点栏目直接进 0905 正式报告，不依赖 LLM 是否写入情报。
    cls_priority_path = (
        DATA
        / "news"
        / "rss"
        / "filtered"
        / f"{cal_day}_premarket_rss_topic_clusters.json"
    )
    cls_priority_articles = (
        load(cls_priority_path, {}).get("cls_priority_articles") or []
    )
    # 可审计块（原待办 #29，已实现）：本报告实际读过的输入；盘前情报缺失时也登记为缺失项
    audit_inputs = [
        DATA / "decisions" / f"{day}_chief_decision.json",
        DATA / "market" / f"{cal_day}_market_timing_input.json",
        positions_file(DATA / "trades"),
        intel_path
        or (DATA / "news" / "premarket" / f"{cal_day}_premarket_intelligence.json"),
        cls_priority_path,
        DATA / "news" / "rss" / "normalized" / f"{cal_day}_rss_evidence.json",
    ]
    return {
        "chief": chief,
        "market": market,
        "positions": load(positions_file(DATA / "trades"), []),
        "positions_available": (positions_file(DATA / "trades")).exists(),
        "prior": prior,
        "intel_path": intel_path,
        "intel_check": intel_check,
        "market_events": market_events,
        "holding_events": holding_events,
        "quality": chief.get("market_quality", {}),
        "freshness": chief.get("position_freshness", {}),
        "window_start": window_start,
        "window_end": window_end,
        "market_outlook": (
            intel.get("market_outlook")
            if isinstance(intel.get("market_outlook"), dict)
            else None
        ),
        "cls_priority_articles": cls_priority_articles,
        "cls_priority_available": cls_priority_path.exists(),
        "audit_inputs": audit_inputs,
    }


def _section_market_outlook(outlook: dict[str, Any]) -> list[str]:
    """§2.3 跨平台热点与 A 股刺激方向研判（v0.256）。

    0850 LLM 在「窗口内全量消息 + 主题×来源确定性聚类」上的分析层。
    ⚠️ 信息研判**仅供参考**：不进入、也不放宽任何交易权限（权限以 §1 总控为准）。
    """
    stimulus = [s for s in (outlook.get("stimulus") or []) if isinstance(s, dict)]
    lines = [
        "",
        "### 2.3 跨平台热点与A股刺激方向研判",
        "",
        "> LLM 基于窗口内全量消息与跨平台重叠聚类的研判，**仅供参考**，不构成交易权限依据。",
        "",
    ]
    if outlook.get("summary"):
        lines += [f"- 总体研判：{clean(outlook.get('summary'))}", ""]
    if stimulus:
        lines += [
            "| 主题/热点 | 重叠平台 | 方向 | 刺激对象 | 强度 | 依据 |",
            "|---|---|---|---|---|---|",
        ]
        for s in stimulus:
            srcs = [str(x) for x in (s.get("sources") or [])]
            lines.append(
                f"| {clean(s.get('theme'))} | {'、'.join(srcs) if srcs else '-'} "
                f"| {direction_label(s.get('direction'))} "
                f"| {clean(s.get('beneficiaries'))} | {clean(s.get('strength'))} "
                f"| {clean(s.get('rationale'))} |"
            )
    else:
        lines.append("- 窗口内未发现值得标注的跨平台重叠热点。")
    if outlook.get("risks"):
        lines += ["", f"- 风险提示：{clean(outlook.get('risks'))}"]
    return lines


def _section_cls_priority(
    articles: list[dict[str, Any]], available: bool, collection_issue: str = ""
) -> list[str]:
    """§2.4 财联社重点栏目：只展示盘前新增文章的标题链接；采集失败不得写成无新增。"""
    lines = [
        "",
        "### 2.4 财联社重点栏目（文章链接）",
        "",
        "> 窗口为前一交易日 17:00～当日 08:50，并排除前次 1700 已收录文章；点击标题查看原文，不影响交易权限。",
        "",
    ]
    if collection_issue:
        lines.append(f"- ⚠️ {collection_issue}。")
    if not available:
        lines.append("- 重点栏目材料缺失：当日 `premarket_rss_topic_clusters` 未生成。")
        return lines
    if not articles:
        if not collection_issue:
            lines.append(
                "- 盘前窗口内无新增财联社重点栏目（已排除上一交易日 1700 收录文章）。"
            )
        return lines

    def cell(value) -> str:
        return clean(value).replace("|", "／").replace("\n", " ")

    lines += [
        "| 栏目 | 时间 | 文章链接 |",
        "|---|---|---|",
    ]
    for row in articles:
        lines.append(
            f"| {cell(row.get('cls_priority'))} | {cell(row.get('published_at'))} "
            f"| {render_cls_article(row)} |"
        )
    return lines


def current_position_text(
    positions: list[dict[str, Any]],
    prior: dict[str, Any],
    positions_available: bool,
) -> str:
    """现有仓位只展示完整比例；缺账户权益时不得把空值合计成 0。"""
    current_rows = [x for x in positions if isinstance(x, dict)]
    if positions_available and isinstance(positions, list) and not positions:
        return "0.0%（空仓）"
    current_values = [fnum(x.get("仓位占比")) for x in current_rows]
    if current_rows and all(x is not None for x in current_values):
        return f"{sum(x for x in current_values if x is not None):.1%}（当前持仓快照）"

    prior_rows = [
        x for x in (prior.get("revalued_positions") or []) if isinstance(x, dict)
    ]
    prior_values = [fnum(x.get("position_pct")) for x in prior_rows]
    if prior_rows and all(x is not None for x in prior_values):
        prior_day = clean(prior.get("date"))
        return f"{sum(x for x in prior_values if x is not None):.1%}（{prior_day} 收盘重估）"

    count = len(current_rows or prior_rows)
    detail = f"{count} 只持仓，" if count else ""
    return f"待确认（{detail}缺账户权益或仓位占比）"


def _section_core_conclusion(
    chief: dict[str, Any],
    positions: list[dict[str, Any]],
    prior: dict[str, Any],
    positions_available: bool,
) -> list[str]:
    """§1 只保留攻防、建议仓位和现有仓位，不夹带评分与权限明细。"""
    return [
        "## 1. 今日核心结论",
        "",
        f"- 攻防方向：**{chief.get('market_state', '未知')}**",
        f"- 总仓位建议：**{chief.get('total_position_range', '待确认')}**",
        f"- 现有仓位：**{current_position_text(positions, prior, positions_available)}**",
    ]


def _market_direction_rank(event: dict[str, Any]) -> int:
    """市场消息按利多→中性→利空排序；分化和待确认归入中性组。"""
    label = direction_label(event.get("direction"))
    if label == "利好":
        return 0
    if label == "利空":
        return 2
    return 1


def _section_overnight_news(
    market_events: list[dict[str, Any]],
    holding_events: list[dict[str, Any]],
    intel_check: dict[str, Any],
    market_outlook: dict[str, Any] | None = None,
    cls_priority_articles: list[dict[str, Any]] | None = None,
    cls_priority_available: bool = False,
    cls_collection_issue_text: str = "",
) -> list[str]:
    """§2 市场消息分组排序，持仓消息仍由独立持仓事件源渲染。"""
    lines = [
        "",
        "## 2. 隔夜重大消息与持仓公告",
        "",
        "### 2.1 市场重大消息",
        "",
    ]
    schema_note = premarket_schema_note(intel_check)
    if schema_note:
        lines += [schema_note, ""]
    lines += [
        "| 时间 | 事件 | 方向 | 对A股/持仓的影响 | 来源/质量 |",
        "|---|---|---|---|---|",
    ]
    # sorted 稳定排序：同方向内部保留情报原顺序，不再按时间二次重排。
    for e in sorted(market_events, key=_market_direction_rank):
        lines.append(
            f"| {clean(e.get('published_at'))} | {clean(e.get('title'))} | {direction_label(e.get('direction'))} | {clean(e.get('impact'))} | {clean(e.get('source'))}/{clean(e.get('quality'), 'candidate')} |"
        )
    if not market_events:
        lines.append(
            "| - | 信息窗口内未发现达到展示门槛的重大消息 | 中性 | 不据此调整交易计划 | 检索完成 |"
        )
    lines += [
        "",
        "### 2.2 持仓相关消息与公告",
        "",
        "| 代码/名称 | 时间 | 事件 | 方向 | 计划影响 | 来源/质量 |",
        "|---|---|---|---|---|---|",
    ]
    for e in holding_events:
        lines.append(
            f"| {code(e.get('code'))} {clean(e.get('name'))} | {clean(e.get('published_at'))} | {clean(e.get('title'))} | {direction_label(e.get('direction'))} | {clean(e.get('impact'))} | {clean(e.get('source'))}/{clean(e.get('quality'), 'candidate')} |"
        )
    if not holding_events:
        lines.append(
            "| 全部持仓 | - | 信息窗口内未检索到持仓相关公告或高相关消息 | 中性 | 维持上次复盘计划 | 公告检索完成 |"
        )
    if market_outlook is not None:
        lines += _section_market_outlook(market_outlook)
    if cls_priority_articles is not None:
        lines += _section_cls_priority(
            cls_priority_articles,
            cls_priority_available,
            collection_issue=cls_collection_issue_text,
        )
    return lines


def _section_overseas(overseas: dict[str, Any]) -> list[str]:
    """§3 美国、日本、韩国市场。"""
    lines = [
        "",
        "## 3. 美国、日本、韩国市场",
        "",
        "| 市场 | 指数 | 点位 | 涨跌幅 | 行情性质 | 数据时间 |",
        "|---|---|---:|---:|---|---|",
    ]
    details = overseas.get("details") or {}
    for key, market_name in [
        ("dow", "美国"),
        ("sp500", "美国"),
        ("nasdaq", "美国"),
        ("nikkei", "日本"),
        ("kospi", "韩国"),
    ]:
        item = details.get(key) or {}
        data_kind = clean(item.get("data_kind"), "待确认")
        if item.get("stale") is True:
            data_kind += "（陈旧）"
        lines.append(
            f"| {market_name} | {clean(item.get('name'))} | {num(item.get('price'))} | {pct_point(item.get('change_pct'))} | {data_kind} | {clean(item.get('last_time_local_hint'))} |"
        )
    stale_symbols = list(overseas.get("stale_symbols") or [])
    if stale_symbols:
        stale_names = [
            str((details.get(key) or {}).get("name") or key) for key in stale_symbols
        ]
        lines.append("- ⚠️ 单项数据陈旧或时间异常：" + "、".join(stale_names))
    lines += [
        "",
        f"- 外围综合判断：**{clean(overseas.get('overall_signal'))}**。{clean(overseas.get('overseas_summary'))}",
        "- 美国已收盘数据与日韩开盘后最新数据必须分开标注；缺值不得用历史数据替代。",
    ]
    return lines


def _amv_guard_lines(quality: dict) -> list[str]:
    """0AMV 手工录入状态的报告顶部提示（v0.378 引入 / v0.380 修订）——只提示，**不阻断**报告。

    指南针 vdat 自 2026-07-17 停更，每日 0AMV 全靠手工录入（collector ``--amv``，
    录入即确认）。判据直接读 chief.market_quality 的 0AMV 检查项（新鲜度口径与
    门控单源，盘前 session 期望数据日=上一交易日）：
    - ``stale``/``missing`` ⇒ 上一交易日起无新鲜读数 = **漏录**，顶部告警；
    - ``candidate`` ⇒ v0.378 当天录入的历史形态（当日默认 candidate）——
      重跑 collector ``--amv`` 录入即确认。
    """
    checks = (quality or {}).get("checks") or []
    chk = next(
        (x for x in checks if isinstance(x, dict) and x.get("field") == "0AMV"), None
    )
    if not chk:
        return []
    q = chk.get("quality")
    if q in {"missing", "stale"}:
        return [
            f"> ⚠️ **0AMV 漏录告警**：上一交易日起无新鲜 0AMV 读数（门控 0AMV={q}，"
            f"最新数据日 {chk.get('as_of') or '无'}）——vdat 停更后每日靠手工录入，"
            "请用 `market_timing_collector --date <数据日> --amv <值>` 补录（录入即确认）；"
            "本条仅告警不阻断报告。"
        ]
    if q == "candidate":
        return [
            "> ⚠️ 0AMV 为 **manual 手工读数 candidate**（v0.378 当天的历史形态）——"
            "重跑 `market_timing_collector --date <数据日> --amv <值>` 录入即确认"
            "（v0.380 起 manual 落盘即 confirmed）。"
        ]
    return []


def _section_data_freshness(
    day: str,
    chief_path: Path,
    freshness: dict[str, Any],
    quality: dict[str, Any],
    intel_path: Any,
    intel_check: dict[str, Any],
) -> list[str]:
    """§4 数据时效与声明。"""
    snapshot_date = freshness.get("snapshot_date") or "未知"
    return [
        "## 4. 数据时效与声明",
        "",
        f"- ChiefDecision：`{chief_path}`",
        f"- 持仓新鲜度：{freshness.get('status', '未知')}；快照日期 {snapshot_date}；导入时间 {freshness.get('imported_at', '未知')}；源文件时间 {freshness.get('source_mtime', '未知')}",
        f"- 市场质量门：{quality.get('status', '未知')}；candidate/partial/stale/missing 数据不得上调交易权限。",
        f"- 盘前情报：{intel_path or (DATA / 'news' / 'premarket' / f'{day}_premarket_intelligence.json')}；缺失时仅使用RSS候选降级展示。{premarket_schema_marker(intel_check)}",
        "- 本报告仅渲染 ChiefDecision 的最终动作，不以消息、技术指标或上游技能覆盖风险否决。",
        "- 本简报用于策略辅助，不构成收益承诺或无条件交易指令。",
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--data-date")
    ap.add_argument("--session", default="")
    ap.add_argument("--output")
    ap.add_argument(
        "--non-trading-day",
        action="store_true",
        help="休市口径：数据回退最近已确认交易日",
    )
    a = ap.parse_args()
    day = a.data_date or a.date
    if a.non_trading_day and not a.data_date:
        day = previous_confirmed_trading_day(a.date)
        if not day:
            raise SystemExit(
                f"休市日报需要最近已确认交易日数据：{a.date} 之前 14 天内无确认交易日"
            )
    dt = datetime.strptime(a.date, "%Y-%m-%d")
    chief_path = DATA / "decisions" / f"{day}_chief_decision.json"
    if not chief_path.exists():
        raise SystemExit(f"mandatory ChiefDecision missing: {chief_path}")
    inp = _gather_inputs(day, a.date)
    chief = inp["chief"]
    quality = inp["quality"]
    freshness = inp["freshness"]
    audit = report_audit.build(a.date, a.session or "premarket", inp["audit_inputs"])
    lines = [
        f"# 每日投研简报｜{dt.year}年{dt.month}月{dt.day}日（星期{WEEKDAY[dt.weekday()]}）"
        + (f"｜{a.session}" if a.session else "")
        + ("｜非交易日（休市）" if a.non_trading_day else ""),
        "",
        "> 角色（v0.612 owner 定版）：**盘前=信息处理 + 核心结论** ｜ "
        "盘后=复盘纠错 + 条件化预案主产地。",
        f"> 信息窗口：{inp['window_start']} 至 {inp['window_end']}（Asia/Shanghai）  ",
        f"> 生成时间：{cn_now().strftime('%Y-%m-%d %H:%M:%S')} Asia/Shanghai",
        *report_audit.render_md(audit),
        # 0AMV 漏录/manual 未确认提示（v0.378，TODO #96）——顶部醒目、不阻断
        *_amv_guard_lines(quality),
        "",
        *_section_core_conclusion(
            chief, inp["positions"], inp["prior"], inp["positions_available"]
        ),
    ]
    lines += _section_overnight_news(
        inp["market_events"],
        inp["holding_events"],
        inp["intel_check"],
        inp["market_outlook"],
        inp["cls_priority_articles"],
        inp["cls_priority_available"],
        cls_collection_issue_text=cls_collection_issue(day),
    )
    lines += _section_overseas(inp["market"].get("overseas_market", {}))
    # v0.641：传日历日——休市日 day 是上一交易日，会读错新闻文件、漏掉周五夜盘的美股收盘
    render_us_market_news(lines, a.date, session="0905")
    # v0.611：原「持仓与预案确认」整节从 0905 下线，交易日/休市日均不渲染；
    # 条件化预案仍由盘后复盘生成，不在盘前报告重复展示。
    lines += [
        "",
        *_section_data_freshness(
            day, chief_path, freshness, quality, inp["intel_path"], inp["intel_check"]
        ),
    ]
    out = (
        Path(a.output)
        if a.output
        else daily_report_dir(a.date, PLAN) / f"{a.date}_0905_daily_report.md"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
