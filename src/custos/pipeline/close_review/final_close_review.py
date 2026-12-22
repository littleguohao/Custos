# -*- coding: utf-8 -*-
"""Final close review with news, market, theme, holdings and execution audit."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from custos.pipeline.holdings.b1_holding_state import evaluate as evaluate_b1_holding
from custos.pipeline.holdings.b1_holding_state import (
    first_stop_price,
)  # v0.682 补仓不动止损
from custos.pipeline.holdings.b1_holding_state import shadow_compare_line
from custos.pipeline.holdings.plan_shadow_ledger import (
    append_shadow_safe,
    drain_write_failures,
)

from custos.pipeline.close_review.holding_bbi import intraday_bbi_basis
from custos.pipeline.market_timing.sector_daily_rank import (  # noqa: E402  L3 同层，#26 采集器口径复用
    pct_on,
    read_close_series,
)

from custos.core.paths import (
    cn_now,
    DATA,
    REVIEW_DIR,
    REVIEWS,
    TRADES_DIR,
    daily_report_dir,
)  # noqa: E402
from custos.core import report_audit  # noqa: E402
from custos.core.b1_thresholds import J_LOW_THRESHOLD  # noqa: E402  L0，J<13 硬门槛唯一来源
from custos.core.code_utils import (  # noqa: E402
    clean_code,
    hk_display_code,
    is_hk_position,
    market_of,
)
from custos.core.paths import read_json as load  # noqa: E402
from custos.core.code_utils import bare_code as bare  # noqa: E402
from custos.core.code_utils import finite  # noqa: E402
from custos.core.code_utils import fnum as optional_finite  # noqa: E402
from custos.core.fmt import pct_text  # noqa: E402
from custos.datasource.news.cls_priority import (  # noqa: E402
    cls_collection_issue,
    presented_cls_priority,
    render_cls_article,
)
from custos.datasource.news.industry_news import impact_narrative  # noqa: E402
from custos.datasource.news.us_market_news import render_us_market_news  # noqa: E402
from custos.pipeline.close_review.us_ai_event_window import (  # noqa: E402  v0.676 TODO #139
    render_us_ai_event_window,
)
from custos.core.contracts import require  # noqa: E402
from custos.core.exit_rules import LOSS_REDUCTION_PCT  # noqa: E402  L0，−7% 减仓线唯一来源
from custos.core.trades.position_plans import load_plans  # noqa: E402  L2，持仓计划影子读取
from custos.pipeline.market_timing.amv_state import (  # noqa: E402  L3 同层，0AMV 阈值唯一来源
    AMV_LONG_PCT,
    AMV_SHORT_PCT,
)
from custos.core.paths import read_json_or  # noqa: E402  v0.625 读 JSON 唯一写法
from custos.core.paths import write_json  # noqa: E402  v0.625 写 JSON 唯一写法
from custos.core.paths import positions_file  # noqa: E402  v0.627 单一定义
from custos.pipeline.market_timing.amv_state import daily_zone  # noqa: E402  v0.628 0AMV 分区唯一实现
from custos.core.paths import amv_ledger_file  # noqa: E402  v0.627 单一定义
from custos.pipeline.close_review import phase_position as pp  # noqa: E402  v0.702 只描述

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


def render_news(lines, news, evidence=None, day: str = ""):
    """§2：只按新闻热度与重点行业影响筛选，不提供持仓关键词匹配入口。"""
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
    # v0.634：按报告日取采集状态——新闻摘要缺失时兜底 news 没有 date，原写法会漏掉提示
    collection_issue = cls_collection_issue(day or str(news.get("date") or ""))
    if collection_issue or priority:
        lines += [
            "### 财联社重点栏目（文章链接）",
            "",
            "> 仅展示当日 08:50～17:00、当日 0905 未收录的文章；点击标题查看原文，不影响交易权限。",
            "",
        ]
        if collection_issue:
            lines.append(f"- ⚠️ {collection_issue}。")
        if priority:
            lines += [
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


#: 港股行的 B1 占位（v0.635，TODO #138）：B1 规则与 A 股行情源都不覆盖港股，不判、不写影子台账
HK_B1_STATE: dict = {
    "applicable": False,
    "final_priority": "—",
    "final_action": "不适用",
    "final_reason": "港股，A 股 B1 规则与行情源不覆盖",
    "signals": [],
    "shadow": None,
}


def _account_market_values(account: dict | None) -> dict[str, float]:
    """投资账本快照逐票市值 {补零 6 位代码: 市值}（与本地持仓同一代码口径，v0.635）。"""
    out: dict[str, float] = {}
    for row in (account or {}).get("holdings") or []:
        value = optional_finite(row.get("market_value"))
        if value is not None:
            out[clean_code(row.get("code"))] = value
    return out


def account_hk_codes(account: dict | None) -> set[str]:
    """投资账本快照里的港股代码（原始代码为 5 位 / 带 .HK）⇒ 补零 6 位口径。"""
    return {
        clean_code(row.get("code"))
        for row in (account or {}).get("holdings") or []
        if is_hk_position({"代码": str(row.get("code") or "")})
    }


def _hk_row(code: str, position: dict, quantity: float, cost: float, mv, total_assets):
    """港股持仓行：市值与仓位取 16:50 投资账本快照；收盘 / 盈亏 / 技术面 / B1 一律不适用（v0.635）。"""
    return {
        "code": code,
        "display_code": hk_display_code(code),
        "market": "HK",
        "a_share": False,
        "name": position.get("名称"),
        "quantity": quantity,
        "cost": cost,
        "close": None,
        "price_date": None,
        "price_time": None,
        "technical_date": None,
        "market_value": mv,
        "market_value_source": "投资账本 16:50 快照" if mv is not None else None,
        "pnl_pct": None,
        "position_pct": mv / total_assets if mv is not None and total_assets else None,
        "trend": None,
        "box": None,
        "bbi": {"available": False, "signal": "不适用"},
        "b1_holding_state": dict(HK_B1_STATE),
        "sector": "港股",
        "index": "港股（无 A 股指数代理）",
        "mfe_pct": None,
        "mae_pct": None,
        "main_net_inflow": None,
        "main_net_pct": None,
    }


def revalue_positions(
    day,
    ff_map,
    mfe_map,
    pmap,
    qmap,
    regime,
    sectors,
    tmap,
    total_assets,
    plans=None,
    account=None,
):
    """按当日行情重估每只持仓，返回逐票字典列表。

    2026-08-07 从 `main`（原 210 行）抽出。抽的是**数据计算**，与下面的
    `render_*` 分开 —— 重估逻辑因此可以单测，不必先铺一整份报告的上游产物。

    ``plans`` 是 position_plans 的 positions 节（{代码: 计划}），只喂给
    ``evaluate`` 的影子判定 —— 不影响 close/pnl/任何既有字段。

    v0.635（TODO #138）：港股行（``is_hk_position``，或投资账本快照里是港股代码）不取 A 股行情、
    不判 B1、不写影子台账；市值取 ``account``（16:50 投资账本快照）的逐票市值。
    """
    plans = plans or {}
    account_mv = _account_market_values(account)
    hk_from_account = account_hk_codes(account)
    revalued = []
    for code, position in pmap.items():
        if is_hk_position(position) or clean_code(code) in hk_from_account:
            if not is_hk_position(position):
                print(
                    f"[WARN] {code} {position.get('名称')} 在投资账本快照里是港股代码，"
                    "但未登记 code_utils.HK_LEDGER_CODES：A 股采集链会按同号 A 股取价，请补登记",
                    file=sys.stderr,
                )
            revalued.append(
                _hk_row(
                    code,
                    position,
                    finite(position.get("持有数量")),
                    finite(position.get("单位成本")),
                    account_mv.get(clean_code(code)),
                    total_assets,
                )
            )
            continue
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
                "a_share": True,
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
        # v0.633：盘中快照整链删除，只用 vipdoc 日线涨跌幅
        change_pct = row.get("daily_change_pct")
        indices.append(
            {
                "name": name,
                "close": row.get("latest_close"),
                "change_pct": change_pct,
                "above_ma25": row.get("above_ma25"),
                "above_ma60": row.get("above_ma60"),
                "above_ma144": row.get("above_ma144"),
                "above_ma240": row.get("above_ma240"),
            }
        )
    return indices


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


def render_phase_position(lines, day, regime, chief, prev, actual_position, execution):
    """§3.3 市场阶段与仓位（v0.702，复盘去失真第 2 步）：只描述，口径见 ``phase_position`` 模块头。

    ⚠ 0AMV 背景（R51 参考数）仍只在 18:00 候选表头（v0.515 owner 定）；这里只给段内第几天。"""
    prev_review, prev_day = prev
    streak = None
    ledger = amv_ledger_file(DATA / "market")
    try:
        if ledger.exists():
            streak = pp.amv_streak(ledger.read_text(encoding="utf-8").splitlines(), day)
    except (OSError, ValueError, KeyError, TypeError):
        streak = None  # 段内天数只描述，台账读不了不打断复盘
    pool = (
        read_json_or(DATA / "stock_pool" / f"{prev_day}_stock_pool.json", None)
        if prev_day
        else None
    )
    buy = pp.buyable(pool)
    plan = (prev_review or {}).get("next_day_plan") or {}
    facts = pp.day_facts(
        regime_prev=pp.prev_regime(prev_review),
        cap_today=pp.cap_from_range(plan.get("total_position_range")),
        cap_next=pp.cap_from_range(chief.get("total_position_range")),
        position=actual_position,
        buyable_prev=buy,
        bought=pp.bought_codes(execution),
    )
    lines += pp.render_lines(
        facts, prev_day=prev_day, streak=streak, regime=regime, buyable_prev=buy
    )
    return facts


def _sector_name_map() -> dict:
    """板块名称表（tdxzs.cfg）；不可用返回空 —— 兜底榜退化为代码名，不算失败。"""
    try:
        from custos.datasource.local_tdx import tq_sector  # noqa: PLC0415 惰性：与 sector_daily_rank 同例
    except Exception:  # noqa: BLE001 —— 导不到同样只影响展示名
        return {}
    return tq_sector.load_sector_names_or_empty()  # v0.624 唯一实现在 tq_sector


def _sector_rank_fallback(day: str, index_dir) -> dict | None:
    """sector_daily_rank 当日产物缺失时的兜底：用板块指数缓存
    （17:00/18:00 链的 refresh_sector_index 每日更新）自算当日涨跌幅 TOP10。
    宇宙口径向 #26 采集器对齐（名称表可得时
    只收 行业(2)+概念(4)）；缓存无当日数据返回 None。"""
    name_map = _sector_name_map()
    rows: list[dict] = []
    for path in sorted(index_dir.glob("*.csv")):
        code = bare(path.name)  # 文件名 880431.csv → 880431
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


#: v0.683（owner 2026-12-11）：同一 TDX 细分行业持仓达到这个数就提醒（A 股同板块常同涨同跌，3 只同板块约等于 1 只大仓）
SAME_INDUSTRY_WARN = 3


def _holding_industry_map() -> dict[str, str]:
    """持仓 → TDX 细分行业（与 1800 候选表「板块」列同源）；取不到返回 {}。"""
    try:
        from custos.pipeline.screening.enrich_candidates import (  # noqa: PLC0415 惰性：只在 1700 §5 用
            build_stock_industry_map,
        )

        return build_stock_industry_map()
    except Exception:  # noqa: BLE001
        return {}


def portfolio_risk_lines(
    revalued: list, plans: dict | None, total_assets, industry_map: dict | None
) -> list[str]:
    """组合层两项（v0.683，只展示不拦截）：

    - 在险资金 = Σ 持仓数量 × max(收盘 − 止损价, 0)，即所有持仓同时跌到止损价会再亏多少；止损价 = 补过仓取首次买入时的止损价，
      其余取持仓计划止损价，无计划按持仓成本 × (1 + loss_reduction)（−7%）；收盘已在止损价下方的单列。
    - 同细分行业持仓：2 只及以上的行业列出只数与合计仓位，达到 ``SAME_INDUSTRY_WARN`` 只标 ⚠️。
    """
    plans = plans or {}
    a_rows = [x for x in revalued if x.get("a_share", True)]
    risk, below, unknown = 0.0, [], []
    for row in a_rows:
        plan = plans.get(row["code"]) or {}
        close = optional_finite(row.get("close"))
        qty = optional_finite(row.get("quantity"))
        cost = optional_finite(row.get("cost"))
        stop = first_stop_price(plan)
        if stop is None:
            stop = optional_finite((plan.get("stop") or {}).get("price"))
        if stop is None and cost is not None:
            stop = cost * (1 + LOSS_REDUCTION_PCT)
        name = row.get("name") or row["code"]
        if close is None or qty is None or stop is None:
            unknown.append(name)
            continue
        if close <= stop:
            below.append(f"{name}（收盘 {close:.2f} ≤ 止损 {stop:.2f}）")
        risk += qty * max(close - stop, 0.0)
    eq = optional_finite(total_assets)
    risk_text = f"{risk:,.0f} 元" + (
        f"，占权益 {risk / eq:.1%}" if eq else "（缺账户权益，比例待确认）"
    )
    out = [
        "",
        f"- 在险资金（所有 A 股持仓同时跌到止损价会再亏多少，只展示）：**{risk_text}**"
        + (f"；已在止损价下方：{'、'.join(below)}" if below else "")
        + (f"；待确认：{'、'.join(unknown)}" if unknown else "")
        + (
            f"；港股 {len(revalued) - len(a_rows)} 只未计"
            if len(a_rows) < len(revalued)
            else ""
        ),
    ]
    if not a_rows:
        return out
    if not industry_map:
        out.append("- 同细分行业持仓：行业映射不可用（缺 TQ 板块映射），未检查")
        return out
    groups: dict[str, list] = {}
    for row in a_rows:
        groups.setdefault(industry_map.get(row["code"]) or "未知", []).append(row)
    multi = sorted(
        ((k, v) for k, v in groups.items() if len(v) >= 2 and k != "未知"),
        key=lambda kv: -len(kv[1]),
    )
    if not multi:
        out.append("- 同细分行业持仓：没有 2 只及以上的行业")
        return out
    parts = []
    for ind, rows in multi:
        w = [optional_finite(r.get("position_pct")) for r in rows]
        w_text = (
            f"，合计仓位 {sum(x for x in w if x is not None):.1%}"
            if all(x is not None for x in w)
            else ""
        )
        flag = " ⚠️" if len(rows) >= SAME_INDUSTRY_WARN else ""
        parts.append(
            f"{ind} {len(rows)} 只{flag}（{'、'.join(r.get('name') or r['code'] for r in rows)}{w_text}）"
        )
    out.append(
        f"- 同细分行业持仓（≥{SAME_INDUSTRY_WARN} 只标 ⚠️，只提醒）：" + "；".join(parts)
    )
    return out


def render_holdings(
    lines,
    enrichment,
    revalued,
    day,
    position_text="待确认",
    *,
    plans=None,
    total_assets=None,
    industry_map=None,
):
    """§5 持仓诊断；缺账户权益时展示市值，但不做虚假的仓位/超限结论。"""
    market_values = [optional_finite(x.get("market_value")) for x in revalued]
    if revalued and all(x is not None for x in market_values):
        market_value_text = f"{sum(x for x in market_values if x is not None):,.2f} 元"
    else:
        market_value_text = "待确认（部分持仓缺行情）"
    hk_rows = [x for x in revalued if not x.get("a_share", True)]
    lines += [
        "",
        "## 5. 持仓逐只诊断与仓位审计",
        "",
        f"- 收盘持仓市值合计：**{market_value_text}**；总仓位：**{position_text}**。",
        "",
        *(
            [
                "- 港股持仓：A 股行情源与 B1 规则不覆盖，市值与仓位取 16:50 投资账本快照，"
                "收盘 / 盈亏 / 技术面不展示。",
                "",
            ]
            if hk_rows
            else []
        ),
        "| 代码 | 名称 | 收盘/成本 | 盈亏 | 仓位 | MFE/MAE | 主力净流入 | 走势 | BBI | B1动作 | 原始逻辑/相对板块 |",
        "|---|---|---|---:|---:|---|---:|---|---|---|---|",
    ]
    diagnoses = {
        bare(x.get("code")): x for x in enrichment.get("holding_diagnoses") or []
    }
    for row in revalued:
        if not row.get("a_share", True):
            pos_text = (
                "待确认"
                if row["position_pct"] is None
                else f"{row['position_pct']:.1%}"
            )
            mv = row.get("market_value")
            mv_text = "市值待确认" if mv is None else f"市值 {mv:,.2f}"
            b1 = row["b1_holding_state"]
            lines.append(
                f"| {row.get('display_code') or row['code']} | {row['name']} | 港股（{mv_text}） | — | "
                f"{pos_text} | — | — | — | 不适用 | {b1['final_action']}：{b1['final_reason']} | 港股/— |"
            )
            continue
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
            f"| {row['code']} | {row['name']} | {close_text} | {pnl_text} | {pos_text} | {mfe_text} | {ff_text} | {row['trend']}/{row['box']} | {row['bbi']['signal']} | {b1['final_priority']} {b1['final_action']}：{b1['final_reason']} | {diagnosis.get('original_holding_logic', 'B1策略')}/{diagnosis.get('relative_to_sector', 'unavailable')} |"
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
    if revalued:
        lines += portfolio_risk_lines(revalued, plans, total_assets, industry_map)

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
        if not row.get("a_share", True):
            continue  # 港股不判 B1，也不写影子台账（v0.635）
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


# 「当日交易记录 review」出场 / 止盈判读口径（v0.703 修正；v0.701 初版，owner 2026-12-21「开始吧」）：
# 只按 live 规则引擎 ``holdings.b1_holding_state`` 产出的信号判（阈值单源 exit_rules），**按收盘触发、下一交易日执行**——
# 前一交易日收盘已触发、今日仍未执行 = 已触发未执行；清仓看剩余持仓，减仓 / 止盈看是否卖出；今日新触发 = 明日执行提醒，不算违规。
# 🔄 v0.136（2026-08-28）口径：今日收盘越过计划止损价 / −7% 线且当日未卖就点名「扛单」——今日收盘才越线的根本来不及卖，
# 计划止损价又是影子计划口径（不是 live）；只看 −7%，−10% 止损与 BBI 两日跌破清仓都没查。

#: 清仓类出场规则（一次触发即应清掉；仍持有即未执行）
FULL_EXIT_SIGNALS = {
    "hard_loss": "−10% 止损",
    "bbi_two_close_breach": "连续 2 日收盘跌破 BBI 清仓",
}
#: 减仓 / 止盈类（触发当天的下一交易日卖出一部分即算执行；之后状态持续不再重复点名）
PARTIAL_EXIT_SIGNALS = {
    "loss_reduction": "−7% 减仓",
    "averaged_stop_breach": "补仓后跌破首次买入时的止损价",
}
TP_SIGNALS = {
    "two_bull_profit_take": "双中大阳分批止盈",
    "plan_tp_scale_out": "影子计划分批止盈",
}
PREV_REVIEW_LOOKBACK_DAYS = 10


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
        if is_hk_position({"代码": code, "名称": row.get("name") or ""}):
            continue  # 港股买入不按 A 股 B1 买点判（v0.635）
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


def _down_add_hits(execution: dict, revalued: list) -> list:
    """向下补仓（v0.682，owner 2026-12-11「加仓只加盈利单」）：当日买入一只**之前已持有**的票，且买入均价低于持仓成本。

    持仓成本 = 券商快照的单位成本（摊薄 / 保本口径）。买入价 < 买入前成本 ⇔ 买入价 < 买入后摊薄成本，所以快照更新与否都能判。
    之前已持有 = 当前数量 − 当日买入 + 当日卖出 > 0。只提醒，不拦截。"""
    by_code = {bare(r.get("code")): r for r in revalued if r.get("a_share", True)}
    hits = []
    for row in execution.get("rows") or []:
        code = bare(row.get("code"))
        held = by_code.get(code)
        trades = row.get("actual_trades") or []
        buys = [t for t in trades if t.get("交易类别") == "买入"]
        if not buys or held is None:
            continue
        qty_buy = sum(finite(t.get("成交数量")) or 0.0 for t in buys)
        qty_sell = sum(
            finite(t.get("成交数量")) or 0.0
            for t in trades
            if t.get("交易类别") == "卖出"
        )
        amount = sum(
            (finite(t.get("成交价格")) or 0.0) * (finite(t.get("成交数量")) or 0.0)
            for t in buys
        )
        qty = optional_finite(held.get("quantity"))
        cost = optional_finite(held.get("cost"))
        if qty is None or cost is None or qty_buy <= 0 or amount <= 0:
            continue
        if qty - qty_buy + qty_sell <= 0:
            continue  # 当日新开仓，不是补仓
        avg = amount / qty_buy
        if avg < cost:
            hits.append(
                (
                    code,
                    held.get("name") or row.get("name") or code,
                    f"买入均价 {avg:.2f} 低于持仓成本 {cost:.3f}",
                )
            )
    return hits


def _prev_review(day: str) -> tuple[dict | None, str | None]:
    """最近一份早于 day 的 final_review JSON（向回最多 10 个自然日）→ (review, 日期)；找不到 (None, None)。"""
    from datetime import date, timedelta  # noqa: PLC0415

    cursor = date.fromisoformat(str(day)[:10]) - timedelta(days=1)
    for _ in range(PREV_REVIEW_LOOKBACK_DAYS):
        data = read_json_or(
            REVIEW_JSON_DIR / f"{cursor.isoformat()}_final_review.json", None
        )
        if isinstance(data, dict):
            return data, cursor.isoformat()
        cursor -= timedelta(days=1)
    return None, None


def _rule_signal_map(revalued: list | None) -> dict[str, set[str]]:
    """持仓行 → {裸代码: 命中的出场 / 止盈信号名}（含影子计划止盈；港股不判）。"""
    known = {*FULL_EXIT_SIGNALS, *PARTIAL_EXIT_SIGNALS, *TP_SIGNALS}
    out: dict[str, set[str]] = {}
    for row in revalued or []:
        if not row.get("a_share", True):
            continue
        b1 = row.get("b1_holding_state") or {}
        names = {x.get("signal") for x in b1.get("signals") or []}
        names |= {
            x.get("signal") for x in (b1.get("shadow") or {}).get("signals") or []
        }
        hit = {n for n in names if n in known}
        if hit:
            out[bare(row.get("code"))] = hit
    return out


def _label(names) -> str:
    table = {**FULL_EXIT_SIGNALS, **PARTIAL_EXIT_SIGNALS, **TP_SIGNALS}
    return "、".join(table[n] for n in sorted(names, key=list(table).index))


def _habit_hits(
    revalued: list,
    execution: dict,
    sold: set,
    regime,
    tmap: dict,
    prev: tuple[dict | None, str | None] = (None, None),
    prev2: tuple[dict | None, str | None] = (None, None),
) -> dict[str, list]:
    """逐票判读 → {overdue_exit, overdue_tp, new_exit, new_tp, buy, unknown}。

    - 清仓类（v0.703）：前一交易日收盘已触发、今日仍有剩余持仓 ⇒ overdue；部分卖出不算执行，数量归零才算清完；
    - 减仓 / 止盈类：只在**首次触发**的下一交易日判——前一交易日触发、再前一份复盘没有，且前一交易日与今日都没卖 ⇒ overdue；有一次卖出即算执行；
    - 今日收盘新触发（前一交易日没有）⇒ new（明日执行提醒）；全清信号在部分卖出后仍持有，仍列明日执行；
    - 找不到前一交易日复盘 ⇒ 不判 overdue，由调用方标 unavailable；前一日卖出明细缺失时，减仓 / 止盈列入 unjudged，不按无卖出处理。"""
    today = _rule_signal_map(revalued)
    p_map = _rule_signal_map((prev[0] or {}).get("revalued_positions"))
    p2_map = _rule_signal_map((prev2[0] or {}).get("revalued_positions"))
    prev_execution = (prev[0] or {}).get("execution_review") or {}
    sold_prev = _sold_codes(prev_execution) or set()
    # 前一日卖出明细缺失 ≠ 没有卖出：减仓 / 止盈的首次触发与是否已执行都不得猜。
    prev_sold_unknown = prev[0] is not None and not isinstance(
        prev_execution.get("rows"), list
    )
    out: dict[str, list] = {
        k: [] for k in ("overdue_exit", "overdue_tp", "new_exit", "new_tp", "unjudged")
    }
    held = {bare(r.get("code")): r for r in revalued if r.get("a_share", True)}
    for code, row in held.items():
        # 全清看剩余数量，不是「有过卖出」。部分卖出后仍持有 ⇒ 清仓规则仍未执行；
        # 减仓 / 止盈则有一次卖出即可视为已执行（v0.703）。
        quantity = optional_finite(row.get("quantity"))
        if code in sold and quantity is not None and quantity <= 0:
            continue
        name = row.get("name") or code
        before = p_map.get(code, set())
        if prev[0] is not None:
            full = before & set(FULL_EXIT_SIGNALS)
            part = {
                n
                for n in before & {*PARTIAL_EXIT_SIGNALS, *TP_SIGNALS}
                if prev2[0] is not None
                and not prev_sold_unknown
                and n not in p2_map.get(code, set())
                and code not in sold_prev
            }
            if (prev2[0] is None or prev_sold_unknown) and before & {
                *PARTIAL_EXIT_SIGNALS,
                *TP_SIGNALS,
            }:
                out["unjudged"].append((code, name))
            exits = full | (
                (part & set(PARTIAL_EXIT_SIGNALS)) if code not in sold else set()
            )
            tps = part & set(TP_SIGNALS) if code not in sold else set()
            if exits:
                out["overdue_exit"].append((code, name, _label(exits)))
            if tps:
                out["overdue_tp"].append((code, name, _label(tps)))
        new = today.get(code, set()) - before
        # 今日卖出过的票，部分减仓 / 止盈算已执行；但全清信号仍看剩余持仓。
        new_exit = new & {*FULL_EXIT_SIGNALS, *PARTIAL_EXIT_SIGNALS}
        if code in sold:
            new_exit &= set(FULL_EXIT_SIGNALS)
        if new_exit:
            out["new_exit"].append((code, name, _label(new_exit)))
        new_tp = new & set(TP_SIGNALS) if code not in sold else set()
        if new_tp:
            out["new_tp"].append((code, name, _label(new_tp)))
    buy_hits, buy_unknown = _buy_point_hits(execution, regime, tmap or {})
    buy_hits += [
        (c, n, b + "，向下补仓（加仓只加盈利单；止损仍按首次买入时的止损价）")
        for c, n, b in _down_add_hits(execution, revalued)
    ]
    out["buy"] = buy_hits
    out["unknown"] = buy_unknown
    return out


def render_habit_check(
    lines,
    revalued,
    execution,
    plans=None,
    regime=None,
    tmap=None,
    trade_data_unknown=False,
    prev=(None, None),
    prev2=(None, None),
):
    """§1 当日交易记录 review（v0.703 修正执行判定；v0.701 改口径，见本节上方注释）：
    ① 出场规则已触发未执行；② 买入不符合策略买点（空头期买入 / 买入日 J≥13 / 向下补仓）；
    ③ 应止盈未止盈；另列今日收盘新触发、明日应执行的提醒。数据缺失 fail-closed 如实降级，不冒充「无复发」。
    ``plans`` 只为调用兼容保留（v0.701 起不再用影子计划止损价判扛单）。"""
    del plans
    lines += [
        "",
        "## 1. 当日交易记录 review",
        "",
        "> 判读口径（v0.703）：按 live 出场规则（−10% 止损、连续 2 日收盘跌破 BBI 清仓、−7% 减仓、补仓后跌破首次止损价）"
        "与止盈信号判，**收盘触发、下一交易日执行**——前一交易日已触发、今日仍未执行才算未执行；今日新触发只作明日提醒。"
        "清仓类按剩余持仓判定，部分卖出但未清完仍点名；减仓 / 止盈类有一次卖出即算执行。"
        "买入违规 = 空头期买入 / 买入日 J≥13 / 向下补仓。数据缺失如实降级，不冒充无复发。",
        "",
    ]
    if trade_data_unknown:
        lines.append(
            "- `unavailable`：当日成交待确认（台账无记录，但未取得当日无交易确认）"
            " —— 本节未执行检查（不等于无交易或无复发）。"
        )
        return
    sold = _sold_codes(execution)
    if sold is None:
        lines.append(
            "- `unavailable`：execution_review 缺 `rows`，无法核对当日卖出成交"
            " —— 本节未执行检查（不等于无复发）。"
        )
        return
    hits = _habit_hits(revalued, execution, sold, regime, tmap, prev=prev, prev2=prev2)
    violations = hits["overdue_exit"] or hits["buy"] or hits["overdue_tp"]
    for code, name, basis in hits["overdue_exit"]:
        execution_note = (
            "今日有卖出成交，但仍未清完" if code in sold else "今日无该票卖出成交"
        )
        lines.append(
            f"- ⚠ **出场规则已触发未执行**：{code} {name} —— {basis}（{prev[1]} 收盘已触发），{execution_note}。"
        )
    for code, name, basis in hits["buy"]:
        lines.append(f"- ⚠ **买入不符合策略买点**：{code} {name} —— {basis}。")
    for code, name, basis in hits["overdue_tp"]:
        lines.append(
            f"- ⚠ **应止盈未止盈**：{code} {name} —— {basis}（{prev[1]} 收盘已触发），今日无该票卖出成交。"
        )
    if prev[0] is None:
        lines.append(
            "- `unavailable`：找不到前一交易日复盘，出场 / 止盈规则是否已延迟执行未判读（不等于无复发）。"
        )
    elif hits["unjudged"]:
        lines.append(
            "- `unavailable`：再前一份复盘或前一日卖出明细缺失，以下减仓 / 止盈信号的首次触发与执行状态无法判读："
            + "、".join(f"{c} {n}" for c, n in hits["unjudged"])
        )
    if (
        prev[0] is not None
        and not violations
        and not hits["unknown"]
        and not hits["unjudged"]
    ):
        lines.append("- 今日无复发：出场规则、买点、止盈均未检出违规（已核对）。")
    for code, name, basis in hits["new_exit"]:
        lines.append(f"- 📌 明日执行：{code} {name} —— 今日收盘触发{basis}。")
    for code, name, basis in hits["new_tp"]:
        lines.append(f"- 📌 明日执行：{code} {name} —— 今日收盘出现{basis}信号。")
    if hits["unknown"]:
        lines.append(
            "- `unavailable`：以下买入数据不足，买点判读未执行（不等于无复发）："
            + "、".join(f"{c} {n}" for c, n in hits["unknown"])
        )


def render_next_day_plan(lines: list, plan: dict | None) -> None:
    """## 6. 明日计划（v0.701，owner 2026-12-21）：机器接口 ``next_day_plan`` 的摘要回到正文——
    周报「计划内 / 计划外」用的就是这份计划，不显示等于拿一份没看到的计划判违规。
    只列总仓位区间、新开仓权限、禁止动作，以及有动作（P0~P2）的持仓；其余持仓只给数量。
    🔄 v0.613 删除的「6. 下一交易日条件化交易计划」长版不恢复，这里只是摘要。"""
    lines += ["", "## 6. 明日计划", ""]
    if not plan:
        lines.append(
            "- `unavailable`：本日未生成次日计划（enrichment 缺 next_day_plan）。"
        )
        return
    lines.append(
        f"- 总仓位区间：{plan.get('total_position_range') or 'unavailable'}；"
        f"新开仓权限：{plan.get('new_position_permission') or 'unavailable'}"
    )
    forbidden = [str(x) for x in plan.get("forbidden_actions") or [] if x]
    if forbidden:
        lines.append("- 禁止动作：" + "；".join(forbidden))
    rows = plan.get("holding_plans") or []
    act = [r for r in rows if r.get("priority") in ("P0", "P1", "P2")]
    for r in act:
        rng = r.get("reduction_pct_of_holding")
        red = ""
        if isinstance(rng, (list, tuple)) and len(rng) == 2 and rng[1]:
            red = (
                f"，建议减仓 {rng[0]}%~{rng[1]}%"
                if rng[0] != rng[1]
                else f"，建议减仓 {rng[1]}%"
            )
        lines.append(
            f"- {r.get('priority')} {r.get('code')} {r.get('name') or ''}：{r.get('direction')}{red}"
            f" —— {r.get('trigger') or ''}"
        )
    rest = len(rows) - len(act)
    if rest:
        lines.append(f"- 其余 {rest} 只持仓：按 B1 规则条件持有，无计划动作。")
    if not rows:
        lines.append("- 无持仓计划。")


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
    if daily_zone(v) in ("做多", "空头"):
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
    # v0.625（owner 2026-11-30「非关键输入改 read_json_or」）：旁路输入损坏也按缺失处理（原先损坏会让整份复盘报错）
    mfe_data = read_json_or(mfe_path, {})
    mfe_map = {
        x["code"]: x
        for x in (mfe_data.get("holdings", []) if isinstance(mfe_data, dict) else [])
        if "code" in x
    }
    # Load fund flow rank
    ff_path = DATA / "market" / f"{day}_fund_flow_rank.json"
    ff_data = read_json_or(ff_path, {})
    ff_map = {
        x["code"]: x
        for x in (ff_data.get("stock_rank", []) if isinstance(ff_data, dict) else [])
        if "code" in x
    }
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


def _account_equity(
    day: str, positions: list
) -> tuple[float | None, dict | None, Path, str | None]:
    """读取并核验投资账本权益；坏快照不得被旧持仓比例静默掩盖。"""
    from custos.core.contracts import check  # noqa: PLC0415

    path = TRADES_DIR / "account_snapshots" / f"{day}.json"
    if not path.exists():
        return _total_assets(positions), None, path, None
    snapshot = load(path, {})
    checked = check("account_equity_snapshot", snapshot)
    if not checked["valid"] or snapshot.get("date") != day:
        detail = "；".join(checked["errors"])[:240] or "快照日期不一致"
        return None, None, path, f"账户权益快照无效：{detail}"
    # v0.704：插件可能重复返回旧快照；lastSyncTime 变新也不能证明业务数据变新。
    from custos.datasource.tzzb_account import (  # noqa: PLC0415
        earlier_duplicate_snapshot,
    )

    duplicate = earlier_duplicate_snapshot(day, snapshot, TRADES_DIR)
    if duplicate is not None:
        return (
            None,
            None,
            path,
            f"账户权益快照与 {duplicate.stem} 完全重复，疑似陈旧缓存",
        )
    # v0.635：两边统一补零 6 位（本地持仓经 clean_code；投资账本港股原样 5 位，如 02158）
    local = {
        clean_code(row.get("代码")): optional_finite(row.get("持有数量"))
        for row in positions
    }
    remote = {
        clean_code(row.get("code")): optional_finite(row.get("quantity"))
        for row in snapshot.get("holdings") or []
    }
    mismatch = set(local) != set(remote) or any(
        local[code] is None or remote[code] is None or local[code] != remote[code]
        for code in set(local) & set(remote)
    )
    if mismatch:
        return None, None, path, "投资账本与本地持仓代码/数量不一致"
    return float(snapshot["total_asset"]), snapshot, path, None


def _position_summary(
    revalued: list,
    day: str,
    account: dict | None = None,
    account_error: str | None = None,
):
    """总仓位须满足行情、比例和账户对账；空账户在有效快照下可判 0。"""
    if not revalued and account is not None and not account.get("holdings"):
        return True, 0.0, "0.0%"
    # v0.635：A 股行要当日行情；港股行不取 A 股行情，要的是投资账本快照市值
    a_rows = [x for x in revalued if x.get("a_share", True)]
    hk_rows = [x for x in revalued if not x.get("a_share", True)]
    a_current = all(
        optional_finite(x.get("close")) is not None and x.get("price_date") == day
        for x in a_rows
    )
    hk_valued = all(optional_finite(x.get("market_value")) is not None for x in hk_rows)
    quotes_current = bool(revalued) and a_current and hk_valued
    weights = [optional_finite(x.get("position_pct")) for x in revalued]
    weights_complete = bool(revalued) and all(x is not None for x in weights)
    actual_position = (
        sum(x for x in weights if x is not None)
        if quotes_current and weights_complete
        else None
    )
    if actual_position is not None and account is not None:
        values = [optional_finite(x.get("market_value")) for x in revalued]
        if all(x is not None for x in values):
            local_mv = sum(x for x in values if x is not None)
            remote_mv = optional_finite(account.get("total_market_value"))
            tolerance = max(100.0, (remote_mv or 0.0) * 0.01)
            if remote_mv is None or abs(local_mv - remote_mv) > tolerance:
                actual_position = None
                account_error = "本地持仓市值与投资账本不一致"
    if actual_position is not None:
        position_text = f"{actual_position:.1%}"
    elif quotes_current and account_error:
        position_text = f"待确认（{account_error}）"
    elif quotes_current:
        position_text = "待确认（缺可信账户权益或有效仓位快照）"
    elif not a_current:
        position_text = "待确认（当日 A 股持仓行情不完整）"
    else:
        position_text = "待确认（港股市值缺 16:50 投资账本快照）"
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
    account_equity: dict | None = None,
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
        "account_equity": account_equity or {"status": "unavailable"},
    }


def _trade_data_unknown(
    today: list, execution: dict, no_trades_confirmed: bool = False
) -> bool:
    """台账空 ≠ 无交易；只有当日确认或真实成交才能排除未知。"""
    return (
        not today
        and not no_trades_confirmed
        and execution.get("no_trades_confirmed") is not True
    )


def _trade_status_text(
    today: list, execution: dict, no_trades_confirmed: bool = False
) -> str:
    if today:
        return f"{len(today)}笔"
    if _trade_data_unknown(today, execution, no_trades_confirmed):
        return "待确认（台账无当日成交，但未取得当日无交易确认）"
    return "无交易动作（已确认）"


def _check_trade_ledger_gate(
    today: list, execution: dict, no_trades_confirmed: bool = False
) -> None:
    """台账未获取且当日无交易也未确认 ⇒ 硬失败，拒绝生成 1700 报告。"""
    if _trade_data_unknown(today, execution, no_trades_confirmed):
        raise SystemExit(
            "trade ledger unavailable/unconfirmed; refusing to generate 1700 report "
            "(need same-day trades or no-trades confirmation)"
        )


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
    positions = load(positions_file(DATA / "trades"), [])
    trades = load(DATA / "trades" / "trades_stock.json", [])
    today = [x for x in trades if str(x.get("成交日期", "")).startswith(day)]
    _check_trade_ledger_gate(today, execution, args.no_trades_confirmed)
    trade_data_unknown = _trade_data_unknown(today, execution, args.no_trades_confirmed)
    trade_status_text = _trade_status_text(today, execution, args.no_trades_confirmed)
    amv = market.get("amv_0", {})
    value, regime = _check_amv_gate(amv, args, today)

    tmap, pmap, qmap = _code_maps(tech, positions, quote_snapshot)
    mfe_map, ff_map, mfe_path, ff_path = _side_maps(day)
    # 可选旁路证据：RSS 全量证据用于空态判断，板块涨跌幅榜供 §4 渲染。
    rss_path = DATA / "news" / "rss" / "normalized" / f"{day}_rss_evidence.json"
    rank_path = DATA / "sectors" / "daily_rank" / f"{day}.json"
    rss_evidence = load(rss_path, None) if rss_path.exists() else None
    freshness = gate.get("position_freshness", {})
    technical_dates = sorted(
        {str(x.get("latest_date")) for x in tech if x.get("latest_date")}
    )
    technical_current = technical_dates == [day]
    total_assets, account_snapshot, account_path, account_error = _account_equity(
        day, positions
    )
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
        account=account_snapshot,
    )
    quotes_current, actual_position, position_text = _position_summary(
        revalued,
        day,
        account=account_snapshot,
        account_error=account_error,
    )
    if account_snapshot is not None and actual_position is not None:
        position_text = f"{actual_position:.1%}（投资账本权益）"
    account_meta = {
        "status": (
            "confirmed"
            if account_snapshot is not None
            else "legacy_position_snapshot"
            if total_assets is not None
            else "unavailable"
        ),
        "source": (
            account_snapshot.get("source")
            if account_snapshot is not None
            else "legacy_position_snapshot"
            if total_assets is not None
            else "unavailable"
        ),
        "path": str(account_path),
        "last_sync": (
            account_snapshot.get("last_sync") if account_snapshot is not None else None
        ),
        "total_asset": total_assets,
        "error": account_error,
    }
    indices = index_rows(market)

    quality = chief.get("market_quality") or {}
    checks = {x.get("field"): x for x in quality.get("checks") or []}
    # 可审计块（原待办 #29，已实现）：8 个强制输入 + 持仓/台账 + 可选输入（缺失者留「缺失」标记）
    audit = report_audit.build(
        day,
        "close_review",
        [
            *paths.values(),
            positions_file(DATA / "trades"),
            DATA / "trades" / "trades_stock.json",
            mfe_path,
            ff_path,
            rss_path,
            rank_path,
            account_path,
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
        f"> 报告质量：**{'degraded' if trade_data_unknown or enrichment.get('unavailable') or news.get('status') != 'complete' else 'complete'}**",
        f"> 0AMV当日变动：**{float(value):+.2f}%**{_amv_source_label(amv)}；有效状态：**{regime}**",
        *([_amv_alert] if _amv_alert else []),
        f"> 今日实际交易：**{trade_status_text}**",
        f"> 持仓确认：**{freshness.get('status')}** — {freshness_reason}",
        "",
    ]
    # v0.613：删除计划/执行对账表，原纪律检查提升为「当日交易记录 review」。
    _prev = _prev_review(day)
    _prev2 = _prev_review(_prev[1]) if _prev[1] else (None, None)
    render_habit_check(
        lines,
        revalued,
        execution,
        plans=plan_positions,
        regime=regime,
        tmap=tmap,
        trade_data_unknown=trade_data_unknown,
        prev=_prev,
        prev2=_prev2,
    )
    render_news(lines, news, evidence=rss_evidence, day=day)
    render_us_market_news(lines, day, session="1700")
    # v0.676（TODO #139）：美股 AI 事件 × A 股异动窗口（写 append-only 台账；旁路隔离，只展示不影响交易权限）
    render_us_ai_event_window(lines, day)

    render_market(lines, checks, chief, indices, market=market)
    # v0.702：§3.3 市场阶段与仓位（只描述）——今日适用上限取前一交易日计划，明日上限取今日 chief。
    render_phase_position(lines, day, regime, chief, _prev, actual_position, execution)

    # §4 只保留板块榜；市场温度已并入 §3.2。
    rank, rank_source = _sector_rank(day)
    render_sector_board(lines, market, rank, rank_source)

    render_holdings(
        lines,
        enrichment,
        revalued,
        day,
        position_text=position_text,
        plans=plan_positions,
        total_assets=total_assets,
        industry_map=_holding_industry_map(),
    )

    # v0.701：预案摘要回到正文（§6），机器接口照旧写 JSON 供周报计划对照等链路使用。
    next_plan = enrichment.get("next_day_plan") or {}
    render_next_day_plan(lines, next_plan)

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
        account_equity=account_meta,
    )
    # .json 机器接口改道 data/review/（v0.179）；目录未必存在，写方负责建。
    json_out = REVIEW_JSON_DIR / f"{day}_final_review.json"
    json_out.parent.mkdir(parents=True, exist_ok=True)
    require("final_review", payload)
    write_json(json_out, payload)
    print(out)
    print(json_out)


if __name__ == "__main__":
    main()
