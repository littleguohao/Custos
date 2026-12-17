"""R57 B1 出场宽度按个股波动缩放（v0.689，预注册见 ``governance/research/R57_vol_scaled_exit.md``）。

同一批 B1 信号（日 J<13 ∧ 0AMV 做多，j_low gate 同口径 collect_all），信号与入场钉死现行，只改出场：

- B0 现行（``plan_rules_replay.LIVE_PARAMS``：收盘口径 −10% 止损、BBI 两日跌破清仓、双中大阳分批），成本 25bp；
- S：止损 = −10% × σᵢ / σ_med，夹在 [7%, 10%]（只收紧低波动票）；
- V1 / V2：BBI 跌破判定线下移到 BBI × (1 − kσᵢ)，k = 0.5 / 1.0（``simulate_b1_trade(bbi_exit_band=)``）；
- F1 / F2（归因对照，不当候选）：所有票下移同样幅度 kσ_med。

σᵢ = 信号日（含）前 120 根日收益率标准差（只读 ≤ 信号日）；σ_med = 两挖掘段全部有效信号 σᵢ 的中位数（只看信号，不看收益）。
实现：每个信号一次性预算「止损档 7.0~10.0（0.25 步）」与「跌破下移档 0~8%（0.25 个百分点步）」的交易结果，
各臂与 C4 随机臂只查表（同 R52）；止损 / 下移按档四舍五入（真实臂与随机臂同一离散口径）。

判据（写死，``criteria_kit`` 单源）：C1 两窗簇 ≥30；C2 两窗 Δmargin 簇稳健 95% 下界 >0；C3 挖掘 B 2022~2025 逐年稳定 ∧ ≥+20% 笔数 ≥ B0 × 0.8
∧（V1 / V2）两窗 Δ 点估计高于 F1 / F2；C4 σ 在信号间整簇打乱（``cluster_draw``，从本窗 σ 经验分布抽）200 臂 Δ 池，候选 > ``batch_threshold(pool, m=3)``。
只读挖掘 A / B，K 线截到段末，进场日不晚于段末隔离带；任一档段末未平 ⇒ 该信号所有臂同剔。
"""

from __future__ import annotations

import argparse
import json
import random
import statistics as st
import sys
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from custos.core.paths import LOGS, RESEARCH_DIR
from custos.research import criteria_kit as kit
from custos.research import load_window as lw

CRITERIA_VERSION = "v0.689"
COST_BPS = 25.0
SEGS = {"mining_a": lw.SEG_MINING_A, "mining_b": lw.SEG_MINING_B}
SIGMA_BARS = 120  # owner 2026-12-15（🔄 原拟 60）
SIGMA_DESC_BARS = 60  # 描述：与第一轮描述读数（vol60）对照
STOP_BASE = 10.0
STOP_MIN, STOP_MAX = 7.0, 10.0  # owner 2026-12-15（🔄 原拟 5~20）
STOP_STEP = 0.25
STOP_GRID = tuple(round(STOP_MIN + STOP_STEP * k, 2) for k in range(13))  # 7.00 … 10.00
BAND_STEP = 0.0025
BAND_GRID = tuple(round(BAND_STEP * k, 4) for k in range(33))  # 0 … 8%
V_K = {"V1": 0.5, "V2": 1.0}
F_K = {"F1": 0.5, "F2": 1.0}
ARMS = ("S", "V1", "V2")
CONTROLS = ("F1", "F2")
TWIN = {"V1": "F1", "V2": "F2"}
N_RANDOM = 200
C4_MIN_POOL = 50
N_BOOT = 400
TAIL_RET = 20.0  # %，≥+20% 大单
LOSS_RET = -10.0  # %，大亏
TAIL_GUARD = 0.8
#: 回归哨兵 monkeypatch 点：True = 随机臂逐信号独立抽 σ（不整簇）——成簇零假设世界里校准必须失败；生产恒 False
DRAW_PER_SIGNAL = False

REASONS: dict[str, int] = {}


def _reason_code(r: Any) -> int:
    k = str(r or "")
    if k not in REASONS:
        REASONS[k] = len(REASONS)
    return REASONS[k]


# ---------------------------------------------------------------------------
# 逐票：信号 + 各档交易结果
# ---------------------------------------------------------------------------


def code_records(
    code: str,
    df: Any,
    regime: dict[str, str],
    seg: str,
    *,
    max_hold: int = 0,
    keep_open: bool = False,
) -> list[dict[str, Any]]:
    """单票单段的信号记录：``stop[k]`` / ``band[k]`` = 对应档的净收益（%），``hold_*`` / ``why_*`` = 持有根数 / 出场原因码。

    段末剔除偏差审计（v0.696，只作描述）：``max_hold`` > 0 ⇒ 所有臂（含 B0）统一持有上限 N 个交易日
    （``simulate_b1_trade(time_stop_bars=N)``）；``keep_open`` ⇒ 段末仍持仓的不再整笔剔除，按段末收盘标记
    （原因码 ``open_end``）。缺省两者都关 = 预注册口径逐位不变。"""
    from custos.core.indicators import bbi_series  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import plan_rules_replay as prr  # noqa: PLC0415

    s, e = SEGS[seg]
    ds = df["date"].astype(str).str[:10].tolist()
    inseg = [k for k, d in enumerate(ds) if d <= e]
    if not inseg:
        return []
    limit = inseg[-1]
    deadline = lw.entry_deadline(e)
    d = df.iloc[: limit + 1].reset_index(drop=True)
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
        return []
    r1 = d["close"].astype(float).pct_change()
    sig_l = r1.rolling(SIGMA_BARS).std().to_numpy()
    sig_s = r1.rolling(SIGMA_DESC_BARS).std().to_numpy()
    bbi = bbi_series(d["close"])
    out: list[dict[str, Any]] = []
    for i in idxs:
        sg = float(sig_l[i])
        if not (sg == sg and sg > 0):
            out.append(
                {"code": code, "i": i, "date": ds[i], "_seg": seg, "no_sigma": True}
            )
            continue
        edge = False

        def run(**kw: Any) -> tuple[float, int, int]:
            nonlocal edge
            tr = bt.simulate_b1_trade(
                d, i, bbi, **{**prr.LIVE_PARAMS, "time_stop_bars": max_hold, **kw}
            )
            unreal = bt.is_unrealized_reason(tr.get("reason")) and not keep_open
            if unreal or tr.get("skipped"):
                edge = True  # 该信号所有臂同剔（保配对）
                return float("nan"), 0, -1
            return (
                float(tr["ret"]) * 100 - COST_BPS / 100,
                int(tr.get("holding") or 0),
                _reason_code(tr.get("reason")),
            )

        stop = [run(stop_pct=v) for v in STOP_GRID]
        band = [stop[-1]] + [run(bbi_exit_band=b) for b in BAND_GRID[1:]]
        out.append(
            {
                "code": code,
                "i": i,
                "date": ds[i],
                "_seg": seg,
                "year": int(ds[i][:4]),
                "sigma": sg,
                "sigma60": float(sig_s[i]) if sig_s[i] == sig_s[i] else None,
                "edge": edge,
                # 紧凑存储（全宇宙约 57 万信号 × 46 档）：float32 / int16 / int16
                "stop": np.array([x[0] for x in stop], dtype=np.float32),
                "band": np.array([x[0] for x in band], dtype=np.float32),
                "hold_stop": np.array([x[1] for x in stop], dtype=np.int16),
                "hold_band": np.array([x[1] for x in band], dtype=np.int16),
                "why_stop": np.array([x[2] for x in stop], dtype=np.int16),
                "why_band": np.array([x[2] for x in band], dtype=np.int16),
            }
        )
    return out


# ---------------------------------------------------------------------------
# 窗口矩阵与臂 → 档（向量化）
# ---------------------------------------------------------------------------


def window_matrix(recs: list[dict[str, Any]]) -> dict[str, Any]:
    """有效信号记录 → 窗口矩阵：stop[n, 13] / band[n, 33]（净收益 %）、σ、年份、簇号（``criteria_kit.cluster_ids``）。"""
    meta = [
        {"code": r["code"], "i": r["i"], "date": r["date"], "_seg": r["_seg"]}
        for r in recs
    ]
    n = len(recs)

    def stack(key: str, width: int, dtype: Any) -> Any:
        if not n:
            return np.zeros((0, width), dtype=dtype)
        return np.vstack([np.asarray(r[key]) for r in recs]).astype(dtype, copy=False)

    return {
        "n": n,
        "meta": meta,
        "cids": np.asarray(kit.cluster_ids(meta), dtype=np.int64),
        "year": np.array([r["year"] for r in recs], dtype=np.int64),
        "sigma": np.array([r["sigma"] for r in recs], dtype=float),
        "sigma60": np.array(
            [np.nan if r.get("sigma60") is None else r["sigma60"] for r in recs],
            dtype=float,
        ),
        "stop": stack("stop", len(STOP_GRID), float),
        "band": stack("band", len(BAND_GRID), float),
        "hold_stop": stack("hold_stop", len(STOP_GRID), np.int32),
        "hold_band": stack("hold_band", len(BAND_GRID), np.int32),
        "why_stop": stack("why_stop", len(STOP_GRID), np.int32),
        "why_band": stack("why_band", len(BAND_GRID), np.int32),
    }


def subset(m: dict[str, Any], mask: Any) -> dict[str, Any]:
    idx = np.flatnonzero(mask)
    out = {k: (v[idx] if isinstance(v, np.ndarray) else v) for k, v in m.items()}
    out["meta"] = [m["meta"][k] for k in idx]
    out["n"] = len(idx)
    return out


def concat(ms: list[dict[str, Any]]) -> dict[str, Any]:
    ms = [m for m in ms if m["n"]]
    out: dict[str, Any] = {
        "n": sum(m["n"] for m in ms),
        "meta": [x for m in ms for x in m["meta"]],
    }
    for k in (
        "year",
        "sigma",
        "sigma60",
        "stop",
        "band",
        "hold_stop",
        "hold_band",
        "why_stop",
        "why_band",
    ):
        out[k] = np.concatenate([m[k] for m in ms])
    out["cids"] = np.asarray(kit.cluster_ids(out["meta"]), dtype=np.int64)
    return out


def levels(arm: str, sigma: Any, sigma_med: float) -> tuple[str, Any]:
    """臂 × σ → (表, 每笔的档号)。止损档 / 下移档按网格四舍五入。B0 = 止损表最后一档（10%）。"""
    sig = np.asarray(sigma, dtype=float)
    if arm == "B0":
        return "stop", np.full(len(sig), len(STOP_GRID) - 1)
    if arm == "S":
        v = np.clip(STOP_BASE * sig / sigma_med, STOP_MIN, STOP_MAX)
        return "stop", np.rint((v - STOP_MIN) / STOP_STEP).astype(int)
    if arm in V_K or arm in F_K:
        k = V_K.get(arm, F_K.get(arm))
        base = sig if arm in V_K else np.full(len(sig), sigma_med)
        b = np.clip(k * base, 0.0, BAND_GRID[-1])
        return "band", np.rint(b / BAND_STEP).astype(int)
    raise ValueError(arm)


def _rets(m: dict[str, Any], arm: str, sigma_med: float, sigma: Any = None) -> Any:
    tab, lv = levels(arm, m["sigma"] if sigma is None else sigma, sigma_med)
    return m[tab][np.arange(m["n"]), lv]


def _margin(rets: Any) -> Optional[float]:
    r = np.asarray(rets, dtype=float)
    if not len(r):
        return None
    v = float(kit._weighted_margin(np.ones((1, len(r))), r)[0])
    return v if v == v else None


# ---------------------------------------------------------------------------
# 读数与判据
# ---------------------------------------------------------------------------


def window_reading(
    m: dict[str, Any], arm: str, sigma_med: float, seed: int
) -> dict[str, Any]:
    ra, rb = _rets(m, arm, sigma_med), _rets(m, "B0", sigma_med)
    bd = (
        kit.margin_delta_bounds(ra, m["cids"], rb, m["cids"], seed=seed, n_boot=N_BOOT)
        if m["n"]
        else {"delta": None, "lo": None, "hi": None, "n_clusters": 0}
    )
    return {
        "n_trades": int(m["n"]),
        "n_clusters": int(len(np.unique(m["cids"]))),
        "margin": _margin(ra),
        "margin_b0": _margin(rb),
        "delta": bd["delta"],
        "lo": bd["lo"],
        "hi": bd["hi"],
        "mean_ret": round(float(ra.mean()), 4) if m["n"] else None,
        "n_big": int((ra >= TAIL_RET).sum()),
        "n_big_b0": int((rb >= TAIL_RET).sum()),
        "p_loss": round(float((ra <= LOSS_RET).mean()), 4) if m["n"] else None,
        "p_loss_b0": round(float((rb <= LOSS_RET).mean()), 4) if m["n"] else None,
    }


def _exit_mix(m: dict[str, Any], arm: str, sigma_med: float) -> dict[str, Any]:
    """出场原因分布与平均持有根数（描述）。"""
    names = {v: k for k, v in REASONS.items()}
    tab, lv = levels(arm, m["sigma"], sigma_med)
    rows = np.arange(m["n"])
    why = m["why_" + tab][rows, lv]
    hold = m["hold_" + tab][rows, lv]
    cnt: dict[str, int] = {}
    for c, n in zip(*np.unique(why, return_counts=True)):
        base = str(names.get(int(c), int(c))).split("+")[0]
        cnt[base] = cnt.get(base, 0) + int(n)
    return {
        "reasons": cnt,
        "hold_mean": round(float(hold.mean()), 2) if m["n"] else None,
    }


def _tercile_deltas(
    m: dict[str, Any], arm: str, sigma_med: float, key: str
) -> dict[str, Any]:
    """σ 三分位拆开的 Δmargin（描述；``key`` = sigma / sigma60）。"""
    v = m[key]
    ok = v == v
    if ok.sum() < 3:
        return {}
    q1, q2 = np.quantile(v[ok], [1 / 3, 2 / 3])
    out = {}
    for name, lo, hi in (("low", -np.inf, q1), ("mid", q1, q2), ("high", q2, np.inf)):
        sub = subset(m, ok & (v > lo) & (v <= hi))
        ma, mb = (
            _margin(_rets(sub, arm, sigma_med)),
            _margin(_rets(sub, "B0", sigma_med)),
        )
        out[name] = {
            "n": int(sub["n"]),
            "delta": None if ma is None or mb is None else round(ma - mb, 5),
        }
    return out


def random_pool(
    m: dict[str, Any], arm: str, sigma_med: float, n: int, seed: int
) -> dict[str, Any]:
    """C4：σ 整簇抽签（每簇从合并池的 σ 经验分布里抽一个，同簇同签），断开「宽度跟着自己的波动走」；池值 = 合并 Δmargin。"""
    rng = random.Random(seed)
    choices = tuple(float(x) for x in m["sigma"])
    cids = [int(c) for c in m["cids"]]
    mb = _margin(_rets(m, "B0", sigma_med))

    def evaluate(_i: int) -> Optional[float]:
        if not choices or mb is None:
            return None
        if DRAW_PER_SIGNAL:
            sig = [rng.choice(choices) for _ in cids]
        else:
            sig = kit.cluster_draw(cids, choices, rng)
        mm = _margin(_rets(m, arm, sigma_med, sig))
        return None if mm is None else mm - mb

    return kit.assemble_c4_pool(n, evaluate, cap_factor=10)


def judge(
    mats: dict[str, dict[str, Any]],
    *,
    sigma_med: float,
    n_random: int = N_RANDOM,
    seed: int = 0,
) -> dict[str, Any]:
    present = [w for w in SEGS if mats.get(w) and mats[w]["n"]]
    merged = concat([mats[w] for w in present])
    wins_all: dict[str, dict[str, Any]] = {}
    for k, arm in enumerate((*ARMS, *CONTROLS)):
        wins_all[arm] = {
            w: window_reading(mats[w], arm, sigma_med, seed + 17 * k) for w in present
        }
    out: dict[str, Any] = {}
    for k, arm in enumerate(ARMS):
        wins = wins_all[arm]
        c1 = all(wins.get(w, {}).get("n_clusters", 0) >= kit.MIN_CLUSTERS for w in SEGS)
        c2 = all(
            (wins.get(w) or {}).get("lo") is not None and wins[w]["lo"] > 0
            for w in SEGS
        )
        per_year = {}
        if "mining_b" in present:
            b = mats["mining_b"]
            for y in kit.RECENT_YEARS:
                sub = subset(b, b["year"] == y)
                if not sub["n"]:
                    continue
                rd = window_reading(sub, arm, sigma_med, seed + 31 * y)
                per_year[y] = {
                    "point": rd["delta"],
                    "lo": rd["lo"],
                    "hi": rd["hi"],
                    "n_clusters": rd["n_clusters"],
                }
        yearly = kit.yearly_stability(per_year, null=0.0)
        tail_ok = all(
            w in wins and wins[w]["n_big"] >= TAIL_GUARD * wins[w]["n_big_b0"]
            for w in SEGS
        )
        attr = None
        if arm in TWIN:
            tw = wins_all[TWIN[arm]]
            attr = all(
                w in wins
                and w in tw
                and wins[w]["delta"] is not None
                and tw[w]["delta"] is not None
                and wins[w]["delta"] > tw[w]["delta"]
                for w in SEGS
            )
        c3 = bool(yearly["ok"] and tail_ok and (attr is not False))
        ma, mb = (
            _margin(_rets(merged, arm, sigma_med)),
            _margin(_rets(merged, "B0", sigma_med)),
        )
        cand = None if ma is None or mb is None else ma - mb
        c4p = random_pool(merged, arm, sigma_med, n_random, seed + 101 * k)
        pool = c4p["pool"]
        thr = kit.batch_threshold(pool, len(ARMS)) if pool else None
        if not pool:
            c4 = "indeterminate"
        elif len(pool) < C4_MIN_POOL:
            c4 = "provisional"
        else:
            c4 = (
                "confirmed_pass"
                if cand is not None and thr is not None and cand > thr
                else "confirmed_fail"
            )
        out[arm] = {
            "windows": wins,
            "merged_delta": cand,
            "c4": {
                "state": c4,
                "threshold": thr,
                "pool_n": len(pool),
                "pool_p50": st.median(pool) if pool else None,
                "m": len(ARMS),
                "evaluated": c4p["evaluated"],
            },
            "yearly_b": yearly,
            "tail_ok": tail_ok,
            "beats_fixed_twin": attr,
            "C1": c1,
            "C2": c2,
            "C3": c3,
            "verdict": kit.verdict_four_state(
                c1_ok=c1, c2_ok=c2, c3_ok=c3, c4_state=c4
            ),
        }
    desc = {
        arm: {
            w: {
                "terciles_sigma120": _tercile_deltas(mats[w], arm, sigma_med, "sigma"),
                "terciles_sigma60": _tercile_deltas(mats[w], arm, sigma_med, "sigma60"),
                "exit_mix": _exit_mix(mats[w], arm, sigma_med),
            }
            for w in present
        }
        for arm in ("B0", *ARMS, *CONTROLS)
    }
    return {"arms": out, "controls": {c: wins_all[c] for c in CONTROLS}, "desc": desc}


# ---------------------------------------------------------------------------
# 生产路径
# ---------------------------------------------------------------------------

_W: dict[str, Any] = {}


def _w_init(
    regime: dict[str, str], count: int, max_hold: int = 0, keep_open: bool = False
) -> None:
    _W.update(regime=regime, count=count, max_hold=max_hold, keep_open=keep_open)


def _w_code(code: str) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    res: dict[str, list[dict[str, Any]]] = {}
    for seg, (s, e) in SEGS.items():
        df = bt._load_one_bars(code, _W["count"], s, e, warmup_bars=300)
        res[seg] = (
            code_records(
                code,
                df,
                _W["regime"],
                seg,
                max_hold=_W.get("max_hold", 0),
                keep_open=_W.get("keep_open", False),
            )
            if df is not None and len(df) >= 150
            else []
        )
    return res, dict(REASONS)


def _production(args: Any) -> dict[str, list[dict[str, Any]]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    ns = argparse.Namespace(
        codes_file=args.codes_file,
        universe_local=args.universe_local,
        universe_sample=args.universe_sample,
        seed=args.universe_seed,
        codes=args.codes,
    )
    codes = bt._resolve_universe(ns, _build_parser())
    args.universe_meta = getattr(ns, "universe_meta", None)
    regime = bt.load_amv_regime(since=lw.SEG_MINING_A[0])
    if not regime:
        raise RuntimeError("0AMV regime 读不到")
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in SEGS}

    def absorb(r: dict[str, list[dict[str, Any]]], names: dict[str, int]) -> None:
        # 子进程各自编原因码：按名字映射回主进程的编码
        inv = {v: k for k, v in names.items()}
        lut = np.array(
            [_reason_code(inv[c]) for c in range(len(inv))] + [-1], dtype=np.int16
        )
        for s in SEGS:
            for x in r[s]:
                if not x.get("no_sigma"):
                    for key in ("why_stop", "why_band"):
                        x[key] = lut[x[key]]  # -1（段末剔除）落到末位 -1
                out[s].append(x)

    procs = int(args.warm_procs or 0)
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(
            procs,
            initializer=_w_init,
            initargs=(regime, args.count, args.max_hold, args.keep_open_end),
        ) as ex:
            for k, (r, names) in enumerate(ex.map(_w_code, codes, chunksize=4), 1):
                absorb(r, names)
                if k % 500 == 0:
                    print(f"[R57] {k}/{len(codes)}", file=sys.stderr)
    else:
        _w_init(regime, args.count, args.max_hold, args.keep_open_end)
        for c in codes:
            r, names = _w_code(c)
            absorb(r, names)
    return out


def power_block(mats: dict[str, dict[str, Any]], sigma_med: float) -> dict[str, Any]:
    """功效（``power_mde``，k=2.8、配对 ρ=0.75、deff 情景）：每窗以信号簇数作有效样本、B0 胜率下的 Δmargin MDE（pp）。"""
    from custos.research import power_mde as pm  # noqa: PLC0415

    out: dict[str, Any] = {}
    for w in SEGS:
        m = mats.get(w)
        if not m or not m["n"]:
            out[w] = {"n_b0": 0, "n_clusters": 0, "wr_b0": None, "mde_pp": None}
            continue
        r = _rets(m, "B0", sigma_med)
        n_c = int(len(np.unique(m["cids"])))
        wr = float((r > 0).mean())
        out[w] = {
            "n_b0": int(m["n"]),
            "n_clusters": n_c,
            "wr_b0": round(wr, 4),
            "mde_pp": (
                {
                    str(dfx): round(100 * pm.mde(wr, n_c, pm.RHO_PAIRED, dfx), 2)
                    for dfx in pm.DEFF_SCENARIOS
                }
                if 0 < wr < 1
                else None
            ),
        }
    return out


def cost_block(
    mats: dict[str, dict[str, Any]], sigma_med: float, side_bps: Optional[float] = None
) -> dict[str, Any]:
    """副成本（默认 50bp）：逐笔收益平移后各臂 Δ(臂 − B0) 是否翻号。"""
    from custos.research import cost_sensitivity as cs  # noqa: PLC0415

    side = cs.DEFAULT_SIDE_BPS if side_bps is None else side_bps
    shift = (side - COST_BPS) / 100  # %
    out: dict[str, Any] = {"base_bps": COST_BPS, "side_bps": side, "deltas": {}}
    for w in SEGS:
        m = mats.get(w)
        if not m or not m["n"]:
            continue
        rb = _rets(m, "B0", sigma_med)
        for a in (*ARMS, *CONTROLS):
            ra = _rets(m, a, sigma_med)
            d: dict[str, Any] = {}
            for tag, sh in (("base", 0.0), ("side", shift)):
                ma, mb = _margin(ra - sh), _margin(rb - sh)
                d[tag] = None if ma is None or mb is None else round(ma - mb, 5)
            d["flip"] = (
                d["base"] is not None
                and d["side"] is not None
                and (d["base"] > 0) != (d["side"] > 0)
            )
            out["deltas"][f"{a}_vs_B0_{w}"] = d
    return out


def run_study(
    args: Any,
    *,
    recs_fn: Optional[Callable[[Any], dict[str, list[dict[str, Any]]]]] = None,
) -> dict[str, Any]:
    from custos.research import provenance as pv  # noqa: PLC0415

    for nm, (s, e) in SEGS.items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"vol_exit_study 窗口校验失败 {nm}: {bad}")
    raw = (recs_fn or _production)(args)
    n_no_sigma = {s: sum(bool(x.get("no_sigma")) for x in raw.get(s, [])) for s in SEGS}
    n_edge = {s: sum(bool(x.get("edge")) for x in raw.get(s, [])) for s in SEGS}
    recs = {
        s: [x for x in raw.get(s, []) if not x.get("no_sigma") and not x.get("edge")]
        for s in SEGS
    }
    if not any(recs.get(s) for s in SEGS):
        raise RuntimeError("空结果护栏：两挖掘段 0 个有效 B1 信号——不落盘")
    mats = {s: window_matrix(recs[s]) for s in SEGS}
    del recs, raw
    sigma_med = float(
        np.median(np.concatenate([m["sigma"] for m in mats.values() if m["n"]]))
    )
    res = judge(mats, sigma_med=sigma_med, n_random=args.n_random, seed=args.seed)
    last = max((x["date"] for m in mats.values() for x in m["meta"]), default=None)
    return {
        "unit": "R57",
        "kind": "r57",
        "tag": args.tag,
        "criteria_version": CRITERIA_VERSION,
        "sigma_bars": SIGMA_BARS,
        "sigma_med": sigma_med,
        "stop_range": [STOP_MIN, STOP_MAX],
        "n_signals": {s: int(mats[s]["n"]) for s in SEGS},
        "n_no_sigma": n_no_sigma,
        "n_edge_dropped": n_edge,
        "audit": audit_block(args),
        "arms": res["arms"],
        "controls": res["controls"],
        "desc": res["desc"],
        "verdicts": {k: v["verdict"] for k, v in res["arms"].items()},
        "cost_sensitivity": cost_block(mats, sigma_med),
        "power": power_block(mats, sigma_med),
        "window_usage": {
            "window": "not_read",
            "k": None,
            "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记",
        },
        "provenance": pv.build(
            args,
            unit="R57",
            criteria_version=CRITERIA_VERSION,
            pre_reg_doc=RESEARCH_DIR / "R57_vol_scaled_exit.md",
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
        description="R57 B1 出场宽度按个股波动缩放：止损按波动收紧 / BBI 跌破线下移 vs 现行（只读挖掘 A∪B）"
    )
    ap.add_argument("--codes", default="")
    ap.add_argument("--codes-file", default="")
    ap.add_argument("--universe-local", action="store_true")
    ap.add_argument("--universe-sample", type=int, default=0)
    ap.add_argument("--universe-seed", type=int, default=0)
    ap.add_argument("--count", type=int, default=None, help="缺省按挖掘 A 起点自动推算")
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
    ap.add_argument("--tag", default="r57_v1")
    ap.add_argument("--out-dir", default=str(LOGS / "vol_exit"))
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


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = _build_parser().parse_args(argv)
    args.cmdline = " ".join(sys.argv if argv is None else ["vol_exit_study", *argv])
    try:
        if not inj:
            from custos.research.exit_c5_terminal import check_reach  # noqa: PLC0415

            args.count = lw.resolve_count(args.count, lw.SEG_MINING_A[0])
            check_reach(args.count, lw.SEG_MINING_A[0])
        rep = run_study(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir) / f"_vol_exit__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(rep, ensure_ascii=False, indent=2, default=str, allow_nan=True),
        encoding="utf-8",
    )
    print("[R57] " + "  ".join(f"{k}={v}" for k, v in rep["verdicts"].items()))
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
