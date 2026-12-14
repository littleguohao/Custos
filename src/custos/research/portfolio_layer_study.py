# -*- coding: utf-8 -*-
"""R56 B1 组合层（v0.685，预注册见 ``governance/research/R56_portfolio_layer.md``）。

交易集与出场钉死现行（日 J<13 ∧ 0AMV 做多，collect_all；``plan_rules_replay.LIVE_PARAMS``；成本 25bp），只改组合层四件事：

- 宽度（同时最多持仓 = 每日最多新开）3 / 5 / 8；
- 仓位方式：等权（该档满仓上限 ÷ 宽度，单票 ≤20%）/ 固定风险（止损打掉 1% 权益，单票 ≤20%）；
- 排序：V0 技术分 / 随机（分数置常数，顺序由平分种子定，零假设臂）；
- 0AMV 状态化：恒 80% / 恒 100% / 3 日爬坡（翻多第 1 个交易日 ≤40%、第 2 个 ≤60%、第 3 个起 ≤80%）。

36 格 + 描述臂（宽度 10 / 20、小市值优先），参照格 = 宽度 5、等权 16%、V0、恒 80%。主量 = **盯市**收益回撤比（CAGR ÷ 盯市最大回撤），
种子中位数；盯市 = 每只持仓每个交易日按收盘估值（分批止盈的半仓提前兑现不单独建模，按全仓收盘估值到最终平仓，回撤偏保守）。
仓位上限按持仓市值 ÷ 盯市权益计（与 ``simulate_portfolio_topn`` 的开仓金额口径不同，本单元自带模拟器）。

判据（写死）：C1 每窗选中 ≥100 笔且挖掘 B 覆盖 2022~2025；C2 两窗主量高于参照格、盯市回撤不深 5pp 以上、逐年胜参照 A ≥2/3 / B ≥3/4；
C3 宽度相邻格至少一个两窗也高于参照格、右尾富集 ≥ 参照 × 0.8；C4 V0 排序格须高于同结构随机排序格 200 种子的
``criteria_kit.batch_threshold``（m = 过 C2 的 V0 格数），结构维度无天然零假设（标 not_applicable）。候选 ≤3。只读挖掘 A / B。
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from custos.core.paths import LOGS, RESEARCH_DIR
from custos.research import criteria_kit as kit
from custos.research import load_window as lw

CRITERIA_VERSION = "v0.685"
COST_BPS = 25.0
SEGS = {"mining_a": lw.SEG_MINING_A, "mining_b": lw.SEG_MINING_B}
WIDTHS = (3, 5, 8)
SIZINGS = ("eq", "risk")
ORDERS = ("v0", "rnd")
TIERS = ("c80", "c100", "ramp")
REF = (5, "eq", "v0", "c80")
DESC_CELLS = ((10, "eq", "v0", "c80"), (20, "eq", "v0", "c80")) + tuple(
    (w, "eq", "mcap", "c80") for w in WIDTHS
)
BASE_CAP = 0.8  # 现行做多期总仓位上限
RAMP_CAPS = {1: 0.4, 2: 0.6}  # 3 日爬坡：翻多第 1 / 2 个交易日上限，第 3 个起 BASE_CAP
MAX_POS = 0.20  # 单票上限（MASTER_WORKFLOW 单票 20%）
RISK_PCT = 0.01  # 固定风险：止损打掉 1% 权益
RISK_FLOOR = 0.02  # 同 backtest_factors._R_RISK_FLOOR
TAIL_RET = 0.20  # 右尾 = 单笔 ≥+20%
N_SEEDS = 20
N_SEEDS_RANDOM = 200
C1_MIN_TAKEN = 100  # 预注册修订 4：300 → 100（同 plan_rules_replay.MIN_N_TAKEN；宽度 5 在挖掘 B 只能选中约 200 笔）
C2_DD_SLACK = 0.05
C2_YEAR_FRAC_A = 2 / 3
C2_YEAR_FRAC_B = kit.YEAR_AGREE_FRAC
C3_TAIL_GUARD = 0.8
C4_MIN_POOL = 50
MAX_CANDIDATES = 3
FULL_YEAR_DAYS = 200  # 一年交易日 ≥200 才算完整年
#: 回归哨兵 monkeypatch 点：True = 平分键不随种子变（随机排序池退化成一个值）——零假设世界里校准必须失败；生产恒 False
TIE_UNSEEDED = False


def cell_key(cell: tuple) -> str:
    w, s, o, t = cell
    return f"w{w}_{s}_{o}_{t}"


GRID = tuple(
    (w, s, o, t) for w in WIDTHS for s in SIZINGS for o in ORDERS for t in TIERS
)


# ---------------------------------------------------------------------------
# 窗口预处理
# ---------------------------------------------------------------------------


def prepare_window(
    trades: list[dict[str, Any]],
    closes: dict[str, dict[str, float]],
    regime: dict[str, str],
    span: tuple[str, str],
    mcap: Optional[dict[str, dict[str, float]]] = None,
) -> dict[str, Any]:
    """交易集 + 逐票收盘 → 模拟用结构：交易日历、做多段内天数、逐日候选下标、候选池右尾比例。"""
    s, e = span
    cal = sorted({d for c in closes.values() for d in c if s <= d <= e})
    age: dict[str, int] = {}
    run = 0
    for d in cal:
        run = run + 1 if regime.get(d) == "做多" else 0
        age[d] = run
    ok = []
    for t in trades:
        rf = t.get("risk_frac")
        if not (t.get("entry_date") and t.get("exit_date")):
            continue
        if not (isinstance(rf, (int, float)) and rf == rf and rf >= 0):
            continue
        if not (s <= t["entry_date"] <= e):
            continue
        if closes.get(t["code"], {}).get(t["entry_date"]) is None:
            continue
        mc = (mcap or {}).get(t["code"], {}).get(t["entry_date"])
        ok.append({**t, "mcap": mc})
    by_day: dict[str, list[int]] = {}
    for i, t in enumerate(ok):
        by_day.setdefault(t["entry_date"], []).append(i)
    n_tail = sum(t["ret"] >= TAIL_RET for t in ok)
    n_long_seg = sum(1 for d in cal if age[d] == 1)
    return {
        "span": span,
        "trades": ok,
        "closes": closes,
        "cal": cal,
        "age": age,
        "by_day": by_day,
        "pool_tail_share": n_tail / len(ok) if ok else None,
        "n_long_segments": n_long_seg,
        "cands_by_flip_day": {
            k: _mean([len(by_day.get(d, [])) for d in cal if age[d] == k])
            for k in (1, 2, 3)
        },
    }


def _mean(xs: list[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def tie_keys(trades: list[dict[str, Any]], seed: int) -> list[int]:
    """平分键（``backtest_factors._tie_key`` 同式：blake2b(seed|entry_date|code)，与输入顺序无关）。"""
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    sd = 0 if TIE_UNSEEDED else seed
    return [bt._tie_key(t, sd) for t in trades]


def _cap_of(tier: str, age_d: int) -> float:
    if tier == "c100":
        return 1.0
    if tier == "ramp":
        return RAMP_CAPS.get(age_d, BASE_CAP)
    return BASE_CAP


def _order_key(order: str, t: dict[str, Any], k: int) -> tuple:
    if order == "v0":
        sc = t.get("score")
        if isinstance(sc, (int, float)) and sc == sc:
            return (0, -float(sc), k)
        return (1, 0.0, k)
    if order == "mcap":
        mc = t.get("mcap")
        if isinstance(mc, (int, float)) and mc == mc:
            return (0, float(mc), k)
        return (1, 0.0, k)
    return (0, 0.0, k)


# ---------------------------------------------------------------------------
# 盯市组合模拟
# ---------------------------------------------------------------------------


def simulate(win: dict[str, Any], cell: tuple, keys: list[int]) -> dict[str, Any]:
    """一格一种子的盯市资金曲线：当日先平后开（收盘），仓位上限 = 持仓市值 ÷ 盯市权益。"""
    width, sizing, order, tier = cell
    trades, closes, cal, age = win["trades"], win["closes"], win["cal"], win["age"]
    full_cap = 1.0 if tier == "c100" else BASE_CAP
    eq_frac = min(full_cap / width, MAX_POS)
    reach_line = BASE_CAP - 0.5 * min(BASE_CAP / width, MAX_POS)
    real = 1.0  # 已实现权益（现金 + 持仓成本）
    pos: list[list[Any]] = []  # [code, alloc, px0, exit_date, ret, last_close]
    peak = mtm = 1.0
    maxdd = 0.0
    real_peak, maxdd_r = 1.0, 0.0
    dd_len = max_dd_len = 0
    curve: list[float] = []
    taken: list[float] = []
    expo_all: list[float] = []
    flip: dict[int, list[float]] = {1: [], 2: [], 3: []}
    reach: list[bool] = []
    for d in cal:
        keep = []
        for p in pos:
            if p[3] <= d:
                real += p[1] * p[4]
                real_peak = max(real_peak, real)
                maxdd_r = max(maxdd_r, (real_peak - real) / real_peak)
            else:
                keep.append(p)
        pos = keep
        mv = 0.0
        basis = 0.0
        for p in pos:
            c = closes.get(p[0], {}).get(d)
            if c:
                p[5] = c
            mv += p[1] * p[5] / p[2]
            basis += p[1]
        mtm = real + mv - basis
        a = age.get(d, 0)
        cap = _cap_of(tier, a)
        held = {p[0] for p in pos}
        cands = [i for i in win["by_day"].get(d, []) if trades[i]["code"] not in held]
        cands.sort(key=lambda i: _order_key(order, trades[i], keys[i]))
        opened = 0
        for i in cands:
            if opened >= width or len(pos) >= width:
                break
            t = trades[i]
            if sizing == "eq":
                frac = eq_frac
            else:
                frac = min(RISK_PCT / max(float(t["risk_frac"]), RISK_FLOOR), MAX_POS)
            alloc = frac * mtm
            if alloc <= 0 or mv + alloc > cap * mtm + 1e-12:
                continue
            px0 = closes[t["code"]][d]
            pos.append([t["code"], alloc, px0, t["exit_date"], float(t["ret"]), px0])
            mv += alloc
            opened += 1
            taken.append(float(t["ret"]))
        expo = mv / mtm if mtm > 0 else 0.0
        expo_all.append(expo)
        if a in flip:
            flip[a].append(expo)
        if a == 3:
            reach.append(expo >= reach_line - 1e-9)
        if mtm >= peak:
            peak, dd_len = mtm, 0
        else:
            dd_len += 1
            max_dd_len = max(max_dd_len, dd_len)
        maxdd = max(maxdd, (peak - mtm) / peak if peak > 0 else 0.0)
        curve.append(mtm)
    for p in pos:
        real += p[1] * p[4]
    final = real
    years = max((_days_between(cal[0], cal[-1]) if cal else 0) / 365.25, 1e-9)
    cagr = final ** (1 / years) - 1 if final > 0 else -1.0
    yearly: dict[str, float] = {}
    last = 1.0
    ends: dict[str, float] = {}
    for d, v in zip(cal, curve):
        ends[d[:4]] = v
    for y in sorted(ends):
        yearly[y] = ends[y] / last - 1 if last > 0 else float("nan")
        last = ends[y]
    n_tail = sum(r >= TAIL_RET for r in taken)
    pool_tail = win.get("pool_tail_share")
    return {
        "cagr": cagr,
        "maxdd": maxdd,
        "calmar": cagr / maxdd if maxdd > 0 else float("nan"),
        "maxdd_realized": maxdd_r,
        "max_dd_days": max_dd_len,
        "n_taken": len(taken),
        "win_rate": sum(r > 0 for r in taken) / len(taken) if taken else float("nan"),
        "expectancy": sum(taken) / len(taken) if taken else float("nan"),
        "tail_enrich": (n_tail / len(taken)) / pool_tail
        if taken and pool_tail
        else float("nan"),
        "avg_exposure": _mean(expo_all) if expo_all else float("nan"),
        "flip_expo": {k: _mean(v) for k, v in flip.items()},
        "reach80_day3": _mean([float(x) for x in reach]),
        "yearly": yearly,
    }


def _days_between(a: str, b: str) -> int:
    import datetime as _dt  # noqa: PLC0415

    return (_dt.date.fromisoformat(b) - _dt.date.fromisoformat(a)).days


def _seed_runs(
    win: dict[str, Any], cells: list[tuple], seed: int
) -> dict[str, dict[str, Any]]:
    keys = tie_keys(win["trades"], seed)
    return {cell_key(c): simulate(win, c, keys) for c in cells}


_SW: dict[str, Any] = {}


def _sw_init(win: dict[str, Any]) -> None:
    _SW["win"] = win


def _sw_task(job: tuple[list[tuple], int]) -> tuple[int, dict[str, dict[str, Any]]]:
    cells, seed = job
    return seed, _seed_runs(_SW["win"], cells, seed)


def run_cells(
    win: dict[str, Any],
    n_seeds: int,
    n_seeds_random: int,
    *,
    cells: Optional[list[tuple]] = None,
    procs: int = 0,
) -> dict[str, list[dict[str, Any]]]:
    """各格逐种子运行：V0 / 小市值排序格跑 ``n_seeds`` 个种子，随机排序格跑 ``n_seeds_random`` 个（同时作 C4 池）。"""
    cells = list(cells if cells is not None else (*GRID, *DESC_CELLS))
    top = max(n_seeds, n_seeds_random)
    jobs = []
    for sd in range(top):
        cs = [c for c in cells if sd < (n_seeds_random if c[2] == "rnd" else n_seeds)]
        if cs:
            jobs.append((cs, sd))
    out: dict[str, list[dict[str, Any]]] = {cell_key(c): [] for c in cells}
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(procs, initializer=_sw_init, initargs=(win,)) as ex:
            res = sorted(ex.map(_sw_task, jobs, chunksize=2), key=lambda x: x[0])
    else:
        res = [(sd, _seed_runs(win, cs, sd)) for cs, sd in jobs]
    for _sd, r in res:
        for k, v in r.items():
            out[k].append(v)
    return out


# ---------------------------------------------------------------------------
# 聚合与判据
# ---------------------------------------------------------------------------


def _fin(xs: list[Any]) -> list[float]:
    return [float(x) for x in xs if isinstance(x, (int, float)) and x == x]


def _p50(xs: list[Any]) -> Optional[float]:
    v = _fin(xs)
    return st.median(v) if v else None


def aggregate(runs: list[dict[str, Any]]) -> dict[str, Any]:
    cal_v = _fin([r["calmar"] for r in runs])
    years = sorted({y for r in runs for y in r["yearly"]})
    return {
        "n_seeds": len(runs),
        "calmar": {"min": min(cal_v), "p50": st.median(cal_v), "max": max(cal_v)}
        if cal_v
        else None,
        "calmar_seeds": cal_v,
        **{
            k: _p50([r[k] for r in runs])
            for k in (
                "cagr",
                "maxdd",
                "maxdd_realized",
                "max_dd_days",
                "n_taken",
                "win_rate",
                "expectancy",
                "tail_enrich",
                "avg_exposure",
                "reach80_day3",
            )
        },
        "flip_expo": {k: _p50([r["flip_expo"][k] for r in runs]) for k in (1, 2, 3)},
        "yearly": {y: _p50([r["yearly"].get(y) for r in runs]) for y in years},
    }


def full_years(win: dict[str, Any]) -> list[str]:
    cnt: dict[str, int] = {}
    for d in win["cal"]:
        cnt[d[:4]] = cnt.get(d[:4], 0) + 1
    return sorted(y for y, n in cnt.items() if n >= FULL_YEAR_DAYS)


def _gt(a: Optional[float], b: Optional[float]) -> bool:
    return a is not None and b is not None and a > b


def ordering_state(
    agg: dict[str, dict[str, dict[str, Any]]], c: tuple, m: int
) -> dict[str, Any]:
    """C4（排序维度）：V0 排序格的主量须在两窗都高于同结构随机排序格种子池的 ``batch_threshold(pool, m)``。"""
    k = cell_key(c)
    twin = cell_key((c[0], c[1], "rnd", c[3]))
    per: dict[str, dict[str, Any]] = {}
    for s in SEGS:
        cc = agg[s][k].get("calmar")
        val = cc["p50"] if cc else None
        pool = agg[s][twin]["calmar_seeds"]
        thr = kit.batch_threshold(pool, m) if pool else None
        per[s] = {
            "calmar": val,
            "threshold": thr,
            "pool_n": len(pool),
            "pool_p50": st.median(pool) if pool else None,
            "pass": _gt(val, thr),
        }
    if any(v["pool_n"] == 0 for v in per.values()):
        state = "indeterminate"
    elif any(v["pool_n"] < C4_MIN_POOL for v in per.values()):
        state = "provisional"
    else:
        state = (
            "confirmed_pass"
            if all(v["pass"] for v in per.values())
            else "confirmed_fail"
        )
    return {"state": state, "m": m, "windows": per}


def judge(
    agg: dict[str, dict[str, dict[str, Any]]],
    fy: dict[str, list[str]],
) -> dict[str, Any]:
    """``agg[seg][cell_key]`` → 每格 C1~C4 与四态结局、候选（≤3）。"""
    ref = cell_key(REF)

    def cal(seg: str, k: str) -> Optional[float]:
        c = agg[seg][k].get("calmar")
        return c["p50"] if c else None

    b_full = set(fy["mining_b"])
    b_years = [str(y) for y in kit.RECENT_YEARS]
    b_ok = all(y in b_full for y in b_years)
    cells: dict[str, dict[str, Any]] = {}
    for c in GRID:
        k = cell_key(c)
        if k == ref:
            continue
        c1 = b_ok and all((agg[s][k].get("n_taken") or 0) >= C1_MIN_TAKEN for s in SEGS)
        c2_w = {}
        for s in SEGS:
            ys = fy[s] if s == "mining_a" else b_years
            yc, yr = agg[s][k]["yearly"], agg[s][ref]["yearly"]
            wins = [y for y in ys if _gt(yc.get(y), yr.get(y))]
            n_y = sum(1 for y in ys if yc.get(y) is not None and yr.get(y) is not None)
            frac_need = C2_YEAR_FRAC_A if s == "mining_a" else C2_YEAR_FRAC_B
            dd_c, dd_r = agg[s][k].get("maxdd"), agg[s][ref].get("maxdd")
            c2_w[s] = {
                "calmar": cal(s, k),
                "calmar_ref": cal(s, ref),
                "beats_ref": _gt(cal(s, k), cal(s, ref)),
                "dd_ok": dd_c is not None
                and dd_r is not None
                and dd_c <= dd_r + C2_DD_SLACK,
                "year_wins": len(wins),
                "n_years": n_y,
                "years_ok": n_y > 0 and len(wins) / n_y >= frac_need - 1e-12,
            }
        c2 = all(v["beats_ref"] and v["dd_ok"] and v["years_ok"] for v in c2_w.values())
        i = WIDTHS.index(c[0])
        nbrs = [
            cell_key((WIDTHS[j], *c[1:]))
            for j in (i - 1, i + 1)
            if 0 <= j < len(WIDTHS)
        ]
        nbr_ok = any(
            all(_gt(cal(s, n), cal(s, ref)) for s in SEGS) for n in nbrs if n != ref
        )
        tail = {
            s: (agg[s][k].get("tail_enrich"), agg[s][ref].get("tail_enrich"))
            for s in SEGS
        }
        tail_ok = all(
            a is not None and b is not None and a >= C3_TAIL_GUARD * b
            for a, b in tail.values()
        )
        cells[k] = {
            "cell": list(c),
            "C1": {"ok": c1, "b_years_full": b_ok, "min_taken": C1_MIN_TAKEN},
            "C2": {"ok": c2, "windows": c2_w},
            "C3": {
                "ok": nbr_ok and tail_ok,
                "neighbors": nbrs,
                "neighbor_ok": nbr_ok,
                "tail_enrich": tail,
                "tail_ok": tail_ok,
            },
        }
    m = max(
        1, sum(1 for k, v in cells.items() if v["C2"]["ok"] and v["cell"][2] == "v0")
    )
    ordering = {}
    for c in GRID:
        if c[2] != "v0":
            continue
        k = cell_key(c)
        ordering[k] = ordering_state(agg, c, m)
        if k in cells:
            cells[k]["C4"] = {"applicable": True, **ordering[k]}
    for k, v in cells.items():
        if "C4" not in v:
            v["C4"] = {
                "applicable": False,
                "state": "confirmed_pass",
                "note": "结构维度无天然零假设（预注册）",
            }
        v["verdict"] = kit.verdict_four_state(
            c1_ok=v["C1"]["ok"],
            c2_ok=v["C2"]["ok"],
            c3_ok=v["C3"]["ok"],
            c4_state=v["C4"]["state"],
        )
    passing = [k for k, v in cells.items() if v["verdict"] == "candidate"]

    def margin(k: str) -> float:
        return min((cal(s, k) or 0.0) - (cal(s, ref) or 0.0) for s in SEGS)

    passing.sort(key=lambda k: (-margin(k), k))
    cands = passing[:MAX_CANDIDATES]
    states = [v["verdict"] for v in cells.values()]
    verdict = (
        "candidate"
        if cands
        else (
            "untested"
            if states and all(x == "untested" for x in states)
            else "falsified"
        )
    )
    return {
        "ref": ref,
        "cells": cells,
        "ordering_value": ordering,
        "candidates": cands,
        "n_passing": len(passing),
        "verdict": verdict,
    }


def power_block(
    agg: dict[str, dict[str, dict[str, Any]]], fy: dict[str, list[str]]
) -> dict[str, Any]:
    """逐年配对功效：各格与参照格逐年收益差的标准差与 MDE（2.8 × SE，CAGR pp）。"""
    ref = cell_key(REF)
    out: dict[str, Any] = {}
    for s in SEGS:
        ys = fy[s] if s == "mining_a" else [str(y) for y in kit.RECENT_YEARS]
        sds, mdes = [], []
        for c in GRID:
            k = cell_key(c)
            if k == ref:
                continue
            d = [
                agg[s][k]["yearly"][y] - agg[s][ref]["yearly"][y]
                for y in ys
                if agg[s][k]["yearly"].get(y) is not None
                and agg[s][ref]["yearly"].get(y) is not None
            ]
            if len(d) >= 2:
                sd = st.stdev(d)
                sds.append(sd)
                mdes.append(2.8 * sd / math.sqrt(len(d)))
        out[s] = {
            "n_years": len(ys),
            "diff_sd_pp": [round(100 * min(sds), 2), round(100 * max(sds), 2)]
            if sds
            else None,
            "mde_pp": [round(100 * min(mdes), 2), round(100 * max(mdes), 2)]
            if mdes
            else None,
        }
    return out


def cost_block(
    wins: dict[str, dict[str, Any]],
    keys: list[str],
    n_seeds: int,
    side_bps: Optional[float] = None,
) -> dict[str, Any]:
    """副成本（默认 50bp）：参照格与候选格逐笔收益平移后重跑（n_seeds 个种子），报主量与相对参照的方向是否翻。"""
    from custos.research import cost_sensitivity as cs  # noqa: PLC0415

    side = cs.DEFAULT_SIDE_BPS if side_bps is None else side_bps
    ref = cell_key(REF)
    cells = [tuple(_parse_key(k)) for k in dict.fromkeys([ref, *keys])]
    out: dict[str, Any] = {"base_bps": COST_BPS, "side_bps": side, "windows": {}}
    for s, w in wins.items():
        shifted = {**w, "trades": cs.shift_cost(w["trades"], side - COST_BPS)}
        runs = run_cells(shifted, n_seeds, n_seeds, cells=cells)
        p = {k: _p50([r["calmar"] for r in v]) for k, v in runs.items()}
        out["windows"][s] = {
            "calmar_side": p,
            "beats_ref_side": {k: _gt(p[k], p[ref]) for k in p if k != ref},
        }
    return out


def _parse_key(k: str) -> tuple:
    w, s, o, t = k.split("_")
    return (int(w[1:]), s, o, t)


# ---------------------------------------------------------------------------
# 生产路径
# ---------------------------------------------------------------------------


def _mcap_map(
    code: str, df: Any, feat_fn: Callable[[str, Any], Any]
) -> dict[str, float]:
    try:
        fr = feat_fn(code, df)
        ds = df["date"].astype(str).str[:10].tolist()
        return {
            d: float(v)
            for d, v in zip(ds, fr["mcap_float"].tolist())
            if isinstance(v, (int, float)) and v == v
        }
    except Exception:  # noqa: BLE001 — 股本缺 ⇒ 小市值描述臂该票排最后
        return {}


def _production(args: Any) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    from custos.research import plan_rules_replay as prr  # noqa: PLC0415

    mining_segs, _segments, groups, regime = prr._scan_prepare(args, None)
    feat_fn = None
    if args.with_mcap:
        from custos.research import tail_feature_study as tf  # noqa: PLC0415

        feat_fn = tf.default_feature_fn()  # 股本 / PIT 表只建一次（R48 同源）
    wins: dict[str, dict[str, Any]] = {}
    for (name, s, e), g in zip(mining_segs, groups):
        trades = prr._replay_width(
            [g], prr._no_stop, prr.LIVE_PARAMS, regime, args.cost_bps, None
        )[0]
        closes: dict[str, dict[str, float]] = {}
        mcap: dict[str, dict[str, float]] = {}
        traded = {t["code"] for t in trades}
        for code, pack in g["per_code"].items():
            df = pack["df"]
            ds = df["date"].astype(str).str[:10].tolist()
            closes[code] = dict(zip(ds, df["close"].astype(float).tolist()))
            if feat_fn is not None and code in traded:
                mcap[code] = _mcap_map(code, df, feat_fn)
        wins[name] = {"span": (s, e), "trades": trades, "closes": closes, "mcap": mcap}
        print(f"[R56] {name} 交易 {len(trades)} 笔 / {len(closes)} 票", file=sys.stderr)
    return wins, regime


def _replay_session(fn: Any) -> Any:
    """逐笔重放备忘会话（``factor_exit_study.replay_session``，与 R47 同目录复用）。"""
    import functools  # noqa: PLC0415

    @functools.wraps(fn)
    def wrapper(*a: Any, **kw: Any) -> Any:
        from custos.research import factor_exit_study as _fes  # noqa: PLC0415

        return _fes.replay_session(fn)(*a, **kw)

    return wrapper


@_replay_session
def run_study(
    args: Any,
    *,
    data_fn: Optional[
        Callable[[Any], tuple[dict[str, dict[str, Any]], dict[str, str]]]
    ] = None,
) -> dict[str, Any]:
    from custos.research import provenance as pv  # noqa: PLC0415

    for nm, (s, e) in SEGS.items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"portfolio_layer_study 窗口校验失败 {nm}: {bad}")
    raw, regime = (data_fn or _production)(args)
    wins = {
        s: prepare_window(
            raw.get(s, {}).get("trades", []),
            raw.get(s, {}).get("closes", {}),
            regime,
            SEGS[s],
            raw.get(s, {}).get("mcap"),
        )
        for s in SEGS
    }
    if not any(w["trades"] for w in wins.values()):
        raise RuntimeError("空结果护栏：两挖掘段 0 笔候选交易——不落盘")
    procs = int(getattr(args, "sim_procs", 0) or 0)
    agg: dict[str, dict[str, dict[str, Any]]] = {}
    for s, w in wins.items():
        t0 = time.time()
        runs = run_cells(w, args.n_seeds, args.n_seeds_random, procs=procs)
        agg[s] = {k: aggregate(v) for k, v in runs.items() if v}
        print(
            f"[TIME] sim {s} {time.time() - t0:.0f}s（{len(agg[s])} 格，{len(w['trades'])} 笔候选）",
            file=sys.stderr,
        )
    fy = {s: full_years(w) for s, w in wins.items()}
    res = judge(agg, fy)
    desc_keys = [cell_key(c) for c in DESC_CELLS]
    last = max(
        (t["entry_date"] for w in wins.values() for t in w["trades"]), default=None
    )

    def slim(a: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in a.items() if k != "calmar_seeds"}

    return {
        "unit": "R56",
        "kind": "r56",
        "tag": args.tag,
        "criteria_version": CRITERIA_VERSION,
        "ref": res["ref"],
        "windows": {
            s: {
                "span": list(w["span"]),
                "n_trades": len(w["trades"]),
                "n_days": len(w["cal"]),
                "n_long_segments": w["n_long_segments"],
                "full_years": fy[s],
                "pool_tail_share": w["pool_tail_share"],
                "cands_by_flip_day": w["cands_by_flip_day"],
            }
            for s, w in wins.items()
        },
        "grid": {k: {s: slim(agg[s][k]) for s in SEGS} for k in map(cell_key, GRID)},
        "desc": {
            k: {s: slim(agg[s][k]) for s in SEGS if k in agg[s]} for k in desc_keys
        },
        "cells": res["cells"],
        "ordering_value": res["ordering_value"],
        "candidates": res["candidates"],
        "n_passing": res["n_passing"],
        "verdict": res["verdict"],
        "cost_sensitivity": cost_block(wins, res["candidates"], args.n_seeds),
        "power": power_block(agg, fy),
        "window_usage": {
            "window": "not_read",
            "k": None,
            "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记",
        },
        "provenance": pv.build(
            args,
            unit="R56",
            criteria_version=CRITERIA_VERSION,
            pre_reg_doc=RESEARCH_DIR / "R56_portfolio_layer.md",
            data_last_date=last,
        ),
    }


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="R56 B1 组合层：宽度 × 仓位方式 × 排序 × 0AMV 状态化仓位（盯市，只读挖掘 A∪B）"
    )
    ap.add_argument("--codes", default="")
    ap.add_argument("--codes-file", default="")
    ap.add_argument("--universe-local", action="store_true")
    ap.add_argument("--universe-sample", type=int, default=0)
    ap.add_argument("--universe-seed", type=int, default=0)
    ap.add_argument("--count", type=int, default=None, help="缺省按挖掘 A 起点自动推算")
    ap.add_argument("--cost-bps", type=float, default=COST_BPS)
    ap.add_argument(
        "--warm-procs",
        type=int,
        default=0,
        help="加载 + 扫描进程数（建议物理核数 − 2）",
    )
    ap.add_argument(
        "--score-workers", type=int, default=1, help="V0 打分进程数（建议物理核数 − 2）"
    )
    ap.add_argument("--load-workers", type=int, default=1)
    ap.add_argument(
        "--sim-procs", type=int, default=0, help="组合模拟按种子并行的进程数"
    )
    ap.add_argument(
        "--n-seeds",
        type=int,
        default=N_SEEDS,
        help="V0 / 小市值排序格的平分种子数（预注册 20）",
    )
    ap.add_argument(
        "--n-seeds-random",
        type=int,
        default=N_SEEDS_RANDOM,
        help="随机排序格种子数 = C4 池（预注册 200）",
    )
    ap.add_argument(
        "--no-mcap",
        dest="with_mcap",
        action="store_false",
        help="不算小市值描述臂的流通市值",
    )
    ap.add_argument("--tag", default="r56_v1")
    ap.add_argument("--out-dir", default=str(LOGS / "portfolio_layer"))
    return ap


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = _build_parser().parse_args(argv)
    args.cmdline = " ".join(
        sys.argv if argv is None else ["portfolio_layer_study", *argv]
    )
    try:
        if not inj:
            from custos.research.exit_c5_terminal import check_reach  # noqa: PLC0415

            args.count = lw.resolve_count(args.count, lw.SEG_MINING_A[0])
            check_reach(args.count, lw.SEG_MINING_A[0])
        rep = run_study(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir) / f"_portfolio_layer__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(rep, ensure_ascii=False, indent=2, default=str, allow_nan=True),
        encoding="utf-8",
    )
    print(f"[R56] verdict={rep['verdict']} candidates={rep['candidates']}")
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
