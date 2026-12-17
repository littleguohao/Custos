# -*- coding: utf-8 -*-
"""R55 B1 右侧入场（60 分钟 BBI 站稳）+ 底仓 / 加仓两段出场（v0.693，预注册见
``governance/research/R55_right_side_60m_split_exit.md``，规则以该文档「规则定义」节为准）。

同一批 B1 信号（日 J<13 ∧ 0AMV 做多，j_low gate 同口径 collect_all，与 R52 同）：

- **B0**：信号日收盘全仓买，出场 ``plan_rules_replay.LIVE_PARAMS``（日线引擎）。
- **M 主臂**：信号日后逐根看 60 分钟线，上穿 BBI 且下一根收盘不跌破 ⇒ 该根收盘买底仓 1/2；
  受压 2 次 / 收盘跌破信号日以来最低价 / 40 根未进 ⇒ 放弃。全仓止损：亏 7% 或盈转亏（有浮盈后收盘回到成本下）；
  底仓：日线收盘跌破最近已完成的 MACD 平台底（N 型前低）离场；另 1/2：60 分钟 J<13 且拐头加，
  加后 J 曾 >80 再连续 2 根收盘低于 BBI 卖。T+1。成本 = 底仓买入价（加仓不改，v0.682 同口径）。
- 敏感臂（只描述）：S1 亏损线 10%；S2 底仓浮盈才加；S3 浮盈 ≥3% 才启动盈转亏。
- 拆解臂（只描述）：D1 右侧确认日收盘全仓进 + 现行出场；D2 信号日收盘进底仓 + 两段出场。

主量 = 每个信号的资金收益率（%，1 份资金，放弃记 0，成本每半份往返 12.5bp），臂 − B0 逐信号配对、
簇 bootstrap（``criteria_kit.paired_mean_bounds``）。判据只判 M（写死）：C1 两窗参与簇 ≥30；
C2 两窗 Δ 95% 下界 >0；C3 挖掘 B 逐年稳定；C4 随机臂 = 整簇按 M 的「等待根数 / 放弃」分布抽签、
随机延后进底仓 + M 的出场，200 臂，判定线 ``batch_threshold(pool, m=1)``。只读挖掘 A / B。

数据：日线同 R52（``_load_one_bars`` warmup 300）；60 分钟线读 ``minute60_cache``（未复权），
按同日日线因子（收盘 / 未复权收盘）换算到日线同一前复权基准，BBI / KDJ 在整段 60 分钟序列上算。
挖掘 B 段末取缓存 manifest（拼接比对不过 ⇒ 2024-12-31）。只收沪深个股。
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
import pandas as pd

from custos.core.paths import LOGS, RESEARCH_DIR
from custos.research import criteria_kit as kit
from custos.research import load_window as lw

CRITERIA_VERSION = "v0.693"
COST_BPS = 25.0
N_RANDOM = 200
C4_MIN_POOL = 50
N_BOOT = 400
#: 进场观察根数（10 个交易日 × 4）
N_WAIT = 40
#: 60 分钟预热：信号日收盘前至少这么多根（BBI 要 24 根，KDJ 递推收敛）
WARM_60 = 80
PRESS_GATE = 0.99
PRESS_MAX = 2
J_LOW, J_HIGH = 13.0, 80.0
BELOW_N = 2
#: 臂 → 出场配置（亏损线, 底仓浮盈才加, 盈转亏启动浮盈）
CFG: dict[str, tuple[float, bool, float]] = {
    "M": (0.07, False, 0.0),
    "S1": (0.10, False, 0.0),
    "S2": (0.07, True, 0.0),
    "S3": (0.07, False, 0.03),
    "D2": (0.07, False, 0.0),
}
ARMS = ("M", "S1", "S2", "S3", "D1", "D2")
CANDIDATES = ("M",)
#: 回归哨兵开关：True = 随机臂逐信号独立抽签（错误构造，测试用）
DRAW_PER_SIGNAL = False

_DEF_SEGS = {"mining_a": lw.SEG_MINING_A, "mining_b": lw.SEG_MINING_B}


class _Gap(Exception):
    """60 分钟路径上缺日或缺时段。"""


class _Edge(Exception):
    """路径走到数据末端仍未平仓。"""


# ---------------------------------------------------------------------------
# 60 分钟序列准备
# ---------------------------------------------------------------------------


def prepare(df: pd.DataFrame, m60: dict[str, np.ndarray]) -> Optional[dict[str, Any]]:
    """日线（前复权，已截到段末）+ 缓存 60 分钟根（未复权）→ 同一基准的 60 分钟数组与映射。

    60 分钟价 × 同日日线因子（收盘 / 未复权收盘）；日线里没有的日期的 60 分钟根丢弃。
    ``ok[m]`` = 该根所在交易日恰好 4 根、且与上一根之间没有缺交易日。"""
    from custos.core.factors.b1_structure import macd_platform_segments  # noqa: PLC0415
    from custos.core.indicators import bbi_series, kdj_series  # noqa: PLC0415

    ds = (
        df["date"]
        .astype(str)
        .str[:10]
        .str.replace("-", "", regex=False)
        .astype(np.int64)
        .to_numpy()
    )
    md = np.asarray(m60["date"], dtype=np.int64)
    pos = np.searchsorted(ds, md)
    pos_c = np.minimum(pos, len(ds) - 1)
    found = (pos < len(ds)) & (ds[pos_c] == md)
    if not found.any():
        return None
    dayi = pos_c[found]
    close_d = df["close"].astype(float).to_numpy()
    raw_d = (
        df["raw_close"].astype(float).to_numpy()
        if "raw_close" in df.columns
        else close_d
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        fac = np.where(raw_d > 0, close_d / raw_d, np.nan)
    f = fac[dayi]
    o, h, lo, c = (
        np.asarray(m60[k], float)[found] * f for k in ("open", "high", "low", "close")
    )
    bbi = bbi_series(pd.Series(c)).to_numpy()
    _k, _d, j = kdj_series(pd.DataFrame({"high": h, "low": lo, "close": c}))
    count = np.bincount(dayi, minlength=len(ds))
    first = np.full(len(ds), -1, dtype=np.int64)
    uniq, idx = np.unique(dayi, return_index=True)
    first[uniq] = idx
    ok = (count[dayi] == 4) & np.r_[True, np.diff(dayi) <= 1] & np.isfinite(c)
    plats = [p for p in macd_platform_segments(df) if p["kind"] == "L"]
    return {
        "o": o,
        "h": h,
        "l": lo,
        "c": c,
        "b": bbi,
        "j": j.to_numpy(),
        "dayi": dayi,
        "sess": np.asarray(m60["session"])[found],
        "n5": np.asarray(m60["n5"])[found],
        "ok": ok,
        "first": first,
        "count": count,
        "dclose": close_d,
        "dlow": df["low"].astype(float).to_numpy(),
        "plat_end": np.asarray([p["end_i"] for p in plats], dtype=np.int64),
        "plat_px": np.asarray([p["price"] for p in plats], dtype=float),
    }


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------


def scan_entry(
    a: dict[str, Any], t0: int, low0: float
) -> tuple[str, Optional[int], int]:
    """右侧进场扫描 → (结局, 进场根, 受压次数)。结局：entry / pressure / new_low / timeout。

    逐根收盘依次判：① 收盘 < 信号日以来最低价 ⇒ new_low；② 上一根是上穿：本根收盘 ≥ BBI ⇒ 进场，
    否则受压 +1；③ 否则上一根是受压候选（最高 ≥ BBI×0.99、收盘 < BBI）且本根收盘更低 ⇒ 受压 +1；
    ④ 受压 ≥2 ⇒ pressure。每根最多记一次受压。上穿 = 上一根收盘 ≤ BBI、本根收盘 > BBI。
    缺日 / 缺时段 ⇒ ``_Gap``；数据先于结局用完 ⇒ ``_Edge``。"""
    c, h, lo, b, ok = a["c"], a["h"], a["l"], a["b"], a["ok"]
    run_low = low0
    pressure = 0
    pending = cand = False
    for m in range(t0, t0 + N_WAIT):
        if m >= len(c):
            raise _Edge
        if not ok[m]:
            raise _Gap
        counted = False
        if c[m] < run_low:
            return "new_low", None, pressure
        if pending:
            pending = False
            if c[m] >= b[m]:
                return "entry", m, pressure
            pressure += 1
            counted = True
        elif cand and c[m] < c[m - 1]:
            pressure += 1
        if pressure >= PRESS_MAX:
            return "pressure", None, pressure
        pending = bool(c[m - 1] <= b[m - 1] and c[m] > b[m])
        cand = bool(not counted and h[m] >= PRESS_GATE * b[m] and c[m] < b[m])
        run_low = min(run_low, lo[m])
    return "timeout", None, pressure


def _stop_at(a: dict[str, Any], day: int) -> int:
    """day 收盘判定时已知的最近一个已完成平台底序号（平台段末根 ≤ day−2：次根变号、前一日收盘已知）；无 ⇒ −1。"""
    return int(np.searchsorted(a["plat_end"], day - 2, side="right")) - 1


def hold(
    a: dict[str, Any],
    e: int,
    low_entry: float,
    cfg: tuple[float, bool, float],
    *,
    fill: str = "close",
    max_days: int = 0,
    keep_open: bool = False,
) -> dict[str, Any]:
    """底仓在 e 根触发买入后的两段持有 → {gross, n_half, reason, adds, hold_bars, mfe, mae}。

    gross = 100 ×（0.5×底仓收益 + Σ 0.5×各次加仓收益），n_half = 半份往返次数。``fill="next_open"``
    ⇒ 每次触发都按下一根开盘成交（副读数）。缺日 ⇒ ``_Gap``；走到末端未平 ⇒ ``_Edge``。

    段末剔除偏差审计（v0.696，只作描述）：``max_days`` > 0 ⇒ 进场后第 N 个交易日第 4 根收盘全部离场（time）；
    ``keep_open`` ⇒ 走到末端未平按最后一根收盘标记（open_end），不抛 ``_Edge``。"""
    loss, add_needs_profit, profit_start = cfg
    o, c, b, j, dayi, sess, ok = (
        a["o"],
        a["c"],
        a["b"],
        a["j"],
        a["dayi"],
        a["sess"],
        a["ok"],
    )
    n = len(c)
    if e >= n:
        raise _Edge
    if not ok[e]:
        raise _Gap

    def px(m: int) -> tuple[float, int]:
        if fill == "close":
            return float(c[m]), int(dayi[m])
        if m + 1 >= n:
            if keep_open:
                return float(c[m]), int(dayi[m])
            raise _Edge
        return float(o[m + 1]), int(dayi[m + 1])

    price, d_in = px(e)
    plat = _stop_at(a, d_in)
    if plat < 0 or a["plat_px"][plat] >= price:
        mode, stop = "low", low_entry
    else:
        mode, stop = "plat", float(a["plat_px"][plat])
    gross = 0.0
    n_half = 1
    adds = 0
    add_px = None
    d_add = -1
    j80 = False
    below = 0
    sold_at = -1
    went = False
    mfe = mae = 0.0
    base_ret = 0.0
    m = e + 1
    while True:
        last = False
        if m >= n:
            if not keep_open:
                raise _Edge
            m, last = n - 1, True
        elif not ok[m]:
            raise _Gap
        dm = int(dayi[m])
        cm = float(c[m])
        r = cm / price - 1
        mfe, mae = max(mfe, r), min(mae, r)
        reason = None
        if last:
            reason = "open_end"
        elif max_days and dm - d_in >= max_days and sess[m] == 4:
            reason = "time"
        elif dm > d_in:
            if cm <= price * (1 - loss):
                reason = "loss"
            elif went and cm < price:
                reason = "profit_to_loss"
            elif sess[m] == 4:
                k = _stop_at(a, dm)
                if k >= 0 and (mode == "plat" or a["plat_px"][k] < price):
                    mode, stop = "plat", float(a["plat_px"][k])
                if a["dclose"][dm] < stop:
                    reason = "n_low"
        if reason is not None:
            out_px, _ = px(m)
            base_ret = out_px / price - 1
            gross += 50.0 * base_ret
            if add_px is not None:
                mm = m
                # T+1：加仓当日买的半份顺延到下一交易日（段末标记时按同一根收盘）
                while reason != "open_end" and int(dayi[mm]) <= d_add:
                    mm += 1
                    if mm >= n:
                        if not keep_open:
                            raise _Edge
                        mm = n - 1
                        break
                    if not ok[mm]:
                        raise _Gap
                sell, _ = px(mm)
                gross += 50.0 * (sell / add_px - 1)
                n_half += 1
            return {
                "gross": gross,
                "n_half": n_half,
                "reason": reason,
                "adds": adds,
                "hold_bars": m - e,
                "base_ret": base_ret,
                "mfe": mfe,
                "mae": mae,
            }
        if add_px is not None:
            if j[m] > J_HIGH:
                j80, below = True, 0
            elif j80:
                below = below + 1 if cm < b[m] else 0
            if j80 and below >= BELOW_N and dm > d_add:
                sell, _ = px(m)
                gross += 50.0 * (sell / add_px - 1)
                n_half += 1
                add_px, sold_at = None, m
        if (
            add_px is None
            and m != sold_at
            and j[m] < J_LOW
            and j[m] > j[m - 1]
            and (not add_needs_profit or cm > price)
        ):
            add_px, d_add = px(m)
            adds += 1
            j80, below = False, 0
        if cm > price * (1 + profit_start):
            went = True
        m += 1


# ---------------------------------------------------------------------------
# 逐票记录
# ---------------------------------------------------------------------------


def _net(gross: float, n_half: int, bps: float = COST_BPS) -> float:
    return gross - n_half * 0.5 * bps / 100


def code_records(
    code: str,
    df: pd.DataFrame,
    m60: Optional[dict[str, np.ndarray]],
    regime: dict[str, str],
    seg: str,
    seg_range: tuple[str, str],
    *,
    max_hold: int = 0,
    keep_open: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """单票单段 → (信号记录, 剔除计数)。剔除：no_minute / no_warm / gap / edge / b0_unfilled。

    ``max_hold`` / ``keep_open``：段末剔除偏差审计（v0.696，只作描述），所有臂（含 B0、D1、随机臂）同用。"""
    from custos.core.indicators import bbi_series  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import plan_rules_replay as prr  # noqa: PLC0415

    drops = {"no_minute": 0, "no_warm": 0, "gap": 0, "edge": 0, "b0_unfilled": 0}
    hk: dict[str, Any] = {"max_days": max_hold, "keep_open": keep_open}
    s, e = seg_range
    ds = df["date"].astype(str).str[:10].tolist()
    inseg = [k for k, d in enumerate(ds) if d <= e]
    if not inseg:
        return [], drops
    d = df.iloc[: inseg[-1] + 1].reset_index(drop=True)
    deadline = lw.entry_deadline(e)
    sigs: list[dict[str, Any]] = []
    bt.evaluate_trades(
        {code: d},
        scorer=bt.SCORERS["baseline"],
        entry_gate=bt.j_low_gate,
        amv_regime=regime,
        cost_bps=COST_BPS,
        collect_all=True,
        signals_out=sigs,
    )
    idxs = sorted(
        {int(x["i"]) for x in sigs if s <= str(x.get("date"))[:10] <= deadline}
    )
    if not idxs:
        return [], drops
    a = prepare(d, m60) if m60 is not None and len(m60.get("date", ())) else None
    bbi_d = bbi_series(d["close"])
    out: list[dict[str, Any]] = []

    def daily(i: int) -> Optional[tuple[float, int]]:
        tr = bt.simulate_b1_trade(
            d, i, bbi_d, **{**prr.LIVE_PARAMS, "time_stop_bars": max_hold}
        )
        if bt.is_unrealized_reason(tr.get("reason")) and not keep_open:
            raise _Edge
        if tr.get("skipped"):
            return None
        return float(tr["ret"]) * 100, 2

    for i in idxs:
        if a is None or i + 1 >= len(d) or a["first"][i] < 0 or a["count"][i] != 4:
            drops["no_minute"] += 1
            continue
        t0 = int(a["first"][i] + 4)
        if a["first"][i + 1] != t0:
            drops["no_minute"] += 1
            continue
        if t0 < WARM_60 or not (
            np.isfinite(a["b"][t0 - 1]) and np.isfinite(a["j"][t0 - 1])
        ):
            drops["no_warm"] += 1
            continue
        low0 = float(a["dlow"][i])
        try:
            b0 = daily(i)
            if b0 is None:
                drops["b0_unfilled"] += 1
                continue
            res: dict[str, tuple[float, int]] = {}
            outcome, ent, n_press = scan_entry(a, t0, low0)
            wait = None if ent is None else ent - t0
            low_e = (
                low0 if ent is None else min(low0, float(np.min(a["l"][t0 : ent + 1])))
            )
            m_desc: dict[str, Any] = {}
            for arm in ("M", "S1", "S2", "S3"):
                if ent is None:
                    res[arm] = (0.0, 0)
                    continue
                hz = hold(a, ent, low_e, CFG[arm], **hk)
                res[arm] = (hz["gross"], hz["n_half"])
                if arm == "M":
                    m_desc = hz
            m_next = None
            if ent is not None:
                hn = hold(a, ent, low_e, CFG["M"], fill="next_open", **hk)
                m_next = _net(hn["gross"], hn["n_half"])
            if ent is None:
                res["D1"] = (0.0, 0)
            else:
                d1 = daily(int(a["dayi"][ent]))
                res["D1"] = (0.0, 0) if d1 is None else d1
            h2 = hold(a, t0 - 1, low0, CFG["D2"], **hk)
            res["D2"] = (h2["gross"], h2["n_half"])
            rand = np.full(N_WAIT, np.nan, dtype=np.float32)
            for w in range(1, N_WAIT):
                lw_ = min(low0, float(np.min(a["l"][t0 : t0 + w + 1])))
                hr = hold(a, t0 + w, lw_, CFG["M"], **hk)
                rand[w] = _net(hr["gross"], hr["n_half"])
        except _Gap:
            drops["gap"] += 1
            continue
        except _Edge:
            drops["edge"] += 1
            continue
        out.append(
            {
                "code": code,
                "i": i,
                "date": ds[i],
                "_seg": seg,
                "year": int(ds[i][:4]),
                "b0": _net(*b0),
                "b0_gross": b0[0],
                "ret": {k: (_net(*v) if v[1] else 0.0) for k, v in res.items()},
                "gross": {k: v[0] for k, v in res.items()},
                "n_half": {k: v[1] for k, v in res.items()},
                "part": {k: bool(v[1]) for k, v in res.items()},
                "wait": wait,
                "outcome": outcome,
                "pressure": n_press,
                "m_next_open": m_next,
                "m_desc": {
                    k: m_desc.get(k)
                    for k in ("reason", "adds", "hold_bars", "base_ret", "mfe", "mae")
                }
                if m_desc
                else None,
                "rand": rand,
            }
        )
    return out, drops


# ---------------------------------------------------------------------------
# 读数与判据
# ---------------------------------------------------------------------------


def _margin(rets: list[float]) -> Optional[float]:
    if not rets:
        return None
    v = float(kit._weighted_margin(np.ones((1, len(rets))), np.asarray(rets, float))[0])
    return v if v == v else None


def window_reading(
    recs: list[dict[str, Any]], cids: list[int], arm: str, seed: int
) -> dict[str, Any]:
    diff = [x["ret"][arm] - x["b0"] for x in recs]
    bd = kit.paired_mean_bounds(diff, cids, seed=seed, n_boot=N_BOOT)
    part = [(x["ret"][arm], c) for x, c in zip(recs, cids) if x["part"][arm]]
    ra, ca = [v for v, _ in part], [c for _, c in part]
    rb, cb = [x["b0"] for x in recs], list(cids)
    md = (
        kit.margin_delta_bounds(ra, ca, rb, cb, seed=seed, n_boot=N_BOOT)
        if ra and rb
        else {"delta": None, "lo": None, "hi": None}
    )
    return {
        "n_signals": len(recs),
        "n_part": len(ra),
        "n_clusters_part": len(set(ca)),
        "participation": round(len(ra) / len(recs), 4) if recs else None,
        "mean": round(float(np.mean([x["ret"][arm] for x in recs])), 4)
        if recs
        else None,
        "mean_b0": round(float(np.mean(rb)), 4) if rb else None,
        "delta": bd["delta"],
        "lo": bd["lo"],
        "hi": bd["hi"],
        "se": bd["se"],
        "margin": _margin(ra),
        "margin_b0": _margin(rb),
        "margin_delta": md["delta"],
        "margin_lo": md["lo"],
        "margin_hi": md["hi"],
        "p_big": round(sum(v >= 20 for v in ra) / len(ra), 4) if ra else None,
    }


def random_pool(
    recs: list[dict[str, Any]],
    cids: list[int],
    segs: tuple[str, ...],
    n: int,
    seed: int,
) -> dict[str, Any]:
    """C4 随机臂：整簇抽签（``criteria_kit.cluster_draw``），签 = M 的逐信号「等待根数 / 放弃」，
    抽到 w ⇒ 第 w 根收盘随机进底仓 + M 的出场（逐信号预算的 ``rand[w]``），放弃 ⇒ 0。
    过门 = 两窗各自参与簇 ≥ ``MIN_CLUSTERS``；池值 = 两窗合并的 mean(随机臂 − B0)。"""
    rng = random.Random(seed)
    choices = tuple(x["wait"] for x in recs)
    if not recs:
        return kit.assemble_c4_pool(n, lambda _i: None, cap_factor=10)
    rand = np.stack([np.asarray(x["rand"], dtype=float) for x in recs])
    b0 = np.asarray([x["b0"] for x in recs], dtype=float)
    seg_ix = np.asarray([segs.index(x["_seg"]) for x in recs])
    cid = np.asarray(cids)
    rows = np.arange(len(recs))

    def evaluate(_i: int) -> Optional[float]:
        if DRAW_PER_SIGNAL:
            draws = [rng.choice(choices) for _ in recs]
        else:
            draws = kit.cluster_draw(cids, choices, rng)
        w = np.asarray([-1 if v is None else v for v in draws])
        vals = np.where(w >= 0, rand[rows, np.maximum(w, 0)], 0.0)
        part = (w >= 0) & np.isfinite(vals)
        vals = np.where(part, vals, 0.0)
        for k in range(len(segs)):
            if len(np.unique(cid[part & (seg_ix == k)])) < kit.MIN_CLUSTERS:
                return None
        return float(np.mean(vals - b0))

    return kit.assemble_c4_pool(n, evaluate, cap_factor=10)


def judge(
    recs_by_seg: dict[str, list[dict[str, Any]]],
    *,
    n_random: int = N_RANDOM,
    seed: int = 0,
) -> dict[str, Any]:
    segs = tuple(recs_by_seg)
    cids_by = {w: kit.cluster_ids(r) for w, r in recs_by_seg.items()}
    merged = [x for w in segs for x in recs_by_seg[w]]
    merged_c = kit.cluster_ids(merged)
    out: dict[str, Any] = {}
    for k, arm in enumerate(ARMS):
        wins = {
            w: window_reading(recs_by_seg[w], cids_by[w], arm, seed + 17 * k)
            for w in segs
            if recs_by_seg[w]
        }
        c1 = all(
            wins.get(w, {}).get("n_clusters_part", 0) >= kit.MIN_CLUSTERS for w in segs
        )
        c2 = all(
            (wins.get(w) or {}).get("lo") is not None and wins[w]["lo"] > 0
            for w in segs
        )
        b = recs_by_seg.get("mining_b", [])
        cb = cids_by.get("mining_b", [])
        per_year = {}
        for y in kit.RECENT_YEARS:
            sel = [(x, c) for x, c in zip(b, cb) if x["year"] == y]
            if not sel:
                continue
            bd = kit.paired_mean_bounds(
                [x["ret"][arm] - x["b0"] for x, _ in sel],
                [c for _, c in sel],
                seed=seed + 31 * y,
                n_boot=N_BOOT,
            )
            per_year[y] = {
                "point": bd["delta"],
                "lo": bd["lo"],
                "hi": bd["hi"],
                "n_clusters": len({c for x, c in sel if x["part"][arm]}),
            }
        c3 = kit.yearly_stability(per_year, null=0.0)
        merged_delta = (
            float(np.mean([x["ret"][arm] - x["b0"] for x in merged]))
            if merged
            else None
        )
        entry: dict[str, Any] = {
            "windows": wins,
            "merged_delta": merged_delta,
            "yearly_b": c3,
            "C1": c1,
            "C2": c2,
            "C3": c3["ok"],
            "role": "candidate" if arm in CANDIDATES else "descriptive",
        }
        if arm in CANDIDATES:
            c4p = random_pool(merged, merged_c, segs, n_random, seed + 101 * (k + 1))
            pool = c4p["pool"]
            thr = kit.batch_threshold(pool, len(CANDIDATES)) if pool else None
            if not pool:
                c4 = "indeterminate"
            elif len(pool) < C4_MIN_POOL:
                c4 = "provisional"
            else:
                c4 = (
                    "confirmed_pass"
                    if merged_delta is not None
                    and thr is not None
                    and merged_delta > thr
                    else "confirmed_fail"
                )
            entry["c4"] = {
                "state": c4,
                "threshold": thr,
                "pool_n": len(pool),
                "m": len(CANDIDATES),
                "evaluated": c4p["evaluated"],
                "gate_pass_rate": c4p["gate_pass_rate"],
            }
            entry["verdict"] = kit.verdict_four_state(
                c1_ok=c1, c2_ok=c2, c3_ok=c3["ok"], c4_state=c4
            )
        out[arm] = entry
    return out


def describe(recs_by_seg: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """M 的描述读数：放弃原因、等待根数、被放弃信号在 B0 下的收益、加仓次数、持有根数、MFE / MAE、离场原因、次根开盘成交副读数。"""
    out: dict[str, Any] = {}
    for w, recs in recs_by_seg.items():
        if not recs:
            continue
        outcomes: dict[str, int] = {}
        for x in recs:
            outcomes[x["outcome"]] = outcomes.get(x["outcome"], 0) + 1
        ent = [x for x in recs if x["m_desc"]]
        gave = [x["b0"] for x in recs if not x["m_desc"]]
        reasons: dict[str, int] = {}
        for x in ent:
            reasons[x["m_desc"]["reason"]] = reasons.get(x["m_desc"]["reason"], 0) + 1
        nxt = [x["m_next_open"] - x["b0"] for x in ent if x["m_next_open"] is not None]

        def mean(v: list[float]) -> Optional[float]:
            return round(float(np.mean(v)), 4) if v else None

        cap = [
            x["m_desc"]["base_ret"] / x["m_desc"]["mfe"]
            for x in ent
            if x["m_desc"]["mfe"] and x["m_desc"]["mfe"] > 0
        ]
        out[w] = {
            "outcomes": outcomes,
            "wait_mean": mean([x["wait"] for x in ent]),
            "abandoned_b0_mean": mean(gave),
            "adds_mean": mean([x["m_desc"]["adds"] for x in ent]),
            "hold_bars_mean": mean([x["m_desc"]["hold_bars"] for x in ent]),
            "mfe_mean": mean([x["m_desc"]["mfe"] for x in ent]),
            "mae_mean": mean([x["m_desc"]["mae"] for x in ent]),
            "capture_median": round(float(np.median(cap)), 4) if cap else None,
            "exit_reasons": reasons,
            "next_open_delta_vs_b0_entered": mean(nxt),
        }
    return out


def cost_block(
    recs_by_seg: dict[str, list[dict[str, Any]]], side_bps: Optional[float] = None
) -> dict[str, Any]:
    """成本副读数：每臂每窗 mean(臂 − B0) 在 25bp 与副成本（默认 50bp）下的值与是否翻号（按半份往返次数平移）。"""
    from custos.research import cost_sensitivity as cs  # noqa: PLC0415

    side = cs.DEFAULT_SIDE_BPS if side_bps is None else side_bps
    out: dict[str, Any] = {"base_bps": COST_BPS, "side_bps": side, "deltas": {}}
    for w, recs in recs_by_seg.items():
        if not recs:
            continue
        for arm in ARMS:
            d = {}
            for tag, bps in (("base", COST_BPS), ("side", side)):
                d[tag] = round(
                    float(
                        np.mean(
                            [
                                _net(x["gross"][arm], x["n_half"][arm], bps)
                                - _net(x["b0_gross"], 2, bps)
                                for x in recs
                            ]
                        )
                    ),
                    5,
                )
            d["flip"] = (d["base"] > 0) != (d["side"] > 0)
            out["deltas"][f"{arm}_vs_B0_{w}"] = d
    return out


def power_block(arms: dict[str, Any]) -> dict[str, Any]:
    """功效（描述）：M 每窗 Δ 的簇 bootstrap 标准误与 MDE ≈ 2.8 × se（pp）。"""
    out: dict[str, Any] = {}
    for w, rd in arms["M"]["windows"].items():
        se = rd.get("se")
        out[w] = {
            "n_signals": rd["n_signals"],
            "se_pp": None if se is None else round(se, 4),
            "mde_pp": None if se is None else round(2.8 * se, 4),
        }
    return out


# ---------------------------------------------------------------------------
# 生产路径
# ---------------------------------------------------------------------------

_W: dict[str, Any] = {}


def _w_init(
    regime: dict[str, str],
    count: int,
    cache_dir: str,
    segs: dict[str, tuple[str, str]],
    max_hold: int = 0,
    keep_open: bool = False,
) -> None:
    _W.update(
        regime=regime,
        count=count,
        cache_dir=cache_dir,
        segs=segs,
        max_hold=max_hold,
        keep_open=keep_open,
    )


def _w_code(code: str) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    from custos.core.code_utils import market_of  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import minute60_cache as mc  # noqa: PLC0415

    res: dict[str, list[dict[str, Any]]] = {}
    drops: dict[str, int] = {}
    symbol = market_of(code) + code
    for seg, (s, e) in _W["segs"].items():
        df = bt._load_one_bars(code, _W["count"], s, e, warmup_bars=300)
        if df is None or len(df) < 150:
            res[seg] = []
            continue
        m60 = mc.load_symbol(Path(_W["cache_dir"]), seg, symbol)
        recs, dr = code_records(
            code,
            df,
            m60,
            _W["regime"],
            seg,
            (s, e),
            max_hold=_W.get("max_hold", 0),
            keep_open=_W.get("keep_open", False),
        )
        res[seg] = recs
        for k, v in dr.items():
            drops[f"{seg}.{k}"] = drops.get(f"{seg}.{k}", 0) + v
    return res, drops


def seg_ranges(manifest: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """挖掘 A 固定；挖掘 B 段末 = 缓存 manifest 记录的 B 段末（拼接比对不过 ⇒ 2024-12-31）。"""
    b_end = str(manifest["segments"]["mining_b"]["range"][1])
    return {
        "mining_a": lw.SEG_MINING_A,
        "mining_b": (lw.SEG_MINING_B[0], f"{b_end[:4]}-{b_end[4:6]}-{b_end[6:]}"),
    }


def _production(args: Any) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    from custos.core.code_utils import market_of  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import minute60_cache as mc  # noqa: PLC0415
    from custos.research.exit_c5_terminal import check_reach  # noqa: PLC0415

    manifest = mc.read_manifest(Path(args.cache_dir))
    segs = seg_ranges(manifest)
    ns = argparse.Namespace(
        codes_file=args.codes_file,
        universe_local=args.universe_local,
        universe_sample=args.universe_sample,
        seed=args.universe_seed,
        codes=args.codes,
    )
    codes_all = bt._resolve_universe(ns, _build_parser())
    args.universe_meta = getattr(ns, "universe_meta", None)
    codes = [c for c in codes_all if market_of(c) in {"SH", "SZ"}]
    check_reach(args.count, lw.SEG_MINING_A[0])
    regime = bt.load_amv_regime(since=lw.SEG_MINING_A[0])
    if not regime:
        raise RuntimeError("0AMV regime 读不到")
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in segs}
    drops: dict[str, int] = {}

    def take(r: tuple[dict[str, list[dict[str, Any]]], dict[str, int]]) -> None:
        for s in segs:
            out[s] += r[0][s]
        for k, v in r[1].items():
            drops[k] = drops.get(k, 0) + v

    procs = int(args.warm_procs or 0)
    init = (
        regime,
        args.count,
        str(args.cache_dir),
        segs,
        args.max_hold,
        args.keep_open_end,
    )
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(procs, initializer=_w_init, initargs=init) as ex:
            for k, r in enumerate(ex.map(_w_code, codes, chunksize=4), 1):
                take(r)
                if k % 200 == 0:
                    print(f"[R55] {k}/{len(codes)}", file=sys.stderr)
    else:
        _w_init(*init)
        for c in codes:
            take(_w_code(c))
    meta = {
        "segments": {k: list(v) for k, v in segs.items()},
        "cache": {
            "code_sha": manifest["code_sha"],
            "built_at": manifest["built_at"],
            "splice": manifest.get("splice"),
        },
        "n_codes_excluded_bj": len(codes_all) - len(codes),
        "drops": drops,
    }
    return out, meta


def run_study(
    args: Any,
    *,
    recs_fn: Optional[
        Callable[[Any], tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]]
    ] = None,
) -> dict[str, Any]:
    from custos.research import provenance as pv  # noqa: PLC0415

    for nm, (s, e) in _DEF_SEGS.items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"right_side_60m_study 窗口校验失败 {nm}: {bad}")
    recs, meta = (recs_fn or _production)(args)
    for nm, (s, e) in (meta.get("segments") or {}).items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"right_side_60m_study 窗口校验失败 {nm}: {bad}")
    if not any(recs.get(s) for s in recs):
        raise RuntimeError("空结果护栏：两挖掘段 0 个可用信号——不落盘")
    arms = judge(recs, n_random=args.n_random, seed=args.seed)
    last = max((x["date"] for s in recs for x in recs[s]), default=None)
    return {
        "unit": "R55",
        "kind": "r55",
        "tag": args.tag,
        "criteria_version": CRITERIA_VERSION,
        "segments": meta.get("segments"),
        "cache": meta.get("cache"),
        "n_signals": {s: len(v) for s, v in recs.items()},
        "drops": meta.get("drops"),
        "n_codes_excluded_bj": meta.get("n_codes_excluded_bj"),
        "audit": audit_block(args),
        "arms": arms,
        "describe_M": describe(recs),
        "cost_sensitivity": cost_block(recs),
        "power": power_block(arms),
        "verdicts": {k: v["verdict"] for k, v in arms.items() if "verdict" in v},
        "window_usage": {
            "window": "not_read",
            "k": None,
            "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记",
        },
        "provenance": pv.build(
            args,
            unit="R55",
            criteria_version=CRITERIA_VERSION,
            pre_reg_doc=RESEARCH_DIR / "R55_right_side_60m_split_exit.md",
            data_last_date=last,
        ),
    }


def audit_block(args: Any) -> Optional[dict[str, Any]]:
    """段末剔除偏差审计标记（v0.696）：开了 ``--max-hold`` / ``--keep-open-end`` 才有；读数只作描述，不替代原判决。"""
    mh = int(getattr(args, "max_hold", 0) or 0)
    ko = bool(getattr(args, "keep_open_end", False))
    if not mh and not ko:
        return None
    return {
        "max_hold": mh,
        "keep_open_end": ko,
        "note": "段末剔除偏差审计：所有臂统一持有上限 + 段末未平按收盘标记；只作描述，不替代预注册判决",
    }


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="R55 B1 右侧入场（60 分钟 BBI 站稳）+ 底仓 / 加仓两段出场 vs 当根进（只读挖掘 A∪B）"
    )
    ap.add_argument("--codes", default="")
    ap.add_argument("--codes-file", default="")
    ap.add_argument("--universe-local", action="store_true")
    ap.add_argument("--universe-sample", type=int, default=0)
    ap.add_argument("--universe-seed", type=int, default=0)
    ap.add_argument("--count", type=int, default=100000)
    ap.add_argument(
        "--cache-dir",
        default="artifacts/cache/minute60",
        help="minute60_cache 构建的目录",
    )
    ap.add_argument(
        "--warm-procs",
        type=int,
        default=0,
        help="逐票进程并行路数（建议 = 物理核数 − 2）",
    )
    ap.add_argument(
        "--n-random", type=int, default=N_RANDOM, help="C4 随机臂数（预注册 200）"
    )
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tag", default="r55_v1")
    ap.add_argument("--out-dir", default=str(LOGS / "right_side_60m"))
    ap.add_argument(
        "--max-hold",
        type=int,
        default=0,
        help="审计（v0.696）：所有臂统一持有上限（交易日，0 = 不设，预注册口径）",
    )
    ap.add_argument(
        "--keep-open-end",
        action="store_true",
        help="审计（v0.696）：段末仍持仓按段末收盘标记、不整笔剔除（缺省 = 预注册的段末同剔）",
    )
    return ap


def _jsonable(o: Any) -> Any:
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    return str(o)


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = _build_parser().parse_args(argv)
    args.cmdline = " ".join(
        sys.argv if argv is None else ["right_side_60m_study", *argv]
    )
    try:
        rep = run_study(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir) / f"_right_side_60m__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            rep, ensure_ascii=False, indent=2, default=_jsonable, allow_nan=True
        ),
        encoding="utf-8",
    )
    print("[R55] " + "  ".join(f"{k}={v}" for k, v in rep["verdicts"].items()))
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
