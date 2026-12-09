# -*- coding: utf-8 -*-
"""R54 R53 判定段验证（v0.677；预注册 ``governance/research/R54_amv_two_day_judgment.md``，owner 2026-12-09 定：动用判定段、单独成批）。

R53 v0.673 冻结口径原样拿到判定段 2017~2021 **只读一次**：

- 状态：0AMV 台账 confirmed 逐日增量全程重放 S0 / S1（``amv_regime_study.replay``），台账与上证日历**物理截到 2021-12-31**；
  逐日分组 L / E / D / N 同 R53（``amv_two_day_b1_study.day_groups``）。
- 交易：日 J<13 collect_all，``plan_rules_replay.LIVE_PARAMS`` 出场，25bp；K 线截到判定段末，进场不晚于 90 天隔离带；
  副成本 50bp、副出场 −7% 只报（R53 ``code_day_stats`` 原样）。
- 主统计量 Δ = margin(E) − margin(D)；随机臂 N=200 = **整段置换**（预注册修订 v0.677，原为 R53 的「在 D 段里随机放开」）：
  判定段的 E 段与 D 段各自整段为单位，随机挑与 E 段数相同的单位当伪 E、其余当伪 D，臂值 = margin(伪 E) − margin(伪 D)；
  **同一次运行**里与候选一起读判定段。
- 判定线 ``judgment_batch.judgment_line``（q(1 − 0.05 / m)，m 从批次名册读）。
- 结局（预注册写死）：C1 = E 有交易的段 ≥5 且随机池 ≥50，不过 ⇒ untested；C2 = judgment_line confirmed_pass；
  C3 = margin(E) > 0 且 margin(E) − margin(L) > −0.05；candidate = C1∧C2∧C3；falsified = C1 ∧ Δ<0 ∧ margin(E)<0；其余 provisional。
  功效约 11%~77% ⇒ judgment_line 的 confirmed_fail **不映射为 falsified**（与 ``verdict_four_state`` 默认不同，跑数前写死）。

纪律：数据加载之前过批次门（``gate_judgment_read``，过闸即 claim）；读完 ``record_use``（键 ``judgment_2017_2021``）+ ``mark_read``。
合成运行（注入件非 None，入口快照）不查批、不写台账；无 ``--batch-id`` 的合成预览只报池（verdict = no_batch）。快照模式拒跑。
rdd 门（``strategy_grid.rdd_gate_ok``）不适用：无参数网格、无组合层读数（同 R53）。

用法（生产机）::

    uv run python -m custos.research amv_two_day_judgment_study --print-config-hash
    uv run python -m custos.research judgment_batch open --batch-id b1 --candidate r54_s1:<hash>:R54:两日翻多判定段验证
    uv run python -m custos.research amv_two_day_judgment_study --warm-procs <物理核数-2> --tag r54_v1 --batch-id b1 --candidate-id r54_s1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import NormalDist
from typing import Any, Callable, Optional

import numpy as np

from custos.core.paths import LOGS, RESEARCH_DIR
from custos.research import amv_two_day_b1_study as r53
from custos.research import load_window as lw

TOOL = "amv_two_day_judgment_study"
UNIT = "R54"
CRITERIA_VERSION = "v0.677"
WINDOW_KEY = "judgment_2017_2021"
SEG = "judgment"
SPAN = lw.SEG_JUDGMENT
DATA_END = SPAN[1]  # 台账 / 日历物理截止（判定段末）
N_RANDOM = r53.N_RANDOM
N_BOOT = r53.N_BOOT
MIN_E_SEGS = 5  # C1：E 有交易的段下限（少于 5 段 Δ 由一两段行情决定）
MIN_POOL = 50  # C1 / judgment_line 的 min_pool
NONINF = 0.05  # C3：E − L 点估计 > −0.05
EFFECTS = (0.15, 0.075)  # 功效重算用的乐观 / 保守效应（预注册功效节）
assert SPAN == r53.SPANS[SEG]


# ---------------------------------------------------------------------------
# 读数与判据
# ---------------------------------------------------------------------------


def _segments(
    days: list[str], grp: dict[str, str], stats: dict[str, np.ndarray]
) -> list[dict[str, Any]]:
    """逐个 E 段：起止日、天数、笔数、E margin。"""
    out = []
    for run in r53._runs(days, grp, "E"):
        tot = np.zeros(len(r53.COLS))
        for d in run:
            if d in stats:
                tot = tot + stats[d]
        n = int(tot[r53._IX["n"]])
        out.append(
            {
                "start": run[0],
                "end": run[-1],
                "days": len(run),
                "n_trades": n,
                "margin": r53._m(tot, r53._BASE) if n else None,
            }
        )
    return out


def permutation_pool(
    days: list[str],
    stats: dict[str, np.ndarray],
    grp: dict[str, str],
    n: int,
    seed: int,
) -> dict[str, Any]:
    """整段置换池（预注册修订 v0.677）：E 段与 D 段各自整段为单位，随机挑 |E| 个单位当伪 E，臂值 = margin(伪 E) − margin(伪 D)。

    为什么不用 R53 的「在 D 段里随机放开」：放开的块是已实现 D 日的子集，池漏了 D 自身的抽样误差，块还会跨段平均掉段级差异，
    零假设下偏松（合成世界 E 排 95% 以上 14%）；整段置换把 E、D 两边的段级误差都算进去（同世界 6%，名义 5%）。
    任一方没有段 ⇒ 空池。"""
    from custos.research import criteria_kit as kit  # noqa: PLC0415

    units = r53._runs(days, grp, "E") + r53._runs(days, grp, "D")
    k = len(r53._runs(days, grp, "E"))
    if not k or k == len(units):
        return {
            "pool": [],
            "evaluated": 0,
            "gate_pass_rate": None,
            "n_units": len(units),
            "n_e_units": k,
        }
    sums = np.array(
        [
            sum((stats[d] for d in u if d in stats), np.zeros(len(r53.COLS)))
            for u in units
        ]
    )
    rng = np.random.default_rng(seed)

    def evaluate(_i: int) -> Optional[float]:
        a = np.zeros(len(units), bool)
        a[rng.permutation(len(units))[:k]] = True
        x, y = (
            r53._m(sums[a].sum(axis=0), r53._BASE),
            r53._m(sums[~a].sum(axis=0), r53._BASE),
        )
        return None if x is None or y is None else float(x - y)

    out = kit.assemble_c4_pool(n, evaluate, cap_factor=10)
    return {**out, "n_units": len(units), "n_e_units": k}


def _power(pool: list[float], m: int) -> dict[str, Any]:
    """按随机池实测离散度重算通过概率：Φ(效应 / sd − z(1 − 0.05/m))；池 < 2 ⇒ 只报 sd=None。"""
    sd = float(np.std(pool, ddof=1)) if len(pool) >= 2 else None
    out: dict[str, Any] = {
        "pool_sd": None if sd is None else round(sd, 4),
        "m": m,
        "effects": list(EFFECTS),
    }
    if sd:
        z = NormalDist().inv_cdf(1 - 0.05 / m)
        out["pass_prob"] = {
            str(e): round(NormalDist().cdf(e / sd - z), 3) for e in EFFECTS
        }
    return out


def _verdict(
    c1: bool,
    c2: bool,
    c3: bool,
    delta: Optional[float],
    m_e: Optional[float],
    batched: bool,
) -> str:
    if not batched:
        return "no_batch"
    if not c1:
        return "untested"
    if c2 and c3:
        return "candidate"
    if delta is not None and delta < 0 and m_e is not None and m_e < 0:
        return "falsified"
    return "provisional"


def judge(
    calendar: list[str],
    s0: Callable[[str], str],
    s1: Callable[[str], str],
    stats_seg: dict[str, Any],
    *,
    batch_id: Optional[str],
    n_random: int = N_RANDOM,
    n_boot: int = N_BOOT,
    seed: int = 0,
) -> dict[str, Any]:
    from custos.research import judgment_batch as jb  # noqa: PLC0415

    days = r53.window_days(calendar, SEG)
    grp, segid, bad = r53.day_groups(days, s0, s1)
    stats = stats_seg.get("days") or {}
    sums = {g: r53._seg_sums(days, stats, grp, segid, g) for g in r53.GROUPS}
    reads = {
        g: r53.group_reading(
            sums[g],
            sum(grp[d] == g for d in days),
            len({segid[d] for d in days if grp[d] == g}),
        )
        for g in r53.GROUPS
    }
    m_e, m_d, m_l = (reads[g]["margin"] for g in ("E", "D", "L"))
    delta = None if m_e is None or m_d is None else m_e - m_d

    def diff(key: str, a: str, b: str) -> Optional[float]:
        x, y = reads[a][key], reads[b][key]
        return None if x is None or y is None else x - y

    # 预注册修订（v0.677）：整段置换池（R53 的 D 内随机放开零假设下偏松，见 permutation_pool）
    rp = permutation_pool(days, stats, grp, n_random, seed + 101)
    pool = list(rp["pool"])
    line = (
        jb.judgment_line(batch_id, delta, pool, min_pool=MIN_POOL) if batch_id else None
    )
    e_segs = reads["E"]["n_segments_traded"]
    c1 = bool(e_segs >= MIN_E_SEGS and len(pool) >= MIN_POOL)
    c2 = bool(line is not None and line["state"] == "confirmed_pass")
    e_minus_l = diff("margin", "E", "L")
    c3 = bool(
        m_e is not None and m_e > 0 and e_minus_l is not None and e_minus_l > -NONINF
    )
    by_year = r53._per_year(days, stats, grp, segid, seed + 23, max(200, n_boot // 5))
    segs = _segments(days, grp, stats)
    for sg in segs:
        sg["year_L_margin"] = (by_year.get(sg["start"][:4]) or {}).get("L_margin")
    return {
        "span": [days[0], days[-1]] if days else None,
        "n_open_end_dropped": int(stats_seg.get("n_open_end", 0)),
        "s0_long_not_s1": bad,
        "groups": reads,
        "delta": delta,
        "delta_side_cost": diff("margin_side_cost", "E", "D"),
        "delta_alt_exit": diff("margin_alt_exit", "E", "D"),
        "E_minus_L": r53._bounds(sums["E"], sums["L"], r53._BASE, seed + 13, n_boot),
        "E_minus_D": r53._bounds(sums["E"], sums["D"], r53._BASE, seed + 29, n_boot),
        "random_pool": {
            "method": "whole_segment_permutation",
            "n_units": rp["n_units"],
            "n_e_units": rp["n_e_units"],
            "pool_n": len(pool),
            "evaluated": rp["evaluated"],
            "gate_pass_rate": rp["gate_pass_rate"],
            "quantiles_p05_p50_p95": np.quantile(pool, [0.05, 0.5, 0.95])
            .round(4)
            .tolist()
            if pool
            else None,
            "delta_percentile": r53.pool_percentile(pool, delta),
        },
        "line": line,
        "power": _power(pool, int(line["m"]) if line else 1),
        "segments": segs,
        "by_year": by_year,
        "C1": c1,
        "C2": c2,
        "C3": c3,
        "verdict": _verdict(c1, c2, c3, delta, m_e, line is not None),
        "rule": (
            f"C1 = E 有交易的段 ≥{MIN_E_SEGS} 且随机池 ≥{MIN_POOL}；C2 = judgment_line confirmed_pass；"
            f"C3 = margin(E) > 0 且 margin(E) − margin(L) > {-NONINF:g}；candidate = C1∧C2∧C3；"
            "falsified = C1 ∧ Δ < 0 ∧ margin(E) < 0；其余 provisional；C1 不过 untested；无批次 no_batch（只报池）"
        ),
    }


# ---------------------------------------------------------------------------
# 生产路径
# ---------------------------------------------------------------------------


def _production_regime() -> tuple[
    list[str], Callable[[str], str], Callable[[str], str]
]:
    from custos.datasource.local_tdx import local_tdx_data  # noqa: PLC0415
    from custos.research import backtest_factors as bt  # noqa: PLC0415
    from custos.research import score_return_study as srs  # noqa: PLC0415

    if bt.is_snapshot_mode():
        raise RuntimeError(
            "R54 读判定段与 0AMV 台账逐日增量；快照模式没有这两样——请在生产机跑"
        )
    records = [
        r
        for r in bt._amv_ledger_records("0000-00-00", None)
        if str(r.get("date", ""))[:10] <= DATA_END
    ]
    if not records:
        raise RuntimeError("0AMV 台账读不到——不落盘")
    idx = local_tdx_data.get_ohlcv_table(srs.INDEX_CODE, count=100000)
    calendar = sorted({str(d)[:10] for d in idx["date"] if str(d)[:10] <= DATA_END})
    s0, s1 = r53.state_maps(records, calendar)
    return calendar, s0, s1


_W: dict[str, Any] = {}


def _w_init(count: int) -> None:
    _W["count"] = count


def _w_code(code: str) -> dict[str, Any]:
    from custos.research import backtest_factors as bt  # noqa: PLC0415

    df = bt._load_one_bars(code, _W["count"], SPAN[0], SPAN[1], warmup_bars=300)
    return (
        r53.code_day_stats(code, df, SEG)
        if df is not None and len(df) >= 150
        else {"days": {}, "n_open_end": 0}
    )


def _production_stats(args: Any) -> dict[str, Any]:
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
    args.count = lw.resolve_count(args.count, SPAN[0])
    check_reach(args.count, SPAN[0])
    parts: list[dict[str, Any]] = []
    procs = int(args.warm_procs or 0)
    if procs > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(
            procs, initializer=_w_init, initargs=(args.count,)
        ) as ex:
            for k, r in enumerate(ex.map(_w_code, codes, chunksize=4), 1):
                parts.append(r)
                if k % 500 == 0:
                    print(f"[R54] {k}/{len(codes)}", file=sys.stderr)
    else:
        _w_init(args.count)
        parts = [_w_code(c) for c in codes]
    return r53.merge_day_stats(parts)


def run_study(
    args: Any,
    *,
    regime_fn: Optional[
        Callable[[], tuple[list[str], Callable[[str], str], Callable[[str], str]]]
    ] = None,
    stats_fn: Optional[Callable[[Any], dict[str, Any]]] = None,
) -> dict[str, Any]:
    from custos.research import judgment_batch as jb  # noqa: PLC0415
    from custos.research import provenance as pv  # noqa: PLC0415
    from custos.research import window_usage as wu  # noqa: PLC0415

    injected = regime_fn is not None or stats_fn is not None  # 合成守卫在入口快照
    if lw.forward_holdout_violation(*SPAN):
        raise RuntimeError("R54 窗口触及 holdout")
    # 判定段批次门：数据加载之前（过闸即 claim，崩溃 / 中断也算已用）
    jb.gate_judgment_read(
        args, _build_parser(), synthetic=injected, judgment_span=SPAN, tool=TOOL
    )
    calendar, s0, s1 = (regime_fn or _production_regime)()
    if calendar and calendar[-1] > DATA_END:
        raise RuntimeError(
            f"日历越过判定段末 {DATA_END}：台账 / 日历须在重放前物理截断"
        )
    stats = (stats_fn or _production_stats)(args)
    if not (stats or {}).get("days"):
        raise RuntimeError("空结果护栏：判定段 0 笔 B1 交易——不落盘")
    res = judge(
        calendar,
        s0,
        s1,
        stats,
        batch_id=getattr(args, "batch_id", "") or None,
        n_random=args.n_random,
        n_boot=args.n_boot,
        seed=args.seed,
    )
    k = wu.record_use(
        UNIT,
        WINDOW_KEY,
        args.tag,
        "判定段只读一次：两日翻多 × B1（R54）",
        synthetic=injected,
    )
    if getattr(args, "_judgment_gated", False):
        jb.mark_read(args.batch_id, args.candidate_id, tool=TOOL, tag=args.tag)
    last = max(stats["days"], default=None)
    return {
        "unit": UNIT,
        "kind": "r54",
        "tag": args.tag,
        "criteria_version": CRITERIA_VERSION,
        "batch": {
            "batch_id": getattr(args, "batch_id", "") or None,
            "candidate_id": getattr(args, "candidate_id", "") or None,
        },
        **res,
        "window_usage": {
            "window": WINDOW_KEY,
            "k": k,
            "note": wu.usage_note(UNIT, WINDOW_KEY, k),
        },
        "provenance": pv.build(
            args,
            unit=UNIT,
            criteria_version=CRITERIA_VERSION,
            pre_reg_doc=RESEARCH_DIR / "R54_amv_two_day_judgment.md",
            data_last_date=last,
        ),
    }


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="R54 R53 判定段验证（两日翻多 × B1；判定段 2017~2021 只读一次，走攒批协议；快照模式拒跑）"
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
        help="每股加载根数（缺省 = load_window.resolve_count 按判定段起点推算）",
    )
    ap.add_argument(
        "--warm-procs",
        type=int,
        default=0,
        help="逐票进程并行路数（建议 = 物理核数 − 2；不进冻结哈希）",
    )
    ap.add_argument(
        "--n-random", type=int, default=N_RANDOM, help="随机臂数（预注册 200）"
    )
    ap.add_argument(
        "--n-boot",
        type=int,
        default=N_BOOT,
        help="段簇重抽次数（描述性区间，预注册 2000）",
    )
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tag", default="r54_v1")
    ap.add_argument("--out-dir", default=str(LOGS / "amv_two_day_judgment"))
    ap.add_argument("--batch-id", default="", help="判定段批次号（攒批协议）")
    ap.add_argument("--candidate-id", default="", help="批内候选 id")
    ap.add_argument(
        "--print-config-hash",
        action="store_true",
        help="打印冻结配置指纹后退出（不碰数据）",
    )
    return ap


def main(argv: Optional[list[str]] = None, **inj: Any) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = _build_parser().parse_args(argv)
    args.cmdline = " ".join(sys.argv if argv is None else [TOOL, *argv])
    if args.print_config_hash:
        from custos.research import judgment_batch as jb  # noqa: PLC0415

        return jb.print_config_hash_and_exit(args, TOOL)
    try:
        rep = run_study(args, **inj)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir) / f"_amv_two_day_judgment__{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(rep, ensure_ascii=False, indent=2, default=str, allow_nan=True),
        encoding="utf-8",
    )
    print(
        f"[R54] Δ={rep['delta']} 池 {rep['random_pool']['pool_n']} 判定线 "
        f"{(rep['line'] or {}).get('threshold')} C1={rep['C1']} C2={rep['C2']} C3={rep['C3']} ⇒ {rep['verdict']}"
    )
    print(f"[OK] 写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
