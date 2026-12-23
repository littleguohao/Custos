# -*- coding: utf-8 -*-
"""周 / 月报的逐日账户收益与阶段仓位（v0.709 投资账本日净值主源；v0.708 迟到成交逐日回放；v0.707 换手率外部快照补数；v0.705 重复段边界；v0.704 重复快照降级；v0.702 初版）：只描述，不进任何判定。

🔄 此前周 / 月报的区间收益 = 期末持仓市值 ÷ 期初持仓市值：买入被记成盈利、卖出被记成亏损，现金不计。现口径：

- 当日盈亏与日收益优先取 ``data/trades/account_pnl/<date>.json`` 的 ``dailyProfitLoss`` / ``dailyReturnRate``（v0.709）；
- 缺日净值文件时回退本地回放：当日盈亏 = 收盘持仓市值 − 前一份复盘的收盘持仓市值 − 期间买入成交额 + 期间卖出成交额 − 期间费用；当日收益 = 当日盈亏 ÷ 前一份复盘的账户权益（16:50 投资账本 ``total_asset``；缺则 持仓市值 ÷ 仓位 估）；
- 区间收益 = 逐日收益复利（时间加权，买卖与出入金不影响）；最大回撤取这条复利曲线；不含现金分红 / 利息。
- 两份复盘的权益都来自投资账本时，核对「权益变化 − 当日盈亏」，超过容差的差额列为疑似出入金 / 分红，只提示；v0.704：非空快照业务数据完全重复时判陈旧缓存，不记现金残差，改报出入金无法判读；v0.705：基准或当日快照与任一更早快照重复也算（重复段之后第一个新快照日）。
- 前一份复盘不是前一交易日（中间缺复盘）时，这一行跨多日，流水按 (前一份, 当日] 累计。

拆分（估，日度加总，上证作市场代理）：
- 仓位 × 上证 = Σ 前收仓位 × 上证区间涨跌；
- 其余（选股与持仓）= Σ 当日收益 − 仓位 × 上证；
- 上限差额 × 上证 = Σ (今日适用上限 − 前收仓位) × 上证区间涨跌：涨市为正 = 仓位低于上限少赚，跌市为负 = 少亏。

阶段列：0AMV 收盘状态与段内第几天（台账重放）、今日适用上限（前一份复盘的 next_day_plan）、全市场 J<13
（当日 18:00 初筛产物）、前一份复盘日 18:00 可买名单 vs 当日买入（``phase_position.day_facts``）。
"""

from __future__ import annotations

import statistics
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from custos.core.code_utils import bare_code as bare
from custos.core.code_utils import fnum as optional_finite
from custos.core.paths import (
    amv_ledger_file,
    data_dir,
    master_ledger_file,
    read_json_or,
)
from custos.pipeline.close_review import phase_position as pp
from custos.pipeline.market_timing.amv_context import ledger_confirmed, replay

BUY, SELL = "买入", "卖出"
RESIDUAL_MIN = 100.0  # 疑似出入金的绝对容差（元）
RESIDUAL_PCT = 0.002  # 相对容差（前一份权益的 0.2%）


@lru_cache(maxsize=128)
def replay_position_history(base: str | Path, day: str) -> list[dict] | None:
    """从最早可靠归档 + 全量台账逐日重放目标日持仓（v0.708，TODO #151）。

    迟到补录必须从**成交日**进入后续所有持仓，不能只修补录日。只读项目唯一持仓算法
    ``incremental_ledger.compute_positions``；台账 / 基线缺失或超卖时返回 None，由调用方
    退回精确日期归档。缓存键含项目根与目标日，同根重复周 / 月报不重复读盘。
    """
    root = Path(base)
    history_dir = data_dir(root) / "trades" / "positions_history"
    files = sorted(history_dir.glob("*.json")) if history_dir.is_dir() else []
    if not files or files[0].stem > day:
        return None
    baseline_day = files[0].stem
    baseline = read_json_or(files[0], None)
    if not isinstance(baseline, list):
        return None
    ledger = master_ledger_file(data_dir(root) / "trades")
    if not ledger.exists():
        return None
    import pandas as pd  # noqa: PLC0415
    from custos.core.trades.incremental_ledger import (  # noqa: PLC0415
        SHARE_CREDIT_CATEGORIES,
        TRADE_CATEGORIES,
        compute_positions,
        norm,
    )

    try:
        df = pd.read_csv(ledger, dtype={"代码": str})
        cats = TRADE_CATEGORIES | SHARE_CREDIT_CATEGORIES
        trades = df[
            df["交易类别"].isin(cats)
            & (df["成交日期"] > baseline_day)
            & (df["成交日期"] <= day)
        ].copy()
        return compute_positions(norm(trades), baseline)
    except ValueError as exc:
        print(f"[WARN] 持仓历史回放失败 {day}: {exc}", file=sys.stderr)
        return None


def align_position_history(review: dict, history: list[dict] | None) -> dict:
    """用同日持仓快照纠正迟到补录造成的数量与市值陈旧（v0.708，TODO #151）。

    只改同一标的的 ``quantity``、由既有收盘价重算的 ``market_value``，以及按数量比缩放的
    ``position_pct``；成本、行情和其他复盘字段不动。归档缺失、代码不匹配或数量不完整时
    保持原样。调用方只传**精确日期**的归档，禁止用较早快照覆盖当日新交易。
    """
    if not isinstance(review, dict) or not isinstance(history, list):
        return review
    historical = {
        bare(row.get("代码")): row for row in history if isinstance(row, dict)
    }
    rows, corrected = [], []
    for row in review.get("revalued_positions") or []:
        code = bare(row.get("code"))
        old_qty = optional_finite(row.get("quantity"))
        new_qty = (
            optional_finite((historical.get(code) or {}).get("持有数量"))
            if code in historical
            else None
        )
        if old_qty is None or new_qty is None or old_qty == new_qty:
            rows.append(row)
            continue
        updated = dict(row)
        updated["quantity"] = new_qty
        close = optional_finite(row.get("close"))
        if close is not None:
            updated["market_value"] = round(close * new_qty, 2)
        weight = optional_finite(row.get("position_pct"))
        if weight is not None and old_qty > 0:
            updated["position_pct"] = weight * new_qty / old_qty
        rows.append(updated)
        corrected.append(code)
    if not corrected:
        return review
    out = dict(review)
    out["revalued_positions"] = rows
    out["position_history_corrections"] = sorted(corrected)
    return out


def review_mv(review: dict | None) -> float | None:
    """复盘收盘持仓市值；任何一行缺市值 ⇒ None。空持仓只有在仓位明确为 0 时才算 0。"""
    if not isinstance(review, dict):
        return None
    rows = review.get("revalued_positions")
    if not isinstance(rows, list):
        return None
    if not rows:
        return (
            0.0
            if optional_finite(review.get("reference_position_pct")) == 0.0
            else None
        )
    vals = [optional_finite(r.get("market_value")) for r in rows]
    return (
        None if any(v is None for v in vals) else sum(v for v in vals if v is not None)
    )


def review_position(review: dict | None) -> float | None:
    """收盘仓位（0~1）：复盘的 reference_position_pct 优先，缺则逐行 position_pct 合计（任一缺 ⇒ None）。"""
    if not isinstance(review, dict):
        return None
    ref = optional_finite(review.get("reference_position_pct"))
    if ref is not None:
        return ref
    rows = review.get("revalued_positions") or []
    w = [optional_finite(r.get("position_pct")) for r in rows]
    if not rows or any(x is None for x in w):
        return None
    return sum(x for x in w if x is not None)


def review_equity(review: dict | None) -> float | None:
    """账户权益：投资账本 total_asset 优先；缺则 持仓市值 ÷ 仓位 估；都没有 ⇒ None。"""
    if not isinstance(review, dict):
        return None
    eq = optional_finite((review.get("account_equity") or {}).get("total_asset"))
    if eq is not None and eq > 0:
        return eq
    mv, pos = review_mv(review), review_position(review)
    if mv is not None and pos is not None and mv > 0 and pos > 0:
        return mv / pos
    return None


def _confirmed(review: dict | None) -> bool:
    return ((review or {}).get("account_equity") or {}).get("status") == "confirmed"


def _snapshot_state(review: dict | None) -> tuple[str | None, bool]:
    """复盘引用的账户快照 → (业务指纹, 是否与同目录更早快照完全重复)。

    路径缺失 / 文件不在 / 空持仓 ⇒ (None, False)：不用缺文件制造新的降级。"""
    from custos.datasource.tzzb_account import (  # noqa: PLC0415
        earlier_duplicate_snapshot,
        snapshot_business_key,
    )

    raw = ((review or {}).get("account_equity") or {}).get("path")
    path = Path(str(raw)) if raw else None
    snapshot = read_json_or(path, None) if path is not None else None
    key = snapshot_business_key(snapshot) if isinstance(snapshot, dict) else None
    if key is None or path is None or not isinstance(snapshot, dict):
        return key, False
    try:
        return key, earlier_duplicate_snapshot(
            path.stem, snapshot, path.parent.parent
        ) is not None
    except ValueError:
        return key, False  # 文件名不是日期：无法按日期找更早快照，只做两两比较


def _duplicate_equity_snapshot(base: dict | None, current: dict | None) -> bool:
    """两份 confirmed 复盘引用的快照里有陈旧缓存 ⇒ 不判出入金（v0.704 初版，v0.705 补边界）。

    陈旧 = 非空快照业务数据与对方完全相同（v0.704），或与同目录任一更早快照完全相同（v0.705）。
    🔄 v0.704 只比相邻两份：一段重复快照之后的第一个新快照日，基准是旧快照、当日是新快照，
    两者不同，现金差额会把重复那几天的盈亏全算进去，报出一笔假的疑似出入金。
    历史日报不会因代码升级自动重跑，所以这里直接读复盘记录的快照路径；文件不存在时
    保持原口径，不用缺文件制造新的降级。收益仍按持仓市值与流水计算，只有现金残差判读停用。
    """
    (k1, stale1), (k2, stale2) = _snapshot_state(base), _snapshot_state(current)
    return stale1 or stale2 or (k1 is not None and k1 == k2)


def _external_snapshot_review(day: str, trades_dir: Path | None) -> dict | None:
    """标准路径里的有效账户快照 → 只含 confirmed 权益的复盘形状（v0.707）。

    月报复跑可直接消费后来补齐的历史快照，不改写旧日报。文件缺失 / 日期不符 /
    schema 或权益无效 ⇒ None，继续走原复盘口径；重复快照仍由 ``_snapshot_state`` 剔除。"""
    if trades_dir is None:
        return None
    path = Path(trades_dir) / "account_snapshots" / f"{day}.json"
    if not path.exists():
        return None
    snapshot = read_json_or(path, None)
    if not isinstance(snapshot, dict) or snapshot.get("date") != day:
        return None
    from custos.core.contracts import check  # noqa: PLC0415

    if not check("account_equity_snapshot", snapshot)["valid"]:
        return None
    equity = optional_finite(snapshot.get("total_asset"))
    if equity is None or equity <= 0:
        return None
    return {
        "account_equity": {
            "status": "confirmed",
            "total_asset": equity,
            "path": str(path),
        }
    }


def average_equity(
    trading_days: list[str],
    daily_reviews: dict[str, dict],
    trades_dir: Path | None = None,
) -> dict:
    """月报换手率分母（v0.707 外部快照补数；v0.706 初版）：有效每日收盘权益均值与覆盖。

    - confirmed：标准账户快照或复盘 ``account_equity.status == confirmed``、``total_asset > 0``，
      且引用的快照不与更早快照重复；标准快照是复跑时最新补数，优先于旧复盘内嵌值；
    - 重复快照日**剔除**，不退估算：v0.704 之前这些日子的仓位就是用重复快照的总资产算的，
      「市值 ÷ 仓位」算回来还是旧值，不是独立估算；
    - estimated：非 confirmed 且没有可用外部快照的复盘，用 ``review_equity`` 估算；
    - 都没有 ⇒ 缺失。"""
    vals: list[float] = []
    confirmed: list[str] = []
    estimated: list[str] = []
    duplicate: list[str] = []
    missing: list[str] = []
    for d in trading_days:
        rev = daily_reviews.get(d)
        external = _external_snapshot_review(d, trades_dir)
        if rev is None and external is None:
            missing.append(d)
            continue
        source = external or rev
        acct = (source or {}).get("account_equity") or {}
        if acct.get("status") == "confirmed":
            if _snapshot_state(source)[1]:
                duplicate.append(d)
                continue
            eq = optional_finite(acct.get("total_asset"))
            if eq is not None and eq > 0:
                confirmed.append(d)
                vals.append(eq)
            else:
                missing.append(d)
            continue
        eq = review_equity(rev)
        if eq is not None:
            estimated.append(d)
            vals.append(eq)
        else:
            missing.append(d)
    return {
        "average_equity": round(sum(vals) / len(vals), 2) if vals else None,
        "valid_days": len(vals),
        "trading_days": len(trading_days),
        "confirmed_days": len(confirmed),
        "estimated_days": len(estimated),
        "estimated_dates": estimated,
        "duplicate_dates": duplicate,
        "missing_dates": missing,
    }


def turnover(amount_total: float | None, equity: dict) -> dict:
    """双边换手率（owner 2026-12-22 选 A）：(买入成交额 + 卖出成交额) ÷ 平均权益 × 100%，未年化。

    成交额缺（台账缺失）或平均权益无效 ⇒ None；台账在、当月无成交 ⇒ 0。"""
    avg = equity.get("average_equity")
    amount = optional_finite(amount_total)
    rate = (
        round(amount / avg * 100, 2)
        if amount is not None and avg is not None and avg > 0
        else None
    )
    return {
        "turnover_rate_pct": rate,
        "turnover_detail": {
            "basis": "double_sided",
            "numerator_amount": amount,
            **equity,
            "annualized": False,
        },
    }


def turnover_text(rate: float | None, detail: dict) -> str:
    """月报一行：比率 + 平均权益 + 覆盖，缺数据如实写原因。"""
    if detail.get("numerator_amount") is None:
        return "换手率 unavailable（成交台账缺失）"
    if rate is None:
        return "换手率 unavailable（无有效平均权益）"
    parts = [
        "双边",
        f"平均权益 {detail['average_equity']:,.2f} 元",
        f"权益覆盖 {detail['valid_days']}/{detail['trading_days']}，"
        f"confirmed {detail['confirmed_days']} / estimated {detail['estimated_days']}",
    ]
    if detail["duplicate_dates"]:
        parts.append(f"重复快照剔除 {', '.join(detail['duplicate_dates'])}")
    if detail["missing_dates"]:
        parts.append(f"缺 {', '.join(detail['missing_dates'])}")
    parts.append("未年化，只描述")
    return f"换手率 **{rate:.2f}%**（{'；'.join(parts)}）"


def prior_review(
    start: str,
    load: Callable[[str], dict | None],
    lookback_days: int,
) -> tuple[str | None, dict | None]:
    """区间首日之前最近一份复盘（向前最多 ``lookback_days`` 个自然日）。"""
    from datetime import date, timedelta  # noqa: PLC0415

    cursor = date.fromisoformat(start) - timedelta(days=1)
    for _ in range(lookback_days):
        review = load(cursor.isoformat())
        if isinstance(review, dict):
            return cursor.isoformat(), review
        cursor -= timedelta(days=1)
    return None, None


def _flows(
    trades: list[dict], after: str, upto: str
) -> tuple[float, float, float, set]:
    buy = sell = fee = 0.0
    bought: set[str] = set()
    for t in trades:
        if not (after < str(t.get("date") or "") <= upto):
            continue
        amount = optional_finite(t.get("amount")) or 0.0
        if t.get("side") == BUY:
            buy += amount
            bought.add(bare(t.get("code")))
        elif t.get("side") == SELL:
            sell += amount
        fee += optional_finite(t.get("fee")) or 0.0
    return buy, sell, fee, bought


def _span_index(span: list[str], bench: dict[str, Any]) -> float | None:
    acc = 1.0
    for d in span:
        c = optional_finite(bench.get(d))
        if c is None:
            return None
        acc *= 1 + c / 100
    return (acc - 1) * 100


def trusted_daily_pnl(base: str | Path | None, day: str) -> dict | None:
    """读取投资账本日净值（v0.709）：文件与契约有效才允许成为收益主源。"""
    if base is None:
        return None
    path = data_dir(Path(base)) / "trades" / "account_pnl" / f"{day}.json"
    record = read_json_or(path, None)
    if not isinstance(record, dict) or record.get("date") != day:
        return None
    from custos.core.contracts import check  # noqa: PLC0415

    return record if check("account_daily_pnl", record)["valid"] else None


def equity_rows(
    trading_days: list[str],
    daily_reviews: dict[str, dict],
    prior: tuple[str | None, dict | None],
    trades: list[dict],
    bench: dict[str, Any],
    base: str | Path | None = None,
) -> list[dict]:
    """逐交易日一行：投资账本日净值优先（v0.709），缺文件走本地回放。

    ``trusted_daily_pnl`` 存在时，pnl / return_pct 直接取接口日盈亏与日收益率，span 只含当天；
    复盘只提供阶段、仓位与本地交叉校验。没有日净值的日期保持 v0.708 的逐日回放口径。
    现金残差也优先由相邻两份可信净值直接核对，避免陈旧快照造成假出入金。
    """
    rows = []
    prev_day, prev_rev = prior
    base_day, base_rev = prior if review_mv(prior[1]) is not None else (None, None)
    span: list[str] = []
    trusted_prev: dict | None = None
    for t in trading_days:
        span.append(t)
        rev = daily_reviews.get(t)
        trusted = trusted_daily_pnl(base, t)
        if rev is None and trusted is None:
            continue
        mv = review_mv(rev)
        row: dict[str, Any] = {
            "date": t,
            "prev_date": prev_day,
            "base_date": base_day,
            "span_days": list(span),
            "position": review_position(rev),
            "position_prev": review_position(base_rev),
            "cap_today": pp.cap_from_range(
                ((prev_rev or {}).get("next_day_plan") or {}).get(
                    "total_position_range"
                )
            ),
            "cap_next": pp.cap_from_range(
                ((rev or {}).get("next_day_plan") or {}).get("total_position_range")
            ),
            "index_pct": _span_index(span, bench) if base_day else None,
            "bought": sorted(_flows(trades, prev_day, t)[3]) if prev_day else [],
            "pnl": None,
            "return_pct": None,
            "cash_residual": None,
            "duplicate_equity_snapshot": False,
            "pnl_source": "local_replay",
        }
        if trusted is not None:
            pnl = optional_finite(trusted.get("daily_profit_loss"))
            rate = optional_finite(trusted.get("daily_return_rate"))
            if pnl is not None and rate is not None:
                row["pnl"] = round(pnl, 2)
                row["return_pct"] = round(rate * 100, 4)
                row["pnl_source"] = "tzzb_queryPnlSummary"
                row["span_days"] = [t]
                row["index_pct"] = optional_finite(bench.get(t))
            if trusted_prev is not None and pnl is not None:
                prev_asset = optional_finite(trusted_prev.get("total_asset"))
                asset = optional_finite(trusted.get("total_asset"))
                if prev_asset and asset is not None:
                    resid = (asset - prev_asset) - pnl
                    if abs(resid) > max(RESIDUAL_MIN, prev_asset * RESIDUAL_PCT):
                        row["cash_residual"] = round(resid, 2)
            trusted_prev = trusted
            span = []
        else:
            trusted_prev = None
            mv_base, eq_base = review_mv(base_rev), review_equity(base_rev)
            if base_day and mv is not None and mv_base is not None:
                buy, sell, fee, _bought = _flows(trades, base_day, t)
                pnl = mv - mv_base - buy + sell - fee
                row["pnl"] = round(pnl, 2)
                if eq_base:
                    row["return_pct"] = round(pnl / eq_base * 100, 4)
                if _confirmed(base_rev) and _confirmed(rev) and eq_base:
                    if _duplicate_equity_snapshot(base_rev, rev):
                        row["duplicate_equity_snapshot"] = True
                    else:
                        eq = review_equity(rev)
                        if eq is not None:
                            resid = (eq - eq_base) - pnl
                            if abs(resid) > max(RESIDUAL_MIN, eq_base * RESIDUAL_PCT):
                                row["cash_residual"] = round(resid, 2)
        rows.append(row)
        if rev is not None:
            prev_day, prev_rev = t, rev
        if mv is not None:
            base_day, base_rev, span = t, rev, []
    return rows


def summarize(rows: list[dict], trading_days: list[str]) -> dict:
    """区间收益 / 回撤 / 波动 / 拆分 / 阶段仓位小结。"""
    rets = [r["return_pct"] for r in rows if r["return_pct"] is not None]
    covered = {d for r in rows if r["return_pct"] is not None for d in r["span_days"]}
    missing = [d for d in trading_days if d not in covered]
    period = dd = vol = None
    if rets:
        acc, peak, worst = 1.0, 1.0, 0.0
        for x in rets:
            acc *= 1 + x / 100
            peak = max(peak, acc)
            worst = min(worst, acc / peak - 1)
        period, dd = round((acc - 1) * 100, 2), round(worst * 100, 2)
        if len(rets) >= 2:
            vol = round(statistics.pstdev(rets), 2)
    split = None
    usable = [
        r
        for r in rows
        if r["return_pct"] is not None
        and r["index_pct"] is not None
        and r["position_prev"] is not None
    ]
    if usable and len(usable) == len(rets):
        market = sum(r["position_prev"] * r["index_pct"] for r in usable)
        gap_rows = [r for r in usable if r["cap_today"] is not None]
        split = {
            "market_pp": round(market, 2),
            "other_pp": round(sum(r["return_pct"] for r in usable) - market, 2),
            "cap_gap_pp": (
                round(
                    sum(
                        (r["cap_today"] - r["position_prev"]) * r["index_pct"]
                        for r in gap_rows
                    ),
                    2,
                )
                if len(gap_rows) == len(usable)
                else None
            ),
        }
    return {
        "return_pct": period,
        "max_drawdown_pct": dd,
        "volatility_daily_pct": vol,
        "n_return_days": len(rets),
        "missing_days": missing,
        "split": split,
        "cash_residuals": [
            {"date": r["date"], "amount": r["cash_residual"]}
            for r in rows
            if r["cash_residual"] is not None
        ],
        "duplicate_equity_snapshots": [
            {"date": r["date"], "base_date": r["base_date"]}
            for r in rows
            if r.get("duplicate_equity_snapshot")
        ],
        "pnl_sources": {
            source: sum(
                1
                for r in rows
                if r.get("pnl_source") == source and r["return_pct"] is not None
            )
            for source in ("tzzb_queryPnlSummary", "local_replay")
        },
    }


def add_phase(base: Path, rows: list[dict], daily_reviews: dict, prior: tuple) -> None:
    """给每行补阶段列（就地）。台账 / 初筛 / 候选产物缺失只让对应列为 None。"""
    from custos.pipeline.screening.formula_screen import j_low_breadth  # noqa: PLC0415

    ledger = amv_ledger_file(data_dir(base) / "market")
    try:
        lines = (
            ledger.read_text(encoding="utf-8").splitlines() if ledger.exists() else []
        )
    except OSError:
        lines = []
    replayed = replay(ledger_confirmed(lines))
    reviews = {**({prior[0]: prior[1]} if prior[0] else {}), **daily_reviews}
    for row in rows:
        t, prev_day = row["date"], row["prev_date"]
        prev_rev = reviews.get(prev_day) if prev_day else None
        streak = pp.streak_of(replayed, t)
        prev_streak = pp.streak_of(replayed, prev_day) if prev_day else None
        regime_prev = pp.prev_regime(prev_rev) or (prev_streak or {}).get("state")
        pool = (
            read_json_or(
                data_dir(base) / "stock_pool" / f"{prev_day}_stock_pool.json", None
            )
            if prev_day
            else None
        )
        buy = pp.buyable(pool)
        row["amv_state"] = (streak or {}).get("state")
        row["amv_day_k"] = (streak or {}).get("day_k")
        row["j_low"] = j_low_breadth(
            read_json_or(data_dir(base) / "screening" / f"{t}_formula_hits.json", None)
        )
        row["phase"] = pp.day_facts(
            regime_prev=regime_prev,
            cap_today=row["cap_today"],
            cap_next=row["cap_next"],
            position=row["position"],
            buyable_prev=buy,
            bought=set(row["bought"]) if prev_day else None,
        )


def phase_summary(rows: list[dict]) -> dict:
    """按前收 0AMV 状态分组的平均收盘仓位、超上限天数、有可买未买天数。"""
    by: dict[str, list[float]] = {}
    over = unbought = 0
    for r in rows:
        ph = r.get("phase") or {}
        if ph.get("over_cap_today"):
            over += 1
        if ph.get("unbought"):
            unbought += 1
        if ph.get("regime_prev") and r["position"] is not None:
            by.setdefault(ph["regime_prev"], []).append(r["position"])
    return {
        "avg_position_by_regime": {
            k: round(sum(v) / len(v) * 100, 1) for k, v in sorted(by.items())
        },
        "over_cap_days": over,
        "unbought_days": unbought,
    }


def _pp(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f} pp"


def summary_lines(summary: dict, phase: dict, label: str) -> list[str]:
    """周 / 月报共用的小结行。"""
    miss = summary["missing_days"]
    ret, dd = summary["return_pct"], summary["max_drawdown_pct"]
    ret_text = "unavailable" if ret is None else f"{ret:+.2f}%"
    dd_text = "n/a" if dd is None else f"{dd:.2f}%"
    out = [
        f"- {label}账户收益（逐日盈亏复利，含现金，剔除买卖与出入金）：**{ret_text}**"
        f"（{summary['n_return_days']} 段"
        + (f"；缺 {', '.join(miss)}，未计" if miss else "")
        + "）；不含现金分红 / 利息。",
        f"- 最大回撤（复利曲线）：{dd_text}",
    ]
    sources = summary.get("pnl_sources") or {}
    if sources:
        out.append(
            f"- 收益主源：投资账本日净值 {sources.get('tzzb_queryPnlSummary', 0)} 天；"
            f"本地回放 {sources.get('local_replay', 0)} 天。"
        )
    split = summary.get("split")
    if split:
        out.append(
            f"- 拆分（估，日度加总，上证作市场代理）：仓位 × 上证 {_pp(split['market_pp'])}；"
            f"其余（选股与持仓）{_pp(split['other_pp'])}；上限差额 × 上证 {_pp(split['cap_gap_pp'])}"
            "（涨市为正 = 仓位低于上限少赚，跌市为负 = 少亏）。"
        )
    else:
        out.append("- 拆分：`unavailable`（有收益的日子缺上证涨跌或前收仓位）。")
    avg = phase["avg_position_by_regime"]
    avg_text = "；".join(f"{k}期 {v:.1f}%" for k, v in avg.items()) or "无数据"
    out.append(
        f"- 平均收盘仓位（按前收 0AMV 状态）：{avg_text}；超今日上限 {phase['over_cap_days']} 天；"
        f"有可买未买 {phase['unbought_days']} 天（只提示，不算违规）。"
    )
    for item in summary["cash_residuals"]:
        out.append(
            f"- 数据注意：{item['date']} 投资账本权益变化与当日盈亏差 {item['amount']:+,.2f} 元，"
            "疑似出入金 / 分红（收益已按盈亏计，不受影响）。"
        )
    for item in summary.get("duplicate_equity_snapshots") or []:
        out.append(
            f"- 数据注意：{item['date']}（盈亏基准 {item['base_date']}）引用的账户快照与更早快照完全重复，"
            "疑似陈旧缓存；出入金 / 分红无法判读（收益仍按持仓盈亏计）。"
        )
    return out
