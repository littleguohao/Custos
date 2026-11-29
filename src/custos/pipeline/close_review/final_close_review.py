# -*- coding: utf-8 -*-
"""Final close review with news, market, theme, holdings and execution audit."""

from __future__ import annotations

import argparse
import json

from custos.pipeline.holdings.b1_holding_state import evaluate as evaluate_b1_holding
from custos.pipeline.holdings.b1_holding_state import shadow_compare_line
from custos.pipeline.holdings.plan_shadow_ledger import (
    append_shadow_safe,
    drain_write_failures,
)

from custos.pipeline.close_review.holding_bbi import intraday_bbi_basis
from custos.pipeline.close_review.holding_structure import n_structure_basis
from custos.pipeline.market_timing.sector_daily_rank import (  # noqa: E402  L3 同层，#26 采集器口径复用
    pct_on,
    read_close_series,
)

from custos.core.paths import cn_now, DATA, REVIEW_DIR, REVIEWS, daily_report_dir  # noqa: E402
from custos.core import report_audit  # noqa: E402
from custos.core.b1_thresholds import J_LOW_THRESHOLD  # noqa: E402  L0，J<13 硬门槛唯一来源
from custos.core.code_utils import market_of  # noqa: E402
from custos.core.paths import read_json as load  # noqa: E402
from custos.core.code_utils import bare_code as bare  # noqa: E402
from custos.core.code_utils import finite  # noqa: E402
from custos.core.code_utils import fnum as optional_finite  # noqa: E402
from custos.core.fmt import pct_text  # noqa: E402
from custos.datasource.news.cls_priority import (  # noqa: E402
    presented_cls_priority,
    render_cls_article,
)
from custos.datasource.news.industry_news import impact_narrative  # noqa: E402
from custos.core.contracts import require  # noqa: E402
from custos.core.exit_rules import LOSS_REDUCTION_PCT  # noqa: E402  L0，−7% 减仓线唯一来源
from custos.core.trades.position_plans import load_plans  # noqa: E402  L2，持仓计划影子读取
from custos.pipeline.market_timing.amv_state import (  # noqa: E402  L3 同层，0AMV 阈值唯一来源
    AMV_LONG_PCT,
    AMV_SHORT_PCT,
)

REV = REVIEWS / "daily"
# 盘后复盘 JSON 落点（v0.179 起）：.md 人读报告留 REV 下（文件名带 1700 时点标记），
# .json 机器接口归 data/review/{day}_final_review.json 与报告分层（理由见 paths.py
# REVIEW_DIR 注释；数据层接口名不带时点标记——那是报告层命名装饰）。读方一律
# 「新路径优先 + 旧路径回退」，历史产物不搬。定义为本模块常量 = 测试 monkeypatch
# 它改道 tmp——直接读 paths 的常量会写进真实 data/，被 test_repo_hygiene 抓到
# （同 weekly_review.WEEKLY_JSON_DIR / monthly_review.MONTHLY_JSON_DIR 的约定）。
REVIEW_JSON_DIR = REVIEW_DIR


def ma_flag(value) -> str:
    """均线上下标记；`None` 渲染 `?` 而**不是「下」**。

    ⚠️ 2026-08-07 修：原写法 `"上" if value else "下"` 把 `None` 当假值 ⇒
    渲染成「下MA240」。而上游是**刻意**给 None 的：

        refresh_market_indices:124   `bool(close > ma240) if ma240 else None`
        market_timing_collector:129  同上
        technical_monitor:566        `c > ma240v if ma240v is not None else None`

    即**历史不足 240 日**（新股/次新）时根本算不出 MA240。
    把它显示成「下MA240」是一个未被支持的事实断言，而且方向偏空 ——
    同 `fmt.pct_text` 那条教训：不能把「不知道」渲染成一个具体读数。
    """
    if value is None:
        return "?"
    return "上" if value else "下"


def render_index_row(row: dict) -> str:
    """3.1 指数结构表的一行。"""
    close = row.get("close")
    close_text = "unavailable" if close is None else f"{close}"
    return (
        f"| {row['name']} | {close_text} | {pct_text(row.get('change_pct'))} | "
        f"{ma_flag(row.get('above_ma25'))}MA25 / {ma_flag(row.get('above_ma60'))}MA60 / "
        f"{ma_flag(row.get('above_ma144'))}MA144 / {ma_flag(row.get('above_ma240'))}MA240 |"
    )


def index_name(code):
    if code.startswith("688"):
        return "科创50（市场风格代理）"
    if code.startswith(("300", "301")):
        return "创业板指（市场风格代理）"
    market = market_of(code)
    if market == "BJ":
        return "北证50（市场风格代理）"
    if market == "SH":
        return "上证指数（市场风格代理）"
    return "深证成指（市场风格代理）"


def sector_for(code, sectors):
    for sector in sectors:
        linked = [
            bare(x)
            for x in (sector.get("holding_related") or [])
            + (sector.get("representative_stocks") or [])
        ]
        if code in linked:
            return sector
    return {}


def _digest_rows(news: dict, hold_codes: set, hold_sectors: set) -> list:
    """digest 内的交集行（优先层）。返回 (类别, 命中代码, 命中主题, 行) 列表。

    ⚠️ 键的形状（2026-08-14 修）：生产者 postclose_news_digest 落的是
    `matched_holdings`=股票**名称**、`matched_codes`=**代码**——代码交集必须
    用 `matched_codes`（此前错用 matched_holdings 跟持仓代码相交，生产上恒为空，
    等于只剩主题一条腿、按代码命中的新闻被静默漏报）。fallback 到
    matched_holdings 只为兼容「直接装代码」的旧形状/手工构造输入。"""
    sections = news.get("sections") or {}
    rows = []
    for name in ("信息", "政策", "风向", "舆情"):
        for row in sections.get(name) or []:
            mc = set(row.get("matched_codes") or row.get("matched_holdings") or [])
            mt = set(row.get("matched_themes") or [])
            if (mc & hold_codes) or (mt & hold_sectors):
                rows.append((name, mc & hold_codes, mt & hold_sectors, row))
    return rows


def _holding_keywords(pmap: dict, sectors: list, sector_mapping: list) -> dict:
    """§2 兜底匹配的持仓关键词 → {裸代码: (名称, [关键词])}。

    关键词 = 股票名 + 行业/细分板块名（holding_sector_mapping 的 industry /
    raw_relation BlockName / concepts）+ 关联主题的 theme_name 分段
    （如 电力/电网/船舶/核电/燃气/算力/液冷）。
    ⚠️ 只收 ≥2 字的词；关键词匹配允许误伤（「核电」命中不相关国际新闻可容忍），
    本节是复盘核对节不是交易依据 —— 误伤比漏报好（owner 2026-08-28）。"""
    mapping = {bare(x.get("code")): x for x in sector_mapping or []}
    keywords = {}
    for code, position in pmap.items():
        name = position.get("名称")
        words = {name} if name else set()
        held = mapping.get(code) or {}
        if held.get("industry"):
            words.add(held["industry"])
        words.update(held.get("concepts") or [])
        words.update(
            r.get("BlockName")
            for r in held.get("raw_relation") or []
            if r.get("BlockName")
        )
        theme = sector_for(code, sectors)
        words.update(t.strip() for t in str(theme.get("theme_name") or "").split("/"))
        keywords[code] = (name or code, sorted(w for w in words if w and len(w) >= 2))
    return keywords


def _evidence_fallback(evidence: list, keywords: dict, skip_titles: set, limit=8):
    """全量 RSS 证据兜底（v0.136）：digest 没选上的候选里，按持仓关键词扫
    title+summary，命中即与持仓相关 → (证据行, 关联持仓) 列表，有界 ``limit`` 条。"""
    hits = []
    for item in evidence or []:
        title = item.get("title") or ""
        text = title + (item.get("summary") or "")
        if not text or title in skip_titles:
            continue
        related = sorted(
            f"{code} {name}"
            for code, (name, words) in keywords.items()
            if any(w in text for w in words)
        )
        if related:
            hits.append((item, related))
        if len(hits) >= limit:
            break
    return hits


def render_news(
    lines, news, hold_codes=None, hold_sectors=None, evidence=None, hold_keywords=None
):
    """§2：新闻热度与重点行业影响；持仓参数只为旧调用兼容，绝不参与筛选。"""
    lines += [
        "",
        "## 2. 新闻热度与行业影响",
        "",
        "> 不按持仓名称或代码匹配；按时效、跨来源覆盖判断热度，"
        "重点关注科技、AI、医疗医药、电力、电网。仅作信息分析，不改变交易权限。",
        "",
    ]
    sections = news.get("sections") or {}

    def cell(value) -> str:
        return str(value or "-").replace("|", "／").replace("\n", " ")

    priority = presented_cls_priority(news)
    priority_titles = {row.get("title") for row in priority}
    if priority:
        lines += [
            "### 财联社重点栏目（文章链接）",
            "",
            "> 仅展示当日 08:50～17:00、当日 0905 未收录的文章；点击标题查看原文，不影响交易权限。",
            "",
            "| 栏目 | 时间 | 文章链接 |",
            "|---|---|---|",
        ]
        for row in priority:
            lines.append(
                f"| {cell(row.get('cls_priority'))} | {cell(row.get('published_at'))} "
                f"| {render_cls_article(row)} |"
            )
        lines.append("")

    rows = [
        row
        for name in ("信息", "政策", "风向", "舆情")
        for row in sections.get(name) or []
        if row.get("matched_industries") and row.get("title") not in priority_titles
    ]
    rows.sort(
        key=lambda row: (
            row.get("relevance_score") or 0,
            row.get("industry_impact_score") or 0,
            row.get("heat_score") or 0,
            row.get("published_at") or "",
        ),
        reverse=True,
    )
    if rows:
        lines += [
            "### 重点行业热度与影响",
            "",
            "> 热度＝时效＋跨独立来源覆盖＋源站推荐；影响＝重点行业＋政策/订单/产能/技术/监管驱动。",
            "",
            "| 重点行业 | 热度 | 影响 | 来源/时间 | 文章链接 | 影响判断 |",
            "|---|---|---|---|---|---|",
        ]
        for row in rows[:8]:
            heat = f"{row.get('heat_level') or '低'}/{row.get('heat_score') or 0}"
            impact = (
                f"{row.get('industry_impact_level') or '非重点'}/"
                f"{row.get('industry_impact_score') or 0}"
            )
            source_time = (
                f"{cell(row.get('source_name'))}<br>{cell(row.get('published_at'))}"
            )
            lines.append(
                f"| {cell('、'.join(row.get('matched_industries') or []))} "
                f"| {heat} | {impact} | {source_time} | {render_cls_article(row)} "
                f"| {cell(impact_narrative(row))} |"
            )
    elif sections or evidence:
        lines.append("- 当前窗口无科技、AI、医疗医药、电力、电网的重点行业影响新闻。")
    else:
        lines.append("- `unavailable`：当前窗口没有通过时效和来源质量门的证据。")
    if news.get("missing"):
        lines.append("\n- 新闻数据缺失：" + "、".join(news["missing"]))


def revalue_positions(
    day, ff_map, mfe_map, pmap, qmap, regime, sectors, tmap, total_assets, plans=None
):
    """按当日行情重估每只持仓，返回逐票字典列表。

    2026-08-07 从 `main`（原 210 行）抽出。抽的是**数据计算**，与下面的
    `render_*` 分开 —— 重估逻辑因此可以单测，不必先铺一整份报告的上游产物。

    ``plans`` 是 position_plans 的 positions 节（{代码: 计划}），只喂给
    ``evaluate`` 的影子判定 —— 不影响 close/pnl/任何既有字段。
    """
    plans = plans or {}
    revalued = []
    for code, position in pmap.items():
        technical = tmap.get(code, {})
        quote = qmap.get(code, {})
        close = optional_finite(quote.get("close", quote.get("price")))
        quantity = finite(position.get("持有数量"))
        cost = finite(position.get("单位成本"))
        market_value = close * quantity if close is not None else None
        pnl_pct = close / cost - 1 if close is not None and cost else None
        sector = sector_for(code, sectors)
        b1 = evaluate_b1_holding(
            {**technical, "holding_pnl_pct": pnl_pct},
            regime,
            close,
            quote.get("date") or day,
            plan=plans.get(code),
        )
        # plan 影子台账（v0.310）：17:00 时点一行（收盘口径——事后打分以此
        # 为准）；本报告现行判定列就是 b1 final_priority，两口径同值留痕。
        # v0.314：safe 隔离——旁路证据失败不打死主报告（WARN+渲染段留痕）
        append_shadow_safe(
            "1700",
            str(day),
            code,
            b1,
            {
                "report_priority": b1.get("final_priority"),
                "close": close,
                "plan": plans.get(code),
            },
        )
        revalued.append(
            {
                "code": code,
                "name": position.get("名称"),
                "quantity": quantity,
                "cost": cost,
                "close": close,
                "price_date": quote.get("date"),
                "price_time": quote.get("time"),
                "technical_date": technical.get("latest_date"),
                "market_value": market_value,
                "pnl_pct": pnl_pct,
                "position_pct": market_value / total_assets
                if market_value is not None and total_assets
                else None,
                "trend": technical.get("trend_state"),
                "box": technical.get("box20_position"),
                "bbi": intraday_bbi_basis(
                    technical, close, technical.get("latest_date")
                ),
                "n_structure": n_structure_basis(technical, close),
                "b1_holding_state": b1,
                "sector": sector,
                "index": index_name(code),
                "mfe_pct": mfe_map.get(code, {}).get("mfe_pct"),
                "mae_pct": mfe_map.get(code, {}).get("mae_pct"),
                "main_net_inflow": ff_map.get(code, {}).get("main_net_inflow"),
                "main_net_pct": ff_map.get(code, {}).get("main_net_pct"),
            }
        )
    return revalued


def index_rows(market):
    """指数结构表的数据行（不含渲染）。"""
    indices = []
    for name, row in market.get("a_share_indices", {}).items():
        if not isinstance(row, dict) or not row.get("available", True):
            continue
        intraday = row.get("intraday") or {}
        # Prefer intraday change; fallback to daily_change_pct from vipdoc K-line
        change_pct = intraday.get("intraday_change_pct")
        if change_pct is None:
            change_pct = row.get("daily_change_pct")
        indices.append(
            {
                "name": name,
                "close": intraday.get("now", row.get("latest_close")),
                "change_pct": change_pct,
                "above_ma25": row.get("above_ma25"),
                "above_ma60": row.get("above_ma60"),
                "above_ma144": row.get("above_ma144"),
                "above_ma240": row.get("above_ma240"),
            }
        )
    return indices


def render_execution_rows(lines, execution):
    """§1 盘前计划与实际成交；v0.612 起不再展示历史 14:45 字段。"""
    for row in execution.get("rows") or []:
        actual = (
            "无成交"
            if not row.get("actual_trades")
            else "；".join(
                f"{x.get('交易类别')} {x.get('成交数量')}股@{x.get('成交价格')}"
                for x in row["actual_trades"]
            )
        )
        lines.append(
            f"| {row.get('code')} | {row.get('name')} | {row.get('premarket_action')}（参考：{row.get('premarket_reference_action')}） | {actual} | {row.get('execution_reason')} |"
        )


def _market_fact_texts(market: dict) -> list[tuple[str, str, str]]:
    """§3.2 展示真实读数；auto 是质量标记，不得冒充指标值。"""
    breadth = market.get("market_breadth") or {}
    up = optional_finite(breadth.get("up_count"))
    down = optional_finite(breadth.get("down_count"))
    flat = optional_finite(breadth.get("flat_count"))
    suspended = optional_finite(breadth.get("suspended_count"))
    breadth_text = "unavailable"
    if up is not None and down is not None:
        parts = [f"上涨 {int(up)} 家", f"下跌 {int(down)} 家"]
        if flat is not None:
            parts.append(f"平盘 {int(flat)} 家")
        if suspended is not None:
            parts.append(f"停牌 {int(suspended)} 家")
        ratio = optional_finite(breadth.get("up_down_ratio"))
        breadth_text = " / ".join(parts)
        if ratio is not None:
            breadth_text += f"；涨跌比 {ratio:.2f}"

    turnover = market.get("turnover") or {}
    amount = optional_finite(turnover.get("total_turnover"))
    turnover_text = "unavailable"
    if amount is not None:
        turnover_text = f"{amount / 1e12:.4f} 万亿元"
        change = optional_finite(turnover.get("turnover_change_pct"))
        if change is not None:
            turnover_text += f"，环比 {pct_text(change)}"

    sentiment = market.get("sentiment") or {}
    limit_up = optional_finite(sentiment.get("limit_up_count"))
    limit_down = optional_finite(sentiment.get("limit_down_count"))
    sentiment_text = "unavailable"
    if limit_up is not None and limit_down is not None:
        sentiment_text = f"涨停 {int(limit_up)} 家 / 跌停 {int(limit_down)} 家"
        once_up = optional_finite(sentiment.get("once_limit_up_count"))
        if once_up is not None:
            sentiment_text += f" / 盘中曾涨停 {int(once_up)} 家"
        blowup = optional_finite(sentiment.get("blowup_rate"))
        if blowup is not None:
            sentiment_text += f"；炸板率 {blowup:.2%}"
    return [
        ("market_breadth", "市场宽度", breadth_text),
        ("turnover", "全市场成交额", turnover_text),
        ("sentiment", "涨跌停与情绪", sentiment_text),
    ]


def render_market(lines, checks, chief, indices, market=None):
    """§3 大盘、真实市场读数与许可；温度并入 3.2。"""
    market = market or {}
    lines += [
        "",
        "## 3. 大盘、资金与市场许可",
        "",
        "### 3.1 指数结构",
        "",
        "| 指数 | 收盘/最新 | 当日涨跌 | MA25/60/144/240状态 |",
        "|---|---:|---:|---|",
    ]
    for row in indices:
        lines.append(render_index_row(row))
    lines += ["", "### 3.2 宽度、成交与情绪（含市场温度）", ""]
    for field, label, value in _market_fact_texts(market):
        section = market.get(field) or {}
        check = checks.get(field) or {}
        as_of = section.get("as_of") or check.get("as_of") or "unavailable"
        lines.append(f"- {label}：**{value}**，数据日 {as_of}。")
    lines.append("- 过期或缺失值不参与当日权限放宽。")
    render_market_temperature(lines, market)
    lines += [
        f"- 市场许可：新开仓 **{chief.get('new_position_permission')}**，总仓位建议 **{chief.get('total_position_range')}**。"
    ]


def _sector_name_map() -> dict:
    """板块名称表（tdxzs.cfg）；不可用返回空 —— 兜底榜退化为代码名，不算失败。"""
    try:
        from custos.datasource.local_tdx import tq_sector  # noqa: PLC0415 惰性：与 sector_daily_rank 同例

        return tq_sector.load_sector_names() or {}
    except Exception:  # noqa: BLE001 —— 名称表缺失只影响展示名，不影响涨跌幅
        return {}


def _sector_rank_fallback(day: str, index_dir) -> dict | None:
    """sector_daily_rank 当日产物缺失时的兜底：用板块指数缓存
    （17:00/18:00 链的 refresh_sector_index 每日更新）自算当日涨跌幅 TOP10。
    宇宙口径向 #26 采集器对齐（名称表可得时
    只收 行业(2)+概念(4)）；缓存无当日数据返回 None。"""
    name_map = _sector_name_map()
    rows = []
    for path in sorted(index_dir.glob("*.csv")):
        code = path.name.split(".")[0]
        info = name_map.get(code) or {}
        if name_map and str(info.get("tdx_type") or "") not in {"2", "4"}:
            continue
        pct = pct_on(read_close_series(path), day)
        if pct is not None:
            rows.append(
                {"code": code, "name": str(info.get("name") or code), "pct": pct * 100}
            )
    if not rows:
        return None
    by_pct = sorted(rows, key=lambda x: (-x["pct"], x["code"]))
    return {
        "gainers_top": [dict(e, rank=i + 1) for i, e in enumerate(by_pct[:10])],
        "losers_top": [
            dict(e, rank=i + 1)
            for i, e in enumerate(
                sorted(rows, key=lambda x: (x["pct"], x["code"]))[:10]
            )
        ],
    }


def _sector_rank(day: str):
    """板块涨跌幅榜 → (榜 payload 或 None, 来源)。优先复用 #26 采集器
    `sector_daily_rank` 的当日产物；缺失用板块指数缓存自算（口径对齐）。"""
    path = DATA / "sectors" / "daily_rank" / f"{day}.json"
    if path.exists():
        return load(path, {}), "sector_daily_rank 采集器产物"
    fallback = _sector_rank_fallback(day, DATA / "market" / "sector_index")
    if fallback:
        return fallback, "板块指数缓存自算（采集器当日榜缺失的兜底）"
    return None, None


def _temperature_verdict(pct: float) -> str:
    """市场温度六档判定（CZ 波段战法 §三，governance/strategy/cz/02_swing_tactics.md）。
    文档 80~90% 强势、130~150% 较佳，中间档未细分 —— 这里按阈值阶梯连续覆盖。"""
    if pct < 0:
        return "冰点（不做，观察）"
    if pct < 65:
        return "不达标（观望，不做波段）"
    if pct < 80:
        return "及格"
    if pct < 130:
        return "强势（上升趋势）"
    if pct <= 150:
        return "较佳（最佳状态）"
    return "警惕冲顶（仅超短线或观望）"


def render_market_temperature(lines, market: dict) -> None:
    """在 §3.2 内展示 CZ 温度；不再单列为板块榜子节。"""
    lines += ["", "**市场温度（CZ 波段战法口径）**", ""]
    breadth = market.get("market_breadth") or {}
    up = optional_finite(breadth.get("up_count"))
    down = optional_finite(breadth.get("down_count"))
    if up is None or down is None or down == 0:
        lines.append(
            "- `unavailable`：涨/跌家数不齐（880005 只给涨家数，跌家数无真实来源时不编造）"
            " —— 温度不算，不等于冰点。"
        )
        return
    pct = (up - down) / down * 100
    lines.append(
        f"- 涨 {int(up)} 家 / 跌 {int(down)} 家（涨家数=880005 官方，跌/平/停=vipdoc 自算四桶，"
        f"数据日 {breadth.get('as_of') or 'unavailable'}）："
        f"温度 **{pct:+.1f}%** —— {_temperature_verdict(pct)}。"
    )
    lines.append(
        "- 六档：<0 冰点 / 0~65% 不达标 / 65%+ 及格 / 80%+ 强势 / 130~150% 较佳 / >150% 警惕冲顶。"
    )


def render_sector_board(lines, market: dict, rank, rank_source) -> None:
    """§4 只展示板块榜；市场温度已由 render_market 并入 §3.2。"""
    lines += [
        "",
        "## 4. 板块题材涨跌幅榜",
        "",
        "> 客观事实展示，非主线判定。",
        "",
    ]
    if not rank:
        lines.append(
            "- `unavailable`：当日板块涨跌幅榜不可得（采集器未产出、板块指数缓存亦无当日数据）。"
            "板块榜采集器（sector_daily_rank，#26）已接入 17:00 链（refresh_sector_index + sector_daily_rank，"
            "两个 best-effort stage，v0.158）——unavailable 即当日两个 stage 均未产出。"
        )
        return
    lines.append(f"- 板块榜数据来源：{rank_source}。")
    for title, key in (("涨幅 TOP10", "gainers_top"), ("跌幅 TOP10", "losers_top")):
        lines += [
            "",
            f"### 板块{title}",
            "",
            "| 排名 | 板块 | 当日涨跌幅 |",
            "|---:|---|---:|",
        ]
        for e in (rank.get(key) or [])[:10]:
            pct = optional_finite(e.get("pct"))
            pct_text_ = "unavailable" if pct is None else f"{pct:+.2f}%"
            lines.append(
                f"| {e.get('rank') or ''} | {e.get('name')}（{e.get('code')}） | {pct_text_} |"
            )


def render_holdings(lines, enrichment, revalued, day, position_text="待确认"):
    """§5 持仓诊断；缺账户权益时展示市值，但不做虚假的仓位/超限结论。"""
    market_values = [optional_finite(x.get("market_value")) for x in revalued]
    if revalued and all(x is not None for x in market_values):
        market_value_text = f"{sum(x for x in market_values if x is not None):,.2f} 元"
    else:
        market_value_text = "待确认（部分持仓缺行情）"
    lines += [
        "",
        "## 5. 持仓逐只诊断与仓位审计",
        "",
        f"- 收盘持仓市值合计：**{market_value_text}**；总仓位：**{position_text}**。",
        "",
        "| 代码 | 名称 | 收盘/成本 | 盈亏 | 仓位 | MFE/MAE | 主力净流入 | 走势 | BBI/N型 | B1动作 | 原始逻辑/相对板块 |",
        "|---|---|---|---:|---:|---|---:|---|---|---|---|",
    ]
    diagnoses = {
        bare(x.get("code")): x for x in enrichment.get("holding_diagnoses") or []
    }
    for row in revalued:
        diagnosis = diagnoses.get(row["code"], {})
        close_text = (
            "缺失" if row["close"] is None else f"{row['close']:.2f}/{row['cost']:.3f}"
        )
        pnl_text = "缺失" if row["pnl_pct"] is None else f"{row['pnl_pct']:+.2%}"
        pos_text = (
            "缺失" if row["position_pct"] is None else f"{row['position_pct']:.1%}"
        )
        b1 = row["b1_holding_state"]
        mfe_text = (
            f"{row.get('mfe_pct', 'N/A')}%/{row.get('mae_pct', 'N/A')}%"
            if row.get("mfe_pct") is not None
            else "缺失"
        )
        ff_text = (
            f"{row.get('main_net_inflow', 'N/A')}"
            if row.get("main_net_inflow") is not None
            else "缺失"
        )
        lines.append(
            f"| {row['code']} | {row['name']} | {close_text} | {pnl_text} | {pos_text} | {mfe_text} | {ff_text} | {row['trend']}/{row['box']} | {row['bbi']['signal']}/{row['n_structure']['signal']} | {b1['final_priority']} {b1['final_action']}：{b1['final_reason']} | {diagnosis.get('original_holding_logic', 'B1策略')}/{diagnosis.get('relative_to_sector', 'unavailable')} |"
        )
    weighted = [(x, optional_finite(x.get("position_pct"))) for x in revalued]
    available = [(x, weight) for x, weight in weighted if weight is not None]
    if available:
        audit_text = "；".join(
            f"{x['name']} {weight:.1%}{'，超限' if weight > 0.2 else ''}"
            for x, weight in available
        )
        if len(available) < len(revalued):
            audit_text += f"；其余 {len(revalued) - len(available)} 只待确认"
    else:
        audit_text = "待确认（缺可信账户权益或有效仓位快照，未执行超限判定）"
    lines.append("\n- 单票20%审计：" + audit_text)

    # 持仓计划影子对比（v0.83 Phase C，观察期：只展示不生效）——
    # 计划判定 vs 现行 B1 判定，不一致行内标注；无计划（早于机制落地）如实呈现。
    lines += ["", "- 持仓计划影子对比（影子期：不影响判定与权限）："]
    _ledger_failures = drain_write_failures()  # v0.314：旁路失败留痕不炸主报告
    if _ledger_failures:
        lines.append(
            f"  - ⚠️ 影子台账写入失败 {len(_ledger_failures)} 笔（详见 stderr WARN）"
            "——旁路证据缺失不影响本报告与判定"
        )
    for row in revalued:
        b1 = row["b1_holding_state"]
        lines.append(
            shadow_compare_line(
                row["code"],
                row["name"] or row["code"],
                b1["final_priority"],
                f"{b1['final_priority']} {b1['final_action']}",
                b1.get("shadow"),
            )
        )


# 「今日纪律检查」扛单不止损的判读口径（v0.136 owner 定稿）：**亏损越过止损线**才算
# 扛单 —— 优先持仓计划 stop.price（收盘低于计划止损价），无计划用 exit_rules 的
# loss_reduction −7% 减仓线口径；亏损未越线是正常观察，不是扛单
# （旧版对所有 P0/P1 信号都报，2026-08-28 改）。


def _sold_codes(execution: dict):
    """当日有**卖出**成交的裸代码集合；`rows` 缺失返回 None —— fail-closed：
    「没核对」与「核对了没有卖出」必须分得开（同 §2 unavailable 的教训）。"""
    rows = execution.get("rows")
    if not isinstance(rows, list):
        return None
    return {
        bare(row.get("code"))
        for row in rows
        for t in row.get("actual_trades") or []
        if t.get("交易类别") == "卖出"
    }


def _stop_breach(row: dict, plan: dict | None):
    """扛单判读 → (是否越线, 依据)；数据不足返回 (None, '')，由调用方计入「无法判读」。"""
    stop = (plan or {}).get("stop") or {}
    price = optional_finite(stop.get("price"))
    close = row.get("close")
    if price is not None:
        if close is None:
            return None, ""
        return (
            close < price,
            f"收盘 {close:.2f} 低于计划止损价 {price:.2f}（{stop.get('basis') or '持仓计划'}）",
        )
    pnl = row.get("pnl_pct")
    if pnl is None:
        return None, ""
    return (
        pnl <= LOSS_REDUCTION_PCT,
        f"持仓盈亏 {pnl:+.1%} 越过 loss_reduction −7% 减仓线（无持仓计划，exit_rules 口径）",
    )


def _buy_point_hits(execution: dict, regime, tmap: dict):
    """买入不符合策略买点（v0.136 新增）：当日买入成交票的买点合规判读
    → (违规名单, 无法判读名单)。① 0AMV 空头期买入（空头不买）；
    ② 买入日 J ≥13（非 B1 买点，J<13 是硬门槛，阈值唯一来源 b1_thresholds）。"""
    hits, unknown = [], []
    for row in execution.get("rows") or []:
        trades = row.get("actual_trades") or []
        if not any(t.get("交易类别") == "买入" for t in trades):
            continue
        code = bare(row.get("code"))
        name = row.get("name") or code
        reasons = []
        if regime == "空头":
            reasons.append("空头期买入，违反纪律（空头不买）")
        j = optional_finite((tmap.get(code) or {}).get("daily_j"))
        if j is None:
            unknown.append((code, name))
        elif j >= J_LOW_THRESHOLD:
            reasons.append(
                f"非 B1 买点买入（买入日 J={j:.1f} ≥{J_LOW_THRESHOLD:.0f}，J<13 是硬门槛）"
            )
        if reasons:
            hits.append((code, name, "；".join(reasons)))
    return hits, unknown


def _tp_basis(row: dict) -> list:
    """不止盈依据：双中大阳分批止盈（two_bull_profit_take）或影子计划分批止盈。"""
    b1 = row["b1_holding_state"]
    reasons = []
    if any(s.get("signal") == "two_bull_profit_take" for s in b1.get("signals") or []):
        reasons.append("双中大阳分批止盈（two_bull_profit_take）")
    shadow = b1.get("shadow") or {}
    if any(s.get("signal") == "plan_tp_scale_out" for s in shadow.get("signals") or []):
        reasons.append("影子计划分批止盈（plan_tp_scale_out）")
    return reasons


def _habit_hits(
    revalued: list, execution: dict, sold: set, plans: dict, regime, tmap: dict
):
    """逐票判三类旧习惯复发 → (扛单不止损, 买入违规, 应止盈未止盈, 无法判读) 四份名单。"""
    stop_hits, tp_hits, unknown = [], [], []
    for row in revalued:
        if row["code"] in sold:
            continue  # 当日已卖 ⇒ 不算扛单/不止盈
        name = row["name"] or row["code"]
        breached, basis = _stop_breach(row, (plans or {}).get(row["code"]))
        if breached is None:
            unknown.append((row["code"], name))
        elif breached:
            stop_hits.append((row["code"], name, basis))
        tp = _tp_basis(row)
        if tp:
            tp_hits.append((row["code"], name, "；".join(tp)))
    buy_hits, buy_unknown = _buy_point_hits(execution, regime, tmap or {})
    return stop_hits, buy_hits, tp_hits, unknown + buy_unknown


def render_habit_check(lines, revalued, execution, plans=None, regime=None, tmap=None):
    """§1 当日交易记录 review（v0.613 改名并提升为独立节）：
    保留原今日纪律检查的三类判读，不重复计划/执行对账表。

    判读口径：
    - **扛单不止损**：持仓亏损**越过止损线**（持仓计划 stop.price 优先，无计划用
      exit_rules loss_reduction −7%）且当日无该票卖出成交；未越线属正常观察不报；
    - **买入不符合策略买点**：当日买入票 ① 0AMV 空头期买入（空头不买）
      ② 买入日 J≥13（非 B1 买点）；
    - **应止盈未止盈**：双中大阳/影子计划止盈信号命中但当日无卖出。
    数据缺失 fail-closed 如实降级，不冒充「无复发」；
    计划外交易等执行对账保留在 execution_review 数据层，本节不重复判定。"""
    lines += [
        "",
        "## 1. 当日交易记录 review",
        "",
        "> 判读口径：扛单=亏损越过止损线（计划止损价优先，无计划按 −7% 减仓线）且当日未卖出；"
        "买入违规=空头期买入 / 买入日 J≥13；应止盈未止盈=止盈信号命中且当日未卖出。"
        "数据缺失如实降级，不冒充无复发。",
        "",
    ]
    sold = _sold_codes(execution)
    if sold is None:
        lines.append(
            "- `unavailable`：execution_review 缺 `rows`，无法核对当日卖出成交"
            " —— 本节未执行检查（不等于无复发）。"
        )
        return
    stop_hits, buy_hits, tp_hits, unknown = _habit_hits(
        revalued, execution, sold, plans or {}, regime, tmap
    )
    if not stop_hits and not buy_hits and not tp_hits and not unknown:
        lines.append("- 今日无复发：三类旧习惯均未检出（已核对）。")
        return
    for code, name, basis in stop_hits:
        lines.append(
            f"- ⚠️ **扛单不止损**：{code} {name} —— {basis}，但当日无该票卖出成交。"
        )
    for code, name, basis in buy_hits:
        lines.append(f"- ⚠️ **买入不符合策略买点**：{code} {name} —— {basis}。")
    for code, name, basis in tp_hits:
        lines.append(
            f"- ⚠️ **应止盈未止盈**：{code} {name} —— 出现{basis}信号，但当日无该票卖出成交。"
        )
    if unknown:
        lines.append(
            "- `unavailable`：以下标的数据不足，止损线/买点判读未执行（不等于无复发）："
            + "、".join(f"{c} {n}" for c, n in unknown)
        )


def render_next_day(lines, enrichment):
    """§6 下一交易日条件化交易计划；返回 `next_plan`（落盘 payload 还要用）。

    本节是预案主产地；v0.612 起盘前报告不重复展示逐票预案。"""
    next_plan = enrichment.get("next_day_plan") or {}
    lines += [
        "",
        "## 6. 下一交易日条件化交易计划（预案主产地）",
        "",
        "> 明日预案以本节为准；盘前日报只展示核心结论，不重复逐票预案。",
        "",
        f"- 总仓位目标：**{next_plan.get('total_position_range')}**；新开仓权限：**{next_plan.get('new_position_permission')}**。",
        "",
        "| 代码 | 名称 | 方向/优先级 | 比例 | 触发条件 | 无效条件 | 开盘/盘中/尾盘 |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in next_plan.get("holding_plans") or []:
        reduction = row.get("reduction_pct_of_holding")
        reduction_text = (
            "unavailable"
            if not reduction
            else f"持仓的{reduction[0]}%-{reduction[-1]}%"
        )
        lines.append(
            f"| {row.get('code')} | {row.get('name')} | {row.get('priority')} {row.get('direction')} | {reduction_text} | {row.get('trigger')} | {row.get('invalidation')} | {row.get('open_scenario')} / {row.get('intraday_scenario')} / {row.get('tail_scenario')} |"
        )
    return next_plan


def _input_paths(day: str) -> dict:
    """8 个强制输入 + 1 个可选新闻输入的落点。"""
    return {
        "chief": DATA / "decisions" / f"{day}_chief_decision.json",
        "market": DATA / "market" / f"{day}_market_timing_input.json",
        "gate": DATA / "quality" / f"{day}_runtime_gate.json",
        "tech": DATA / "holdings" / f"{day}_holding_technical_summary.json",
        "sectors": DATA / "sectors" / f"{day}_sector_technical_summary.json",
        "quotes": DATA / "market" / f"{day}_holding_quotes.json",
        "news": DATA / "news" / "postclose" / f"{day}_postclose_news_digest.json",
        "execution": DATA / "review_steps" / f"{day}_execution_review.json",
        "enrichment": DATA / "review_steps" / f"{day}_review_enrichment.json",
    }


def _check_mandatory(paths: dict) -> None:
    """⚠️ 8 个强制输入缺任一即硬失败 —— 产出「看起来完整但少了一节」的报告更危险。"""
    for key in (
        "chief",
        "market",
        "gate",
        "tech",
        "sectors",
        "quotes",
        "execution",
        "enrichment",
    ):
        if not paths[key].exists():
            raise SystemExit(f"mandatory close-review input missing: {paths[key]}")


def _load_inputs(paths: dict):
    """按 `paths` 全量加载；新闻是**可选**输入，缺失降级并留「missing」痕。"""
    chief = load(paths["chief"], {})
    market = load(paths["market"], {})
    gate = load(paths["gate"], {})
    tech = load(paths["tech"], [])
    sectors = load(paths["sectors"], [])
    quote_snapshot = load(paths["quotes"], {})
    news = load(
        paths["news"],
        {"status": "degraded", "sections": {}, "missing": ["postclose_news_digest"]},
    )
    execution = load(paths["execution"], {})
    enrichment = load(paths["enrichment"], {})
    return (
        chief,
        market,
        gate,
        tech,
        sectors,
        quote_snapshot,
        news,
        execution,
        enrichment,
    )


def _check_amv_gate(amv: dict, args, today: list):
    """⚠️ 盘后硬闸：0AMV 必须 confirmed + 有 regime + 有数值（v0.22 口径，语义级第 9 条强制）。"""
    value = amv.get("amv_change_pct")
    regime = amv.get("effective_state")
    if value is None or amv.get("quality") != "confirmed" or not regime:
        raise SystemExit("confirmed close 0AMV/regime missing")
    if args.no_trades_confirmed and today:
        raise SystemExit("no-trades confirmation conflicts with ledger")
    return value, regime


def _amv_source_label(amv: dict) -> str:
    """0AMV 行的来源标签（v0.378 引入，v0.380 修订）：manual 手工录入必须一眼可辨。

    v0.380 起 manual 录入即确认（collector --amv 落盘即 confirmed），标签只标
    来源、不再提确认通道；自动源（compass/台账回退）无标签。
    """
    if amv.get("source") != "manual":
        return ""
    return "（manual 手工录入）"


def _amv_crossing_alert(value) -> str | None:
    """越线醒目提示（v0.378，TODO #96）：0AMV 跨过状态机阈值 ⇒ 报告头部提示核对。

    阈值与 ``amv_state._resolve_state`` 同口径（严格大于/小于）。只提示、
    **不阻断**——regime 翻转日录错代价最大，读数人第一眼要看到。
    """
    v = optional_finite(value)
    if v is None:
        return None
    if v > AMV_LONG_PCT or v < AMV_SHORT_PCT:
        return (
            f"> ⚠️ **0AMV 越线提示**：当日值 {v:+.2f}% 跨过状态机阈值"
            f"（>{AMV_LONG_PCT:+g}% 做多 / <{AMV_SHORT_PCT:+g}% 空头）——"
            "regime 翻转日录错代价最大，请核对录入值（本条仅提示，不阻断报告）。"
        )
    return None


def _code_maps(tech: list, positions: list, quote_snapshot: dict):
    """技术面/持仓/当日行情三个按裸代码索引的字典（行情只收 available 的）。"""
    tmap = {bare(x.get("code")): x for x in tech}
    pmap = {bare(x.get("代码")): x for x in positions}
    qmap = {
        bare(x.get("code")): x
        for x in quote_snapshot.get("quotes", [])
        if x.get("available")
    }
    return tmap, pmap, qmap


def _side_maps(day: str):
    """可选旁路输入：MFE/MAE 与资金流排名（缺失即空表，不硬失败）。"""
    # Load MFE/MAE data
    mfe_path = DATA / "holdings" / f"{day}_mfe_mae.json"
    mfe_map = {}
    if mfe_path.exists():
        mfe_data = json.loads(mfe_path.read_text(encoding="utf-8"))
        mfe_map = {x["code"]: x for x in mfe_data.get("holdings", []) if "code" in x}
    # Load fund flow rank
    ff_path = DATA / "market" / f"{day}_fund_flow_rank.json"
    ff_map = {}
    if ff_path.exists():
        ff_data = json.loads(ff_path.read_text(encoding="utf-8"))
        ff_map = {x["code"]: x for x in ff_data.get("stock_rank", []) if "code" in x}
    return mfe_map, ff_map, mfe_path, ff_path


def _total_assets(positions: list) -> float | None:
    """仅从完整快照估计账户权益；待重估行里的旧金额/比例一律不可用。"""
    asset_samples = []
    for row in positions:
        if row.get("snapshot_status") == "pending_close_revaluation":
            continue
        amount = optional_finite(row.get("持有金额"))
        weight = optional_finite(row.get("仓位占比"))
        if amount is not None and amount > 0 and weight is not None and weight > 0:
            asset_samples.append(amount / weight)
    return sorted(asset_samples)[len(asset_samples) // 2] if asset_samples else None


def _news_interest(pmap: dict, today: list, sectors: list):
    """§2 事实核对的交集面：持仓代码 ∪ 当日成交代码，外加这些票所属板块名
    （matched_themes 命中持仓板块也算交集）。

    ⚠️ 2026-08-28 修：板块名要读 `theme_name`——生产上的 sector_technical_summary
    落的就是这个键（`sector`/`name` 只是旧形状/测试形状），漏了它 hold_sectors
    在生产上恒为空，digest 的主题交集这条腿等于没有。"""
    hold_codes = set(pmap) | {bare(x.get("代码")) for x in today}
    hold_sectors = {
        s
        for c in hold_codes
        for s in (
            sector_for(c, sectors).get("sector")
            or sector_for(c, sectors).get("theme_name")
            or sector_for(c, sectors).get("name"),
        )
        if s
    }
    return hold_codes, hold_sectors


def _position_summary(revalued: list, day: str):
    """总仓位须同时满足行情完整、逐票比例完整；空集合绝不合成为 0。"""
    quotes_current = bool(revalued) and all(
        optional_finite(x.get("close")) is not None and x.get("price_date") == day
        for x in revalued
    )
    weights = [optional_finite(x.get("position_pct")) for x in revalued]
    weights_complete = bool(revalued) and all(x is not None for x in weights)
    actual_position = (
        sum(x for x in weights if x is not None)
        if quotes_current and weights_complete
        else None
    )
    if actual_position is not None:
        position_text = f"{actual_position:.1%}"
    elif quotes_current:
        position_text = "待确认（缺可信账户权益或有效仓位快照）"
    else:
        position_text = "待确认（当日持仓行情不完整）"
    return quotes_current, actual_position, position_text


def build_payload(
    day: str,
    audit: dict,
    unavailable: list,
    amv: dict,
    news: dict,
    execution: dict,
    enrichment: dict,
    indices: list,
    quality: dict,
    revalued: list,
    next_plan: dict,
    today: list,
    actual_position,
    quotes_current: bool,
    technical_dates: list,
    technical_current: bool,
    gate: dict,
    out,
) -> dict:
    """落盘 JSON payload（`require("final_review")` 校验的形状）。

    ⚠️ `theme_lifecycles`/`rule_review` 不再进 md（§4/§7 已于 v0.136 撤下/替换），
    但保留在 payload —— final_review_validator 的 REQUIRED_JSON_KEYS 钉着这两个键。"""
    return {
        "date": day,
        "audit": audit,
        "report_quality": "degraded" if unavailable else "complete",
        "amv": amv,
        "news_digest": news,
        "execution_review": execution,
        "theme_lifecycles": enrichment.get("theme_lifecycles") or [],
        "indices": indices,
        "market_quality_checks": quality.get("checks") or [],
        "revalued_positions": revalued,
        "next_day_plan": next_plan,
        "rule_review": enrichment.get("rule_review") or {},
        "unavailable": unavailable,
        "recorded_trade_count": len(today),
        "reference_position_pct": actual_position,
        "quotes_current": quotes_current,
        "technical_dates": technical_dates,
        "technical_current": technical_current,
        "precise_quantity_allowed": bool(
            gate.get("position_gate", {}).get("allow_precise_quantity")
        ),
        "output": str(out),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--no-trades-confirmed", action="store_true")
    args = ap.parse_args()
    day = args.date
    paths = _input_paths(day)
    _check_mandatory(paths)
    chief, market, gate, tech, sectors, quote_snapshot, news, execution, enrichment = (
        _load_inputs(paths)
    )
    positions = load(DATA / "trades" / "current_positions.json", [])
    trades = load(DATA / "trades" / "trades_stock.json", [])
    today = [x for x in trades if str(x.get("成交日期", "")).startswith(day)]
    amv = market.get("amv_0", {})
    value, regime = _check_amv_gate(amv, args, today)

    tmap, pmap, qmap = _code_maps(tech, positions, quote_snapshot)
    mfe_map, ff_map, mfe_path, ff_path = _side_maps(day)
    # 可选输入（v0.136 新增三个，缺失降级不硬失败）：RSS 全量证据（§2 兜底）、
    # 持仓板块映射（§2 关键词）、板块涨跌幅榜（§4，#26 采集器产物）。
    rss_path = DATA / "news" / "rss" / "normalized" / f"{day}_rss_evidence.json"
    mapping_path = DATA / "holdings" / f"{day}_holding_sector_mapping.json"
    rank_path = DATA / "sectors" / "daily_rank" / f"{day}.json"
    rss_evidence = load(rss_path, None) if rss_path.exists() else None
    sector_mapping = load(mapping_path, [])
    freshness = gate.get("position_freshness", {})
    technical_dates = sorted(
        {str(x.get("latest_date")) for x in tech if x.get("latest_date")}
    )
    technical_current = technical_dates == [day]
    total_assets = _total_assets(positions)
    # 持仓计划（v0.83 Phase C）：只喂影子判定与 §5 影子对比渲染，不进任何既有字段。
    plan_positions = load_plans().get("positions", {})
    revalued = revalue_positions(
        day,
        ff_map,
        mfe_map,
        pmap,
        qmap,
        regime,
        sectors,
        tmap,
        total_assets,
        plans=plan_positions,
    )
    quotes_current, actual_position, position_text = _position_summary(revalued, day)
    indices = index_rows(market)

    quality = chief.get("market_quality") or {}
    checks = {x.get("field"): x for x in quality.get("checks") or []}
    # 可审计块（原待办 #29，已实现）：8 个强制输入 + 持仓/台账 + 可选输入（缺失者留「缺失」标记）
    audit = report_audit.build(
        day,
        "close_review",
        [
            *paths.values(),
            DATA / "trades" / "current_positions.json",
            DATA / "trades" / "trades_stock.json",
            mfe_path,
            ff_path,
            rss_path,
            mapping_path,
            rank_path,
        ],
    )
    # ⚠️ 标题区角色行必须留在 main 本体：test_daily_report 用 inspect.getsource(main) 钉住它。
    _amv_alert = _amv_crossing_alert(value)  # 越线提示（不阻断，v0.378）
    freshness_reason = (
        str(freshness.get("reason") or "").split("，持仓已按增量成交更新", 1)[0]
        or "无补充说明"
    )
    lines = [
        f"# {day} 最终盘后复盘",
        "",
        "> 角色（v0.613 owner 定版）：**盘后=复盘纠错 + 条件化预案主产地** ｜ "
        "盘前=信息处理 + 核心结论。",
        f"> 生成时间：{cn_now().strftime('%Y-%m-%d %H:%M:%S')}",
        *report_audit.render_md(audit),
        f"> 报告质量：**{'complete' if not enrichment.get('unavailable') and news.get('status') == 'complete' else 'degraded'}**",
        f"> 0AMV当日变动：**{float(value):+.2f}%**{_amv_source_label(amv)}；有效状态：**{regime}**",
        *([_amv_alert] if _amv_alert else []),
        f"> 今日实际交易：**{'无交易动作' if not today else str(len(today)) + '笔'}**",
        f"> 持仓确认：**{freshness.get('status')}** — {freshness_reason}",
        "",
    ]
    # v0.613：删除计划/执行对账表，原纪律检查提升为「当日交易记录 review」。
    render_habit_check(
        lines, revalued, execution, plans=plan_positions, regime=regime, tmap=tmap
    )
    render_news(lines, news, evidence=rss_evidence)

    render_market(lines, checks, chief, indices, market=market)

    # §4 只保留板块榜；市场温度已并入 §3.2。
    rank, rank_source = _sector_rank(day)
    render_sector_board(lines, market, rank, rank_source)

    render_holdings(lines, enrichment, revalued, day, position_text=position_text)

    # 预案仍写入机器接口供其他链路使用，但 v0.613 起不在 1700 正文展示。
    next_plan = enrichment.get("next_day_plan") or {}

    unavailable = list(
        dict.fromkeys(
            (enrichment.get("unavailable") or [])
            + (news.get("missing") or [])
            + (execution.get("missing") or [])
        )
    )

    out = daily_report_dir(day, REV) / f"{day}_1700_final_review.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = build_payload(
        day,
        audit,
        unavailable,
        amv,
        news,
        execution,
        enrichment,
        indices,
        quality,
        revalued,
        next_plan,
        today,
        actual_position,
        quotes_current,
        technical_dates,
        technical_current,
        gate,
        out,
    )
    # .json 机器接口改道 data/review/（v0.179）；目录未必存在，写方负责建。
    json_out = REVIEW_JSON_DIR / f"{day}_final_review.json"
    json_out.parent.mkdir(parents=True, exist_ok=True)
    require("final_review", payload)
    json_out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    print(out)
    print(json_out)


if __name__ == "__main__":
    main()
