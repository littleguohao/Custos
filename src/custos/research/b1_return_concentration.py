# -*- coding: utf-8 -*-
"""B1 收益集中度（描述，v0.700，owner 2026-12-21「先做 1」）：B1 两个挖掘段的总收益有多少来自少数几周 / 几段 0AMV 做多。

信号与交易同 R52 / R55 / R57 的现行参照 B0：日 J<13 ∧ 0AMV 做多（j_low gate，collect_all，每个信号日一笔），
信号日收盘买、出场 ``plan_rules_replay.LIVE_PARAMS``、成本 25bp、可成交性护栏（``evaluate_trades`` 标准路径）。
段末口径按新终端默认（v0.699）：统一持有上限 ``load_window.MAX_HOLD_BARS`` + 段末未平按收盘标记；
另报「剔除段末未平」旧口径的同一组读数作对照。只读挖掘 A / B，入场不晚于段末隔离带。

读数（每段、每个口径）：
- 逐笔：总收益（每笔等权的收益和）、均值、前 1% / 5% 交易占总收益比例、≥+20% 笔数占比；
- 按入场周（周一起）：有信号的周数、前 1% / 5% / 10% 周占总收益比例、凑满总收益 50% / 100% 需要的最少周数、
  去掉前 5 周后的每笔均值、贡献最大的 10 周（信号数、均值、占比、所在 0AMV 做多段的天龄中位数）；
- 按 0AMV 做多段（连续做多的交易日）：段数、前 5 / 前 10% 段占比；
- 按段内天龄（0AMV 翻多后第几个交易日入场）分档：笔数、均值、占比、大单率、亏损率。

只作描述，不作判据，不改 live。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date as _date
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from custos.core.paths import LOGS
from custos.research import load_window as lw

COST_BPS = 25.0
SEGS = {"mining_a": lw.SEG_MINING_A, "mining_b": lw.SEG_MINING_B}
AGE_BINS = ((1, 3), (4, 10), (11, 20), (21, 60), (61, 10**6))
BIG = 20.0


# ---------------------------------------------------------------------------
# 0AMV 做多段
# ---------------------------------------------------------------------------


def episodes(regime: dict[str, str]) -> dict[str, tuple[int, int]]:
    """date → (做多段序号, 段内天龄 1 起)；非做多日不在表内。段 = 台账日期序列里连续的「做多」。"""
    out: dict[str, tuple[int, int]] = {}
    ep = -1
    age = 0
    prev_long = False
    for d in sorted(regime):
        if regime[d] == "做多":
            if not prev_long:
                ep += 1
                age = 0
            age += 1
            out[d] = (ep, age)
            prev_long = True
        else:
            prev_long = False
    return out


def asof_episode(
    ep_map: dict[str, tuple[int, int]], regime_dates: list[str], d: str
) -> Optional[tuple[int, int]]:
    """入场日 as-of 最近 ≤ d 的台账日所在做多段（同 ``_amv_checker`` 的 as-of 口径）。"""
    import bisect  # noqa: PLC0415

    k = bisect.bisect_right(regime_dates, d) - 1
    if k < 0:
        return None
    return ep_map.get(regime_dates[k])


# ---------------------------------------------------------------------------
# 读数
# ---------------------------------------------------------------------------


def _week(d: str) -> str:
    x = _date.fromisoformat(d[:10])
    return _date.fromordinal(x.toordinal() - x.weekday()).isoformat()


def _top_share(vals: np.ndarray, total: float, frac: float) -> Optional[float]:
    if not len(vals) or total == 0:
        return None
    k = max(1, int(round(len(vals) * frac)))
    return round(float(np.sort(vals)[::-1][:k].sum() / total), 4)


def _need(vals: np.ndarray, total: float, target: float) -> Optional[int]:
    """从大到小累加，凑满 target × 总收益需要的最少个数；总收益 ≤0 或凑不满 ⇒ None。"""
    if total <= 0:
        return None
    cum = np.cumsum(np.sort(vals)[::-1])
    hit = np.flatnonzero(cum >= target * total)
    return int(hit[0] + 1) if len(hit) else None


def concentration(trades: list[dict[str, Any]]) -> dict[str, Any]:
    """一组交易（``ret`` 净收益 %、``date`` 入场日、``ep`` / ``age`` 做多段与天龄）→ 集中度读数。"""
    if not trades:
        return {"n": 0}
    r = np.asarray([t["ret"] for t in trades], dtype=float)
    total = float(r.sum())
    out: dict[str, Any] = {
        "n": len(r),
        "total": round(total, 2),
        "mean": round(float(r.mean()), 4),
        "p_big": round(float((r >= BIG).mean()), 4),
        "p_loss": round(float((r < 0).mean()), 4),
        "top_trades_share": {f"{p:g}%": _top_share(r, total, p / 100) for p in (1, 5)},
    }
    weeks: dict[str, list[int]] = {}
    for k, t in enumerate(trades):
        weeks.setdefault(_week(t["date"]), []).append(k)
    wk = sorted(weeks)
    wsum = np.asarray([r[weeks[w]].sum() for w in wk])
    order = np.argsort(-wsum)
    top5 = set(order[:5].tolist())
    rest = [k for i, w in enumerate(wk) if i not in top5 for k in weeks[w]]
    out["weeks"] = {
        "n_weeks": len(wk),
        "top_share": {f"{p:g}%": _top_share(wsum, total, p / 100) for p in (1, 5, 10)},
        "need_for_50pct": _need(wsum, total, 0.5),
        "need_for_100pct": _need(wsum, total, 1.0),
        "share_negative_weeks": round(float((wsum < 0).mean()), 4),
        "mean_without_top5": round(float(r[rest].mean()), 4) if rest else None,
        "top10": [
            {
                "week": wk[i],
                "n": len(weeks[wk[i]]),
                "mean": round(float(r[weeks[wk[i]]].mean()), 2),
                "share": round(float(wsum[i] / total), 4) if total else None,
                "age_median": (
                    float(
                        np.median(
                            [trades[k]["age"] for k in weeks[wk[i]] if trades[k]["age"]]
                        )
                    )
                    if any(trades[k]["age"] for k in weeks[wk[i]])
                    else None
                ),
            }
            for i in order[:10]
        ],
    }
    eps: dict[int, float] = {}
    for t, v in zip(trades, r):
        if t["ep"] is not None:
            eps[t["ep"]] = eps.get(t["ep"], 0.0) + float(v)
    ev = np.asarray(list(eps.values()))
    out["episodes"] = {
        "n_episodes": len(ev),
        "top5_share": round(float(np.sort(ev)[::-1][:5].sum() / total), 4)
        if len(ev) and total
        else None,
        "top_share": {"10%": _top_share(ev, total, 0.10)},
        "need_for_50pct": _need(ev, total, 0.5),
    }
    ages = np.asarray([t["age"] or 0 for t in trades])
    bins = []
    for lo, hi in AGE_BINS:
        sel = (ages >= lo) & (ages <= hi)
        rs = r[sel]
        bins.append(
            {
                "age": f"{lo}~{hi}" if hi < 10**6 else f">{lo - 1}",
                "n": int(sel.sum()),
                "mean": round(float(rs.mean()), 4) if len(rs) else None,
                "share": round(float(rs.sum() / total), 4)
                if total and len(rs)
                else None,
                "p_big": round(float((rs >= BIG).mean()), 4) if len(rs) else None,
                "p_loss": round(float((rs < 0).mean()), 4) if len(rs) else None,
            }
        )
    out["age_bins"] = bins
    return out


# ---------------------------------------------------------------------------
# 逐票
# ---------------------------------------------------------------------------


def code_trades(
    code: str, df: Any, regime: dict[str, str], seg: str, *, max_hold: int
) -> list[dict[str, Any]]:
    """单票单段的 B0 交易：每个信号日一笔，入场 ∈ [段首, 段末隔离带]；``open_end`` 标记交易照留并打标。"""
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import plan_rules_replay as prr  # noqa: PLC0415

    s, e = SEGS[seg]
    ds = df["date"].astype(str).str[:10]
    d = df[ds <= e].reset_index(drop=True)
    if len(d) < 150:
        return []
    trades = bt.evaluate_trades(
        {code: d},
        scorer=bt.SCORERS["baseline"],
        entry_gate=bt.j_low_gate,
        amv_regime=regime,
        cost_bps=COST_BPS,
        collect_all=True,
        time_stop_bars=max_hold,
        **prr.LIVE_PARAMS,
    )
    deadline = lw.entry_deadline(e)
    out = []
    for t in trades:
        ed = str(t.get("entry_date"))[:10]
        if not (s <= ed <= deadline):
            continue
        out.append(
            {
                "code": code,
                "date": ed,
                "ret": float(t["ret"]) * 100,
                "open_end": bool(bt.is_unrealized_reason(t.get("reason"))),
                "time_stop": str(t.get("reason") or "").startswith("time_stop"),
            }
        )
    return out


_W: dict[str, Any] = {}


def _w_init(regime: dict[str, str], count: int, max_hold: int) -> None:
    _W.update(regime=regime, count=count, max_hold=max_hold)


def _w_code(code: str) -> dict[str, list[dict[str, Any]]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    res: dict[str, list[dict[str, Any]]] = {}
    for seg, (s, e) in SEGS.items():
        df = bt._load_one_bars(code, _W["count"], s, e, warmup_bars=300)
        res[seg] = (
            code_trades(code, df, _W["regime"], seg, max_hold=_W["max_hold"])
            if df is not None
            else []
        )
    return res


def _production(args: Any) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research.exit_c5_terminal import check_reach  # noqa: PLC0415

    ns = argparse.Namespace(
        codes_file=args.codes_file,
        universe_local=args.universe_local,
        universe_sample=args.universe_sample,
        seed=args.universe_seed,
        codes=args.codes,
    )
    codes = bt._resolve_universe(ns, build_parser())
    args.universe_meta = getattr(ns, "universe_meta", None)
    count = lw.resolve_count(args.count, lw.SEG_MINING_A[0])
    check_reach(count, lw.SEG_MINING_A[0])
    regime = bt.load_amv_regime(since=lw.SEG_MINING_A[0])
    if not regime:
        raise RuntimeError("0AMV regime 读不到")
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in SEGS}
    procs = int(args.warm_procs or 0)
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(
            procs, initializer=_w_init, initargs=(regime, count, args.max_hold)
        ) as ex:
            for k, r in enumerate(ex.map(_w_code, codes, chunksize=8), 1):
                for s in SEGS:
                    out[s] += r[s]
                if k % 500 == 0:
                    print(f"[conc] {k}/{len(codes)}", file=sys.stderr)
    else:
        _w_init(regime, count, args.max_hold)
        for c in codes:
            r = _w_code(c)
            for s in SEGS:
                out[s] += r[s]
    return out, regime


def run(
    args: Any,
    *,
    trades_fn: Optional[
        Callable[[Any], tuple[dict[str, list[dict[str, Any]]], dict[str, str]]]
    ] = None,
) -> dict[str, Any]:
    from custos.research import provenance as pv  # noqa: PLC0415

    for nm, (s, e) in SEGS.items():
        bad = lw.mining_violation(s, e)
        if bad:
            raise RuntimeError(f"b1_return_concentration 窗口校验失败 {nm}: {bad}")
    trades, regime = (trades_fn or _production)(args)
    if not any(trades.get(s) for s in SEGS):
        raise RuntimeError("空结果护栏：两挖掘段 0 笔交易——不写产物")
    ep_map = episodes(regime)
    rdates = sorted(regime)
    for s in SEGS:
        for t in trades.get(s, []):
            hit = asof_episode(ep_map, rdates, t["date"])
            t["ep"], t["age"] = hit if hit else (None, None)
    segs: dict[str, Any] = {}
    for s in SEGS:
        ts = trades.get(s, [])
        segs[s] = {
            "default": concentration(ts),
            "legacy_drop_open_end": concentration([t for t in ts if not t["open_end"]]),
            "n_open_end": sum(t["open_end"] for t in ts),
            "n_time_stop": sum(t["time_stop"] for t in ts),
        }
    last = max((t["date"] for s in SEGS for t in trades.get(s, [])), default=None)
    return {
        "kind": "b1_concentration",
        "tag": args.tag,
        "generated_at": _date.today().isoformat(),
        "max_hold": args.max_hold,
        "segments": segs,
        "provenance": pv.build(args, unit="B1CONC", data_last_date=last),
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="B1 收益集中度（描述）：总收益来自多少周 / 多少段 0AMV 做多（只读挖掘 A / B）"
    )
    ap.add_argument("--codes", default="")
    ap.add_argument("--codes-file", default="")
    ap.add_argument("--universe-local", action="store_true")
    ap.add_argument("--universe-sample", type=int, default=0)
    ap.add_argument("--universe-seed", type=int, default=0)
    ap.add_argument("--count", type=int, default=None, help="缺省按挖掘 A 起点自动推算")
    ap.add_argument("--warm-procs", type=int, default=0, help="逐票进程并行路数")
    ap.add_argument(
        "--max-hold",
        type=int,
        default=lw.MAX_HOLD_BARS,
        help=f"统一持有上限（交易日，默认 {lw.MAX_HOLD_BARS} = v0.699 新终端默认）",
    )
    ap.add_argument("--tag", default="conc_v1")
    ap.add_argument(
        "--out", default="", help="默认 artifacts/logs/b1_concentration__<tag>.json"
    )
    return ap


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = build_parser().parse_args(argv)
    args.cmdline = " ".join(
        sys.argv if argv is None else ["b1_return_concentration", *argv]
    )
    try:
        rep = run(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else LOGS / f"b1_concentration__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    for s, v in rep["segments"].items():
        d = v["default"]
        if d.get("n"):
            print(
                f"[{s}] {d['n']} 笔，均值 {d['mean']}%，前 5% 周占 {d['weeks']['top_share']['5%']}，"
                f"凑满 50% 需 {d['weeks']['need_for_50pct']} 周 / {d['weeks']['n_weeks']} 周"
            )
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
