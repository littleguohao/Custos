# -*- coding: utf-8 -*-
"""R58 B1 日线入场 + 60 分钟 BBI 出场（v0.694，预注册见
``governance/research/R58_daily_entry_60m_bbi_exit.md``，规则以该文档「规则定义」节为准）。

同一批 B1 信号（日 J<13 ∧ 0AMV 做多，j_low gate 同口径 collect_all，与 R52 / R55 同），同一个买点（信号日收盘全仓）：

- **B0**：现行出场 ``plan_rules_replay.LIVE_PARAMS``（日线引擎）。
- **N 主臂（唯一候选）**：信号日次日第 1 根 60 分钟线起逐根看。站稳前，60 分钟 BBI 一旦成为阻力位
  （受压 1 次：最高 ≥ BBI×0.99、收盘 < BBI 且下一根收盘更低；或上穿后下一根收盘跌回 BBI 下方）⇒ 该根收盘卖；
  站稳（上穿 + 下一根收盘 ≥ BBI）之后，连续 2 根收盘 < BBI ⇒ 第 2 根收盘卖；全程收盘 ≤ 买入价 × 0.9 ⇒ 卖。
- 描述臂：S1 受压累计 2 次才卖；S2 站稳后累计跌破 2 次（中间站回也算）才卖；D1 只加规则 1、站稳后交回现行出场。

主量 = 每个信号的收益率（%，全仓，扣 25bp），N − B0 逐信号配对、簇 bootstrap（``criteria_kit.paired_mean_bounds``）。
判据只判 N：C1 两窗簇 ≥30；C2 两窗 95% 下界 >0；C3 挖掘 B 逐年稳定；C4 = 整簇按 N 的「持有根数」分布抽签、
同一买点持有到第 h 根收盘卖（−10% 止损先触发则按止损），200 臂，判定线 ``batch_threshold(pool, m=1)``。只读挖掘 A / B。
60 分钟数据、复权映射、剔除口径同 R55（``right_side_60m_study.prepare`` / ``minute60_cache``）。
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
from custos.research import right_side_60m_study as rs

CRITERIA_VERSION = "v0.694"
COST_BPS = 25.0
N_RANDOM = 200
C4_MIN_POOL = 50
N_BOOT = 400
STOP = 0.10
PRESS_GATE = rs.PRESS_GATE
#: 随机卖点最长持有根数（= 段末隔离带 90 天 ≈ 60 个交易日 × 4）；N 持有更久的签按此截断（比例写进产物）
H_CAP = 240
#: 臂 → (规则 1 受压次数, 规则 2 计法)
CFG: dict[str, tuple[int, str]] = {
    "N": (1, "consec"),
    "S1": (2, "consec"),
    "S2": (1, "count"),
}
ARMS = ("N", "S1", "S2", "D1")
CANDIDATES = ("N",)
#: 回归哨兵开关：True = 随机臂逐信号独立抽签（错误构造，测试用）
DRAW_PER_SIGNAL = False

_Gap, _Edge = rs._Gap, rs._Edge


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------


def exit_60m(
    a: dict[str, Any],
    t0: int,
    price: float,
    *,
    press_max: int = 1,
    breaks: str = "consec",
    fill: str = "close",
    stop_rule2: bool = True,
    use_stop: bool = True,
    until_day: Optional[int] = None,
) -> dict[str, Any]:
    """买点在 t0 之前（信号日收盘，价 ``price``）的 60 分钟出场 → {ret, reason, hold, stood, m}。

    逐根收盘依次判：① 收盘 ≤ 买入价 × (1 − STOP) ⇒ stop；② 站稳前：上一根是上穿且本根收盘 ≥ BBI ⇒ 站稳，
    否则受压 +1；或上一根是受压候选（最高 ≥ BBI×0.99、收盘 < BBI）且本根收盘更低 ⇒ 受压 +1（每根最多一次）；
    受压 ≥ ``press_max`` ⇒ resist；③ 站稳后：``consec`` = 连续 2 根收盘 < BBI，``count`` = 收盘由 ≥BBI 转 <BBI 累计 2 次 ⇒ bbi2。
    ``stop_rule2=False`` ⇒ 站稳即返回（reason=stood，供 D1 交回现行出场）；``use_stop=False`` ⇒ 不判 −10%
    （D1 的止损归现行出场）；``until_day`` ⇒ 越过该日线序号仍未触发即返回 reason=none。
    缺日 ⇒ ``_Gap``；走到末端 ⇒ ``_Edge``。"""
    c, h, b, ok, o = a["c"], a["h"], a["b"], a["ok"], a["o"]
    n = len(c)
    stood = None
    pressure = 0
    pending = cand = False
    below = n_breaks = 0
    m = t0
    while True:
        if m >= n:
            raise _Edge
        if until_day is not None and int(a["dayi"][m]) > until_day:
            return {
                "ret": None,
                "reason": "none",
                "hold": m - t0,
                "stood": stood,
                "m": m,
            }
        if not ok[m]:
            raise _Gap
        cm = float(c[m])
        reason = None
        if use_stop and cm <= price * (1 - STOP):
            reason = "stop"
        elif stood is None:
            counted = False
            if pending:
                pending = False
                if cm >= b[m]:
                    stood = m
                    if not stop_rule2:
                        return {
                            "ret": None,
                            "reason": "stood",
                            "hold": m - t0 + 1,
                            "stood": m,
                            "m": m,
                        }
                else:
                    pressure += 1
                    counted = True
            elif cand and cm < c[m - 1]:
                pressure += 1
            if stood is None:
                if pressure >= press_max:
                    reason = "resist"
                else:
                    pending = bool(c[m - 1] <= b[m - 1] and cm > b[m])
                    cand = bool(not counted and h[m] >= PRESS_GATE * b[m] and cm < b[m])
        else:
            if breaks == "consec":
                below = below + 1 if cm < b[m] else 0
                if below >= 2:
                    reason = "bbi2"
            else:
                if cm < b[m] and c[m - 1] >= b[m - 1]:
                    n_breaks += 1
                if n_breaks >= 2:
                    reason = "bbi2"
        if reason is not None:
            if fill == "close":
                out_px = cm
            else:
                if m + 1 >= n:
                    raise _Edge
                if not ok[m + 1]:
                    raise _Gap
                out_px = float(o[m + 1])
            return {
                "ret": out_px / price - 1,
                "reason": reason,
                "hold": m - t0 + 1,
                "stood": stood,
                "m": m,
            }
        m += 1


def random_path(a: dict[str, Any], t0: int, price: float) -> np.ndarray:
    """随机卖点表：第 h 根（1 起）收盘卖的收益（%）；先触到 −10% 止损则此后都按止损那根计；
    缺日 / 数据末端之后按最后一根可用收盘计。长度 H_CAP。"""
    c, ok = a["c"], a["ok"]
    out = np.empty(H_CAP, dtype=np.float32)
    val = np.nan
    frozen = False
    for k in range(H_CAP):
        m = t0 + k
        if not frozen:
            if m >= len(c) or not ok[m]:
                frozen = True
            else:
                val = (float(c[m]) / price - 1) * 100
                frozen = bool(c[m] <= price * (1 - STOP))
        out[k] = val
    return out


# ---------------------------------------------------------------------------
# 逐票记录
# ---------------------------------------------------------------------------


def _net(ret_pct: float, bps: float = COST_BPS) -> float:
    return ret_pct - bps / 100


def code_records(
    code: str,
    df: pd.DataFrame,
    m60: Optional[dict[str, np.ndarray]],
    regime: dict[str, str],
    seg: str,
    seg_range: tuple[str, str],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """单票单段 → (信号记录, 剔除计数)。剔除：no_minute / no_warm / gap / edge / b0_unfilled。"""
    from custos.core.indicators import bbi_series  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import plan_rules_replay as prr  # noqa: PLC0415

    drops = {"no_minute": 0, "no_warm": 0, "gap": 0, "edge": 0, "b0_unfilled": 0}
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
    a = rs.prepare(d, m60) if m60 is not None and len(m60.get("date", ())) else None
    bbi_d = bbi_series(d["close"])
    out: list[dict[str, Any]] = []
    for i in idxs:
        if a is None or i + 1 >= len(d) or a["first"][i] < 0 or a["count"][i] != 4:
            drops["no_minute"] += 1
            continue
        t0 = int(a["first"][i] + 4)
        if a["first"][i + 1] != t0:
            drops["no_minute"] += 1
            continue
        if t0 < rs.WARM_60 or not np.isfinite(a["b"][t0 - 1]):
            drops["no_warm"] += 1
            continue
        price = float(a["dclose"][i])
        try:
            tr = bt.simulate_b1_trade(d, i, bbi_d, **prr.LIVE_PARAMS)
            if bt.is_unrealized_reason(tr.get("reason")):
                raise _Edge
            if tr.get("skipped"):
                drops["b0_unfilled"] += 1
                continue
            b0 = float(tr["ret"]) * 100
            res = {}
            for arm, (pm, br) in CFG.items():
                res[arm] = exit_60m(a, t0, price, press_max=pm, breaks=br)
            nxt = exit_60m(a, t0, price, fill="next_open")
            r1 = exit_60m(
                a,
                t0,
                price,
                stop_rule2=False,
                use_stop=False,
                until_day=int(tr["exit_idx"]),
            )
            if r1["reason"] == "resist":
                rest = r1["ret"] * 100
                sc = tr.get("scale_out_idx")
                if sc is not None and int(sc) < int(a["dayi"][r1["m"]]):
                    frac = float(tr["scale_out_frac"])
                    d1 = frac * float(tr["scale_out_ret"]) * 100 + (1 - frac) * rest
                else:
                    d1 = rest
                d1_src = r1["reason"]
            else:
                d1, d1_src = b0, "live"
            rand = random_path(a, t0, price)
        except _Gap:
            drops["gap"] += 1
            continue
        except _Edge:
            drops["edge"] += 1
            continue
        nb = res["N"]
        out.append(
            {
                "code": code,
                "i": i,
                "date": ds[i],
                "_seg": seg,
                "year": int(ds[i][:4]),
                "b0": _net(b0),
                "b0_gross": b0,
                "ret": {
                    **{k: _net(v["ret"] * 100) for k, v in res.items()},
                    "D1": _net(d1),
                },
                "gross": {**{k: v["ret"] * 100 for k, v in res.items()}, "D1": d1},
                "hold": int(nb["hold"]),
                "reason": nb["reason"],
                "stood": nb["stood"] is not None,
                "above_at_buy": bool(a["c"][t0 - 1] > a["b"][t0 - 1]),
                "d1_src": d1_src,
                "n_next_open": _net(nxt["ret"] * 100),
                "rand": rand,
            }
        )
    return out, drops


# ---------------------------------------------------------------------------
# 读数与判据
# ---------------------------------------------------------------------------


def window_reading(
    recs: list[dict[str, Any]], cids: list[int], arm: str, seed: int
) -> dict[str, Any]:
    diff = [x["ret"][arm] - x["b0"] for x in recs]
    bd = kit.paired_mean_bounds(diff, cids, seed=seed, n_boot=N_BOOT)
    ra = [x["ret"][arm] for x in recs]
    rb = [x["b0"] for x in recs]
    md = (
        kit.margin_delta_bounds(ra, cids, rb, cids, seed=seed, n_boot=N_BOOT)
        if recs
        else {}
    )
    return {
        "n_signals": len(recs),
        "n_clusters": len(set(cids)),
        "mean": round(float(np.mean(ra)), 4) if ra else None,
        "mean_b0": round(float(np.mean(rb)), 4) if rb else None,
        "delta": bd["delta"],
        "lo": bd["lo"],
        "hi": bd["hi"],
        "se": bd["se"],
        "margin": rs._margin(ra),
        "margin_b0": rs._margin(rb),
        "margin_delta": md.get("delta"),
        "margin_lo": md.get("lo"),
        "margin_hi": md.get("hi"),
        "p_big": round(sum(v >= 20 for v in ra) / len(ra), 4) if ra else None,
        "p_bigloss": round(sum(v <= -10 for v in ra) / len(ra), 4) if ra else None,
    }


def random_pool(
    recs: list[dict[str, Any]],
    cids: list[int],
    segs: tuple[str, ...],
    n: int,
    seed: int,
) -> dict[str, Any]:
    """C4 随机卖点：整簇抽签（``criteria_kit.cluster_draw``），签 = N 的逐信号持有根数（> H_CAP 截断到 H_CAP），
    同一买点第 h 根收盘卖（``rand[h−1]``）。过门 = 两窗簇各 ≥30；池值 = 两窗合并 mean(随机臂 − B0)。"""
    rng = random.Random(seed)
    if not recs:
        return kit.assemble_c4_pool(n, lambda _i: None, cap_factor=10)
    choices = tuple(min(int(x["hold"]), H_CAP) for x in recs)
    rand = np.stack([np.asarray(x["rand"], dtype=float) for x in recs]) - COST_BPS / 100
    b0 = np.asarray([x["b0"] for x in recs], dtype=float)
    seg_ix = np.asarray([segs.index(x["_seg"]) for x in recs])
    cid = np.asarray(cids)
    rows = np.arange(len(recs))

    def evaluate(_i: int) -> Optional[float]:
        if DRAW_PER_SIGNAL:
            draws = [rng.choice(choices) for _ in recs]
        else:
            draws = kit.cluster_draw(cids, choices, rng)
        h = np.asarray(draws) - 1
        vals = rand[rows, h]
        good = np.isfinite(vals)
        for k in range(len(segs)):
            if len(np.unique(cid[good & (seg_ix == k)])) < kit.MIN_CLUSTERS:
                return None
        return float(np.mean(np.where(good, vals, 0.0) - b0))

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
        c1 = all(wins.get(w, {}).get("n_clusters", 0) >= kit.MIN_CLUSTERS for w in segs)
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
                "n_clusters": bd["n_clusters"],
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
    """N 的描述读数：离场原因、被规则 1 卖掉的信号在 B0 下的收益、持有根数、站稳比例、买时已在 BBI 上方的比例、
    持有 > H_CAP 的比例、下一根开盘成交副读数、D1 由规则 1 提前卖的比例。"""
    out: dict[str, Any] = {}
    for w, recs in recs_by_seg.items():
        if not recs:
            continue
        reasons: dict[str, int] = {}
        for x in recs:
            reasons[x["reason"]] = reasons.get(x["reason"], 0) + 1
        holds = [x["hold"] for x in recs]
        resist = [x for x in recs if x["reason"] == "resist"]

        def mean(v: list[float]) -> Optional[float]:
            return round(float(np.mean(v)), 4) if v else None

        out[w] = {
            "exit_reasons": reasons,
            "resist_b0_mean": mean([x["b0"] for x in resist]),
            "resist_n_mean": mean([x["ret"]["N"] for x in resist]),
            "hold_mean": mean(holds),
            "hold_median": float(np.median(holds)) if holds else None,
            "share_over_hcap": round(sum(h > H_CAP for h in holds) / len(holds), 5),
            "share_stood": round(sum(x["stood"] for x in recs) / len(recs), 4),
            "share_above_at_buy": round(
                sum(x["above_at_buy"] for x in recs) / len(recs), 4
            ),
            "next_open_delta_vs_b0": mean([x["n_next_open"] - x["b0"] for x in recs]),
            "d1_rule1_share": round(
                sum(x["d1_src"] != "live" for x in recs) / len(recs), 4
            ),
        }
    return out


def cost_block(
    recs_by_seg: dict[str, list[dict[str, Any]]], side_bps: Optional[float] = None
) -> dict[str, Any]:
    """成本副读数：两边都是一笔全仓往返，平移成本对 Δ 无影响——仍按 ``cost_sensitivity`` 口径报出以留痕。"""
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
                                _net(x["gross"][arm], bps) - _net(x["b0_gross"], bps)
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
    out: dict[str, Any] = {}
    for w, rd in arms["N"]["windows"].items():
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
    regime: dict[str, str], count: int, cache_dir: str, segs: dict[str, tuple[str, str]]
) -> None:
    _W.update(regime=regime, count=count, cache_dir=cache_dir, segs=segs)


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
        recs, dr = code_records(code, df, m60, _W["regime"], seg, (s, e))
        res[seg] = recs
        for k, v in dr.items():
            drops[f"{seg}.{k}"] = drops.get(f"{seg}.{k}", 0) + v
    return res, drops


def _production(args: Any) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    from custos.core.code_utils import market_of  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import minute60_cache as mc  # noqa: PLC0415
    from custos.research.exit_c5_terminal import check_reach  # noqa: PLC0415

    manifest = mc.read_manifest(Path(args.cache_dir))
    segs = rs.seg_ranges(manifest)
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
    init = (regime, args.count, str(args.cache_dir), segs)
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(procs, initializer=_w_init, initargs=init) as ex:
            for k, r in enumerate(ex.map(_w_code, codes, chunksize=4), 1):
                take(r)
                if k % 200 == 0:
                    print(f"[R58] {k}/{len(codes)}", file=sys.stderr)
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

    for nm, (s, e) in rs._DEF_SEGS.items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"daily_entry_60m_exit_study 窗口校验失败 {nm}: {bad}")
    recs, meta = (recs_fn or _production)(args)
    for nm, (s, e) in (meta.get("segments") or {}).items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"daily_entry_60m_exit_study 窗口校验失败 {nm}: {bad}")
    if not any(recs.get(s) for s in recs):
        raise RuntimeError("空结果护栏：两挖掘段 0 个可用信号——不落盘")
    arms = judge(recs, n_random=args.n_random, seed=args.seed)
    last = max((x["date"] for s in recs for x in recs[s]), default=None)
    return {
        "unit": "R58",
        "kind": "r58",
        "tag": args.tag,
        "criteria_version": CRITERIA_VERSION,
        "h_cap": H_CAP,
        "segments": meta.get("segments"),
        "cache": meta.get("cache"),
        "n_signals": {s: len(v) for s, v in recs.items()},
        "drops": meta.get("drops"),
        "n_codes_excluded_bj": meta.get("n_codes_excluded_bj"),
        "arms": arms,
        "describe_N": describe(recs),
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
            unit="R58",
            criteria_version=CRITERIA_VERSION,
            pre_reg_doc=RESEARCH_DIR / "R58_daily_entry_60m_bbi_exit.md",
            data_last_date=last,
        ),
    }


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="R58 B1 日线入场 + 60 分钟 BBI 出场 vs 现行出场（只读挖掘 A∪B）"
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
        help="minute60_cache 构建的目录（沿用 R55 的 m60_v1）",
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
    ap.add_argument("--tag", default="r58_v1")
    ap.add_argument("--out-dir", default=str(LOGS / "daily_entry_60m"))
    return ap


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = _build_parser().parse_args(argv)
    args.cmdline = " ".join(
        sys.argv if argv is None else ["daily_entry_60m_exit_study", *argv]
    )
    try:
        rep = run_study(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir) / f"_daily_entry_60m__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            rep, ensure_ascii=False, indent=2, default=rs._jsonable, allow_nan=True
        ),
        encoding="utf-8",
    )
    print("[R58] " + "  ".join(f"{k}={v}" for k, v in rep["verdicts"].items()))
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
