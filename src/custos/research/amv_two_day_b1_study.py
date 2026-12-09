# -*- coding: utf-8 -*-
"""R53 0AMV「连续 2 日合计 >4%」翻多 × B1 交易质量（探索单元；v0.671 工具，v0.673 改探索；预注册见
``governance/research/R53_amv_two_day_long_b1.md``）。

- 状态：0AMV 台账 confirmed 逐日增量全程重放 S0（现行）与 S1（+ 两日翻多），口径与实现复用 R51
  ``amv_regime_study.replay``。逐日分组：L（S0 做多）/ E（S0 空头 ∧ S1 做多）/ D（两者都空头）/ N（其余，含中性）。
- 交易：日 J<13（``bt.j_low_gate``）collect_all，每个信号日一笔，``plan_rules_replay.LIVE_PARAMS`` 出场，成本 25bp；
  副读数 ``LIVE_ALT_PARAMS``（−7%）与 50bp 成本。只读挖掘 A / B，K 线截到段末，进场不晚于段末隔离带。
- 读数按「状态段」整段重抽（同段交易受同一段行情驱动）：逐日汇总五项和（``criteria_kit.MARGIN_SUM_KEYS``），
  段 = 同组连续交易日；E 的区间与 E − L（不配对）用 ``criteria_kit.cluster_margin_bounds``。
- 随机对照：在同段 D 日里按 E 段长度整段随机放开（N=200、上限 10×N），报 E 的 margin 在池里的分位。
- 🔄 v0.673（owner 2026-12-09 选「改成探索单元」）：开发机功效摸底 A 段 E − L 的 MDE 约 0.2~0.3，远大于原非劣界 0.05，
  原 C1~C4 + 四态判决删除；改为只描述，按写死规则给「下一步」三档（``next_step``）：
  判断不了 = A 段 E 有交易的段 < 20 或随机池 < 50；值得验证 = A、B 两段 E − L 点估计都 > −0.05（B 段无 E 交易则只看 A）
  且 A 段 E 在随机池的分位 ≥ 0.90；其余 = 不值得。「值得验证」只说明值得另立验证单元，不是晋级判决。

快照模式没有逐日 0AMV 读数（只有重放好的 S0）⇒ 拒跑（S1 只能在生产机重放）。

v0.672（review 修订，跑数前，判据不变）：
- 0AMV 台账与上证日历在重放**之前**物理截到挖掘 B 终点（``DATA_END``），run_study 对注入的日历同样做 holdout 校验——
  as-of 查询本身不读未来，但「holdout 不读」要靠截断保证，不靠查询方式；
- 「中性」日（台账首个越线前）单列 N 组，不进 D、不进 C4 随机池（预注册 C4 = 随机放开 S0 **空头**日）；E 要求 S0 为空头；
- ``--count`` 缺省走 ``load_window.resolve_count``；
- rdd 门（``strategy_grid.rdd_gate_ok``）**不适用**：它是组合层 ret_over_dd 对事先固定参照档的相对门，服务参数网格选格；
  本单元无网格、无组合层读数，只有 S1 对 S0 的单一分组比较（同 R51 / R52 不接 rdd）。
"""

from __future__ import annotations

import argparse
import bisect
import json
import random
import sys
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from custos.core.paths import LOGS, RESEARCH_DIR
from custos.research import criteria_kit as kit
from custos.research import load_window as lw

CRITERIA_VERSION = "v0.673"
COST_BPS = 25.0
SIDE_BPS = 50.0
N_RANDOM = 200
MIN_POOL = 50  # 随机池过少 ⇒ 下一步「判断不了」
PCTL_WORTH = 0.90  # A 段 E 在随机池的分位门（下一步「值得验证」）
N_BOOT = 2000
MIN_SEGS = 20
NONINF = 0.05  # 「差不多」界：E − L 点估计 > −0.05（v0.673 只用于下一步规则，不作判据）
BIG_PCT = 20.0
LONG = "做多"
SEGS = {"mining_a": lw.SEG_MINING_A, "mining_b": lw.SEG_MINING_B}
#: 逐票汇总 / 窗口取日用的段区间表：挖掘两段 + 判定段（v0.677，R54 `amv_two_day_judgment_study` 复用；本工具只遍历 SEGS）
SPANS = {**SEGS, "judgment": lw.SEG_JUDGMENT}
GROUPS = ("L", "E", "D", "N")
SHORT = "空头"
DATA_END = lw.SEG_MINING_B[1]  # 台账 / 日历物理截止（holdout 起点前一日）

#: 逐日汇总列：主读数五项 + 大单 / 止损 / 持有和；副成本五项；副出场（−7%）五项
COLS = (
    "n", "nw", "nl", "sw", "sl", "n_big", "n_stop", "s_hold",
    "c_n", "c_nw", "c_nl", "c_sw", "c_sl",
    "a_n", "a_nw", "a_nl", "a_sw", "a_sl",
)  # fmt: skip
_IX = {k: i for i, k in enumerate(COLS)}
_BASE = [_IX[k] for k in kit.MARGIN_SUM_KEYS]
_SIDE = [_IX["c_" + k] for k in kit.MARGIN_SUM_KEYS]
_ALT = [_IX["a_" + k] for k in kit.MARGIN_SUM_KEYS]


# ---------------------------------------------------------------------------
# 状态序列与分组
# ---------------------------------------------------------------------------


def state_maps(
    records: list[dict[str, Any]], calendar: list[str]
) -> tuple[Callable[[str], str], Callable[[str], str]]:
    """台账记录 ⇒ (S0, S1) 的 as-of 查询函数（最近 ≤ 当日的记录状态；之前 ⇒ 中性）。"""
    from custos.research import amv_regime_study as ars  # noqa: PLC0415

    def asof(rows: list[dict[str, Any]]) -> Callable[[str], str]:
        ds = [r["date"] for r in rows]
        st = [r["state"] for r in rows]

        def f(d: str) -> str:
            k = bisect.bisect_right(ds, d) - 1
            return st[k] if k >= 0 else "中性"

        return f

    return asof(ars.replay(records, "S0", calendar)), asof(
        ars.replay(records, "S1", calendar)
    )


def day_groups(
    days: list[str], s0: Callable[[str], str], s1: Callable[[str], str]
) -> tuple[dict[str, str], dict[str, int], int]:
    """逐交易日分组与段号（同组连续交易日 = 一段）；返回 (组, 段号, S0 做多而 S1 不是的天数)。

    L = S0 做多；E = S0 空头 ∧ S1 做多；D = S0 空头 ∧ S1 空头；N = 其余（含中性，v0.672 单列，不进 D 与 C4 随机池）。"""
    grp: dict[str, str] = {}
    seg: dict[str, int] = {}
    bad = 0
    sid, prev = -1, None
    for d in days:
        x0, x1 = s0(d), s1(d)
        a, b = x0 == LONG, x1 == LONG
        if a:
            g = "L"
        elif x0 == SHORT:
            g = "E" if b else ("D" if x1 == SHORT else "N")
        else:
            g = "N"
        bad += int(a and not b)
        if g != prev:
            sid += 1
            prev = g
        grp[d], seg[d] = g, sid
    return grp, seg, bad


def window_days(calendar: list[str], seg: str) -> list[str]:
    s, e = SPANS[seg]
    end = min(e, lw.entry_deadline(e))
    return [d for d in calendar if s <= d <= end]


# ---------------------------------------------------------------------------
# 逐票：信号 + 现行出场 ⇒ 逐日汇总
# ---------------------------------------------------------------------------


def _trades(code: str, d: Any, params: dict[str, Any]) -> list[dict[str, Any]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    return bt.evaluate_trades(
        {code: d},
        scorer=bt.SCORERS["baseline"],
        entry_gate=bt.j_low_gate,
        amv_regime=None,  # 全部 J<13 信号日，按状态分组在汇总时做
        cost_bps=COST_BPS,
        collect_all=True,
        **params,
    )


def code_day_stats(code: str, df: Any, seg: str) -> dict[str, Any]:
    """单票单段：每个进场日的汇总行（``COLS``）+ 段末未平剔除数。K 线截到段末，进场日 ∈ [段首, 隔离带]。"""
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import plan_rules_replay as prr  # noqa: PLC0415

    s, e = SPANS[seg]
    deadline = lw.entry_deadline(e)
    ds = df["date"].astype(str).str[:10].tolist()
    inseg = [k for k, x in enumerate(ds) if x <= e]
    out: dict[str, Any] = {"days": {}, "n_open_end": 0}
    if not inseg:
        return out
    d = df.iloc[: inseg[-1] + 1].reset_index(drop=True)
    alt = {
        (str(t["entry_date"])[:10]): t
        for t in _trades(code, d, prr.LIVE_ALT_PARAMS)
        if not bt.is_unrealized_reason(t.get("reason"))
    }
    for t in _trades(code, d, prr.LIVE_PARAMS):
        day = str(t["entry_date"])[:10]
        if not (s <= day <= deadline):
            continue
        if bt.is_unrealized_reason(t.get("reason")):
            out["n_open_end"] += 1
            continue
        r = float(t["ret"]) * 100  # 已扣 25bp
        row = out["days"].setdefault(day, [0.0] * len(COLS))
        for off, v in ((0, r), (8, r - (SIDE_BPS - COST_BPS) / 100)):
            row[off] += 1
            if v > 0:
                row[off + 1] += 1
                row[off + 3] += v
            elif v < 0:
                row[off + 2] += 1
                row[off + 4] -= v
        row[_IX["n_big"]] += float(r >= BIG_PCT)
        row[_IX["n_stop"]] += float("stop" in str(t.get("reason")))
        row[_IX["s_hold"]] += float(t.get("holding") or 0)
        ta = alt.get(day)
        if ta is not None:
            ra = float(ta["ret"]) * 100
            row[_IX["a_n"]] += 1
            if ra > 0:
                row[_IX["a_nw"]] += 1
                row[_IX["a_sw"]] += ra
            elif ra < 0:
                row[_IX["a_nl"]] += 1
                row[_IX["a_sl"]] -= ra
    return out


def merge_day_stats(parts: list[dict[str, Any]]) -> dict[str, Any]:
    days: dict[str, np.ndarray] = {}
    n_oe = 0
    for p in parts:
        n_oe += int(p.get("n_open_end", 0))
        for d, row in p["days"].items():
            if d in days:
                days[d] += np.asarray(row, float)
            else:
                days[d] = np.asarray(row, float)
    return {"days": days, "n_open_end": n_oe}


# ---------------------------------------------------------------------------
# 读数与判据
# ---------------------------------------------------------------------------


def _seg_sums(
    days: list[str],
    stats: dict[str, np.ndarray],
    grp: dict[str, str],
    seg: dict[str, int],
    g: str,
) -> dict[int, np.ndarray]:
    """组 g 的逐段汇总（只含有交易的段）。"""
    out: dict[int, np.ndarray] = {}
    for d in days:
        if grp[d] != g or d not in stats:
            continue
        sid = seg[d]
        out[sid] = out[sid] + stats[d] if sid in out else stats[d].copy()
    return out


def _total(sums: dict[int, np.ndarray]) -> np.ndarray:
    tot = np.zeros(len(COLS))
    for v in sums.values():
        tot = tot + v
    return tot


def _m(x: np.ndarray, cols: list[int]) -> Optional[float]:
    v = float(kit.margin_of_sums(*(x[c] for c in cols)))
    return v if v == v else None


def group_reading(
    sums: dict[int, np.ndarray], n_days: int, n_segs_all: int
) -> dict[str, Any]:
    tot = _total(sums)
    n = float(tot[_IX["n"]])
    return {
        "n_days": n_days,
        "n_segments": n_segs_all,
        "n_segments_traded": len(sums),
        "n_trades": int(n),
        "margin": _m(tot, _BASE) if n else None,
        "margin_side_cost": _m(tot, _SIDE) if n else None,
        "margin_alt_exit": _m(tot, _ALT) if tot[_IX["a_n"]] else None,
        "win_rate": round(tot[_IX["nw"]] / n, 4) if n else None,
        "mean_ret": round((tot[_IX["sw"]] - tot[_IX["sl"]]) / n, 3) if n else None,
        "payoff": (
            round(
                (tot[_IX["sw"]] / tot[_IX["nw"]]) / (tot[_IX["sl"]] / tot[_IX["nl"]]), 3
            )
            if tot[_IX["nw"]] and tot[_IX["nl"]] and tot[_IX["sl"]]
            else None
        ),
        "p_big": round(tot[_IX["n_big"]] / n, 4) if n else None,
        "stop_share": round(tot[_IX["n_stop"]] / n, 4) if n else None,
        "mean_holding": round(tot[_IX["s_hold"]] / n, 2) if n else None,
    }


def _bounds(
    a: dict[int, np.ndarray],
    b: Optional[dict[int, np.ndarray]],
    cols: list[int],
    seed: int,
    n_boot: int,
) -> dict[str, Any]:
    sa = [v[cols] for v in a.values()]
    sb = None if b is None else [v[cols] for v in b.values()]
    return kit.cluster_margin_bounds(sa, sb, seed=seed, n_boot=n_boot)


def _runs(days: list[str], grp: dict[str, str], g: Any) -> list[list[str]]:
    """组 ``g``（单个组名，或组名元组 = 合并成一组）的连续交易日段。"""
    gs = (g,) if isinstance(g, str) else tuple(g)
    out: list[list[str]] = []
    cur: list[str] = []
    for d in days:
        if grp[d] in gs:
            cur.append(d)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def random_arm(
    days: list[str],
    stats: dict[str, np.ndarray],
    grp: dict[str, str],
    rng: random.Random,
) -> Optional[dict[str, Any]]:
    """C4 一条随机臂：按 E 段长度（随机顺序）在 D 段里整段放开同样多的天数，块不重叠；放不下 ⇒ None。

    ⚠️ v0.677 发现：零假设下这个池**偏松**——放开的块是已实现 D 日的子集，而 E 是另一批日子，池漏了 D 自身的抽样误差，
    块还会跨段平均掉段级差异（R54 合成世界：E 在池里排 95% 以上的比例 14%，名义 5%）。R53 只作描述，读数不改；
    R54 改用整段置换（``amv_two_day_judgment_study.permutation_pool``，同世界 6%）。"""
    lens = [len(r) for r in _runs(days, grp, "E")]
    d_runs = _runs(days, grp, "D")
    if not lens or not d_runs:
        return None
    rng.shuffle(lens)
    taken: list[set[int]] = [set() for _ in d_runs]
    blocks: list[list[str]] = []
    for ln in lens:
        fits = [k for k, r in enumerate(d_runs) if len(r) >= ln]
        placed = False
        for _try in range(50):
            if not fits:
                break
            k = rng.choice(fits)
            st = rng.randint(0, len(d_runs[k]) - ln)
            span = set(range(st, st + ln))
            if span & taken[k]:
                continue
            taken[k] |= span
            blocks.append(d_runs[k][st : st + ln])
            placed = True
            break
        if not placed:
            return None
    seg_sums = [
        sum((stats[d] for d in b if d in stats), np.zeros(len(COLS))) for b in blocks
    ]
    traded = [x for x in seg_sums if x[_IX["n"]] > 0]
    tot = sum(traded, np.zeros(len(COLS)))
    return {
        "n_segments_traded": len(traded),
        "margin": _m(tot, _BASE) if tot[_IX["n"]] else None,
        "blocks": blocks,  # 放开的交易日块（审计用：只应来自 D 组）
    }


def random_pool(
    days: list[str],
    stats: dict[str, np.ndarray],
    grp: dict[str, str],
    n: int,
    seed: int,
) -> dict[str, Any]:
    rng = random.Random(seed)

    def evaluate(_i: int) -> Optional[float]:
        r = random_arm(days, stats, grp, rng)
        if (
            r is None or r["margin"] is None
        ):  # v0.673：放开的块与 E 段等长等数，不再另设段数门
            return None
        return float(r["margin"])

    return kit.assemble_c4_pool(n, evaluate, cap_factor=10)


def _per_year(days, stats, grp, seg, seed, n_boot) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for y in sorted({d[:4] for d in days}):
        dy = [d for d in days if d[:4] == y]
        e = _seg_sums(dy, stats, grp, seg, "E")
        lsum = _seg_sums(dy, stats, grp, seg, "L")
        ge = group_reading(
            e,
            sum(grp[d] == "E" for d in dy),
            len({seg[d] for d in dy if grp[d] == "E"}),
        )
        out[y] = {
            "E_days": ge["n_days"],
            "E_segments": ge["n_segments"],
            "E_trades": ge["n_trades"],
            "E_margin": ge["margin"],
            "L_margin": group_reading(lsum, 0, 0)["margin"],
            "E_minus_L": _bounds(e, lsum, _BASE, seed + int(y), n_boot)["point"]
            if e and lsum
            else None,
        }
    return out


def _power(
    e: dict[int, np.ndarray], b_e: dict[str, Any], b_el: dict[str, Any]
) -> dict[str, Any]:
    """功效：MDE = 2.8 × 段簇重抽 SE（实测，含段级行情与盈亏比噪声）；``power_mde`` 公式情景只作下界
    （它只算胜率噪声；开发机摸底 SE 随票数不降，段级行情主导）。判读前先看 ``mde_E_minus_L`` 是否 ≤ 非劣界。"""
    from custos.research import power_mde as pm  # noqa: PLC0415

    tot = _total(e)
    n, k = int(tot[_IX["n"]]), len(e)
    wr = tot[_IX["nw"]] / n if n else None
    out: dict[str, Any] = {
        "n_trades": n,
        "n_segments": k,
        "wr": None if wr is None else round(float(wr), 4),
        "se_E": b_e.get("se"),
        "se_E_minus_L": b_el.get("se"),
        "mde_E": None if b_e.get("se") is None else round(pm.MDE_K * b_e["se"], 4),
        "mde_E_minus_L": None
        if b_el.get("se") is None
        else round(pm.MDE_K * b_el["se"], 4),
        "close_margin": NONINF,
    }
    if n and wr is not None and 0 < wr < 1 and k:
        m = n / k
        out["mde_formula_lower_bound"] = {
            str(icc): round(pm.mde(float(wr), n, 0.0, 1 + (m - 1) * icc), 4)
            for icc in (0.0, 0.02, 0.05)
        }
    return out


def pool_percentile(pool: list[float], x: Optional[float]) -> Optional[float]:
    """x 在池里的分位：(池中 < x 的个数 + 0.5 × 相等个数) / 池大小；空池或 x 缺 ⇒ None。"""
    vals = [v for v in pool if v is not None and v == v]
    if not vals or x is None:
        return None
    return round(
        (sum(v < x for v in vals) + 0.5 * sum(v == x for v in vals)) / len(vals), 4
    )


def next_step(windows: dict[str, Any]) -> dict[str, Any]:
    """下一步三档（v0.673 写死，描述性）：判断不了 / 值得验证 / 不值得。"""
    a, b = windows["mining_a"], windows["mining_b"]
    seg_a = a["groups"]["E"]["n_segments_traded"]
    pool_a = a["random_pool"]["pool_n"]
    pct_a = a["random_pool"]["E_percentile"]
    d_a, d_b = a["E_minus_L"]["point"], b["E_minus_L"]["point"]
    inputs = {
        "A_E_segments": seg_a,
        "A_pool_n": pool_a,
        "A_E_percentile": pct_a,
        "A_E_minus_L": d_a,
        "B_E_minus_L": d_b,
    }
    if seg_a < MIN_SEGS or pool_a < MIN_POOL or d_a is None or pct_a is None:
        val = "判断不了"
    elif d_a > -NONINF and (d_b is None or d_b > -NONINF) and pct_a >= PCTL_WORTH:
        val = "值得验证"
    else:
        val = "不值得"
    return {
        "value": val,
        "inputs": inputs,
        "rule": (
            f"判断不了 = A 段 E 有交易的段 <{MIN_SEGS} 或随机池 <{MIN_POOL}；值得验证 = A、B 两段 E − L 点估计都 >{-NONINF:g}"
            f"（B 段无 E 交易则只看 A）且 A 段 E 在随机池分位 ≥{PCTL_WORTH:g}；其余 = 不值得。只说明是否值得另立验证单元，不是晋级判决"
        ),
    }


def explore(
    calendar: list[str],
    s0: Callable[[str], str],
    s1: Callable[[str], str],
    stats_by_seg: dict[str, dict[str, Any]],
    *,
    n_random: int = N_RANDOM,
    n_boot: int = N_BOOT,
    seed: int = 0,
) -> dict[str, Any]:
    windows: dict[str, Any] = {}
    for k, w in enumerate(SEGS):
        days = window_days(calendar, w)
        grp, seg, bad = day_groups(days, s0, s1)
        stats = (stats_by_seg.get(w) or {}).get("days") or {}
        sums = {g: _seg_sums(days, stats, grp, seg, g) for g in GROUPS}
        reads = {
            g: group_reading(
                sums[g],
                sum(grp[d] == g for d in days),
                len({seg[d] for d in days if grp[d] == g}),
            )
            for g in GROUPS
        }
        b_e = _bounds(sums["E"], None, _BASE, seed + 11 * k, n_boot)
        b_el = _bounds(sums["E"], sums["L"], _BASE, seed + 13 * k, n_boot)
        b_ed = _bounds(sums["E"], sums["D"], _BASE, seed + 29 * k, n_boot)
        b_el_side = _bounds(sums["E"], sums["L"], _SIDE, seed + 17 * k, n_boot)
        b_el_alt = _bounds(sums["E"], sums["L"], _ALT, seed + 19 * k, n_boot)
        rp = random_pool(days, stats, grp, n_random, seed + 101 * k)
        pool = rp["pool"]
        qs = np.quantile(pool, [0.05, 0.5, 0.95]).round(4).tolist() if pool else None
        windows[w] = {
            "span": [days[0], days[-1]] if days else None,
            "n_open_end_dropped": int((stats_by_seg.get(w) or {}).get("n_open_end", 0)),
            "s0_long_not_s1": bad,
            "groups": reads,
            "E_margin_bounds": b_e,
            "E_minus_L": b_el,
            "E_minus_D": b_ed,
            "E_minus_L_side_cost": b_el_side,
            "E_minus_L_alt_exit": b_el_alt,
            "random_pool": {
                "pool_n": len(pool),
                "evaluated": rp["evaluated"],
                "gate_pass_rate": rp["gate_pass_rate"],
                "quantiles_p05_p50_p95": qs,
                "E_percentile": pool_percentile(pool, reads["E"]["margin"]),
            },
            "power": _power(sums["E"], b_e, b_el),
            "by_year": _per_year(
                days, stats, grp, seg, seed + 23 * k, max(200, n_boot // 5)
            ),
        }
    return {"windows": windows, "next_step": next_step(windows)}


def perfect_b1_states(
    s0: Callable[[str], str], s1: Callable[[str], str]
) -> list[dict[str, Any]]:
    """R36 完美 B1 买点日在 S0 / S1 下的状态（描述，只读状态序列）。"""
    from custos.core.paths import read_json  # noqa: PLC0415

    marks = (read_json(RESEARCH_DIR / "R36_perfect_b1_marks.json", {}) or {}).get(
        "marks"
    ) or []
    return [
        {
            "code": m["code"],
            "date": m["buy_date"],
            "S0": s0(m["buy_date"]),
            "S1": s1(m["buy_date"]),
        }
        for m in marks
    ]


# ---------------------------------------------------------------------------
# 生产路径
# ---------------------------------------------------------------------------

_W: dict[str, Any] = {}


def _w_init(count: int) -> None:
    _W["count"] = count


def _w_code(code: str) -> dict[str, dict[str, Any]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    res: dict[str, dict[str, Any]] = {}
    for seg, (s, e) in SEGS.items():
        df = bt._load_one_bars(code, _W["count"], s, e, warmup_bars=300)
        res[seg] = (
            code_day_stats(code, df, seg)
            if df is not None and len(df) >= 150
            else {"days": {}, "n_open_end": 0}
        )
    return res


def _production_regime() -> tuple[
    list[str], Callable[[str], str], Callable[[str], str]
]:
    from custos.datasource.local_tdx import local_tdx_data  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import score_return_study as srs  # noqa: PLC0415

    if bt.is_snapshot_mode():
        raise RuntimeError(
            "R53 须读 0AMV 台账逐日增量重放 S1；快照模式只有重放好的 S0 序列——请在生产机跑"
        )
    # v0.672：重放前物理截到 DATA_END（holdout 不读）——台账读接口无终点参数，读后立即截
    records = [
        r
        for r in bt._amv_ledger_records("0000-00-00", None)
        if str(r.get("date", ""))[:10] <= DATA_END
    ]
    if not records:
        raise RuntimeError("0AMV 台账读不到——不落盘")
    idx = local_tdx_data.get_ohlcv_table(srs.INDEX_CODE, count=100000)
    calendar = sorted({str(d)[:10] for d in idx["date"] if str(d)[:10] <= DATA_END})
    s0, s1 = state_maps(records, calendar)
    return calendar, s0, s1


def _production_stats(args: Any) -> dict[str, dict[str, Any]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research.exit_c5_terminal import check_reach  # noqa: PLC0415

    ns = argparse.Namespace(
        codes_file=args.codes_file,
        universe_local=args.universe_local,
        universe_sample=args.universe_sample,
        seed=args.universe_seed,
        codes=args.codes,
    )
    codes = bt._resolve_universe(ns, _build_parser())
    args.universe_meta = getattr(ns, "universe_meta", None)
    args.count = lw.resolve_count(args.count, lw.SEG_MINING_A[0])
    check_reach(args.count, lw.SEG_MINING_A[0])
    parts: dict[str, list[dict[str, Any]]] = {s: [] for s in SEGS}
    procs = int(args.warm_procs or 0)
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(
            procs, initializer=_w_init, initargs=(args.count,)
        ) as ex:
            for k, r in enumerate(ex.map(_w_code, codes, chunksize=4), 1):
                for s in SEGS:
                    parts[s].append(r[s])
                if k % 500 == 0:
                    print(f"[R53] {k}/{len(codes)}", file=sys.stderr)
    else:
        _w_init(args.count)
        for c in codes:
            r = _w_code(c)
            for s in SEGS:
                parts[s].append(r[s])
    return {s: merge_day_stats(parts[s]) for s in SEGS}


def run_study(
    args: Any,
    *,
    regime_fn: Optional[
        Callable[[], tuple[list[str], Callable[[str], str], Callable[[str], str]]]
    ] = None,
    stats_fn: Optional[Callable[[Any], dict[str, dict[str, Any]]]] = None,
) -> dict[str, Any]:
    from custos.research import provenance as pv  # noqa: PLC0415

    for nm, (s, e) in SEGS.items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"amv_two_day_b1_study 窗口校验失败 {nm}: {bad}")
    calendar, s0, s1 = (regime_fn or _production_regime)()
    bad_h = (
        lw.forward_holdout_violation(calendar[0], calendar[-1]) if calendar else None
    )
    if bad_h:
        raise RuntimeError(f"amv_two_day_b1_study 日历触及 holdout：{bad_h}")
    stats = (stats_fn or _production_stats)(args)
    if not any((stats.get(s) or {}).get("days") for s in SEGS):
        raise RuntimeError("空结果护栏：两挖掘段 0 笔 B1 交易——不落盘")
    res = explore(
        calendar,
        s0,
        s1,
        stats,
        n_random=args.n_random,
        n_boot=args.n_boot,
        seed=args.seed,
    )
    last = max(
        (d for s in SEGS for d in (stats.get(s) or {}).get("days", {})), default=None
    )
    return {
        "unit": "R53",
        "kind": "r53",
        "tag": args.tag,
        "criteria_version": CRITERIA_VERSION,
        "close_margin": NONINF,
        **res,
        "perfect_b1_states": perfect_b1_states(s0, s1),
        "window_usage": {
            "window": "not_read",
            "k": None,
            "note": "只读挖掘 A∪B——判定段只用于 0AMV 状态延续、不出读数、window_usage 不登记",
        },
        "provenance": pv.build(
            args,
            unit="R53",
            criteria_version=CRITERIA_VERSION,
            pre_reg_doc=RESEARCH_DIR / "R53_amv_two_day_long_b1.md",
            data_last_date=last,
        ),
    }


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="R53 0AMV 两日合计 >4% 翻多 × B1 交易质量（只读挖掘 A∪B；须读 0AMV 台账逐日增量，快照模式拒跑）"
    )
    ap.add_argument("--codes", default="")
    ap.add_argument("--codes-file", default="")
    ap.add_argument("--universe-local", action="store_true")
    ap.add_argument("--universe-sample", type=int, default=0)
    ap.add_argument("--universe-seed", type=int, default=0)
    ap.add_argument(
        "--count",
        type=int,
        default=None,
        help="每股加载根数（缺省 = load_window.resolve_count 按挖掘 A 起点推算）",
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
    ap.add_argument(
        "--n-boot", type=int, default=N_BOOT, help="段簇重抽次数（预注册 2000）"
    )
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tag", default="r53_v1")
    ap.add_argument("--out-dir", default=str(LOGS / "amv_two_day_b1"))
    return ap


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = _build_parser().parse_args(argv)
    args.cmdline = " ".join(
        sys.argv if argv is None else ["amv_two_day_b1_study", *argv]
    )
    try:
        rep = run_study(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir) / f"_amv_two_day_b1__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(rep, ensure_ascii=False, indent=2, default=str, allow_nan=True),
        encoding="utf-8",
    )
    print(f"[R53] 下一步：{rep['next_step']['value']}  {rep['next_step']['inputs']}")
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
