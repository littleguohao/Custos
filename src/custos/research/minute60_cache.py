# -*- coding: utf-8 -*-
"""R55 / TODO #134：60 分钟线研究缓存（只服务研究回测，不服务 live）。

构建（生产机一次）::

    uv run python -m custos.research minute60_cache --wdz-root <WDZ 根> --sky-file <密钥文件> \\
        --tdx-root <通达信根> --procs <物理核数-2> --tag m60_v1
    uv run python -m custos.research result_digest minute60_cache \\
        artifacts/logs/minute60_cache__m60_v1.json --tag m60_v1 --write --backfill

数据口径（R55 预注册「数据与窗口」节写死）：

- 挖掘 A：WDZ 2000-01-01~2016-12-31；挖掘 B：WDZ 2022-01-01~2024-12-31，拼接通达信 ``.lc5``
  2025-01-01~2026-09-04（**重叠期比对通过才拼**，否则挖掘 B 止于 2024-12-31）。
- 覆盖月份与判定段（2017-01~2021-12）相交、或触及前向 holdout（≥2026-09）的 WDZ 文件**不打开**；
  ``.lc5`` 读入后立即截掉 2026-09-05 及以后的根。缓存里不存判定段与 holdout 的任何一根。
- 只收沪深 A 股个股（北交所 WDZ 无数据）；存**未复权** 60 分钟根（``n5`` = 合成用的 5 分钟根数，
  ``src`` 1 = WDZ、2 = lc5），复权在读取侧按同日日线因子（收盘 / 未复权收盘）换算，与日线同一基准。
- 拼接比对：重叠期（lc5 首日起的 WDZ 2024 年与 2025-06）两边都是 12 根 5 分钟线的 60 分钟根，
  OHLC 四价差均 ≤ ``PRICE_TOL`` 记一致；一致率 ≥ ``MATCH_MIN``、比对根数 ≥ ``OVERLAP_MIN_BARS``、
  且 2024-12 有 WDZ 数据的个股中 lc5 首日 ≤ 2025-01-02 的比例 ≥ ``COVER_MIN`` ⇒ 通过。

缓存目录（默认 ``artifacts/cache/minute60/``）：``manifest.json`` + ``<段>/<证券>.npz``。
``manifest.code_sha`` = 构建所用三份源码（本文件、``wdz_history``、``minute_bars``）摘要；读取侧不一致即拒用。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
import pandas as pd

from custos.datasource.local_tdx import minute_bars as mb
from custos.datasource.local_tdx import wdz_history as wh
from custos.research import load_window as lw

CACHE_FORMAT = 1
DEFAULT_DIR = Path("artifacts/cache/minute60")
#: 段 → WDZ 取数日期闭区间（YYYYMMDD）
WDZ_RANGE = {"mining_a": (20000101, 20161231), "mining_b": (20220101, 20241231)}
#: 判定段月份（与之相交的文件不打开）
JUDGMENT_MONTHS = (201701, 202112)
HOLDOUT_CAP = int(lw.SEG_MINING_B[1].replace("-", ""))  # 20260904
#: 覆盖月份 ≥ 该月的文件含 holdout 日（单源 = FORWARD_HOLDOUT_START）
HOLDOUT_MONTH = int(lw.FORWARD_HOLDOUT_START[:7].replace("-", ""))  # 202609
LC5_RANGE = (20250101, HOLDOUT_CAP)
#: 拼接比对只用这些 WDZ 月份（lc5 首日之后的部分）
SPLICE_WDZ_MONTHS = (202401, 202506)
PRICE_TOL = 0.0101  # 1 个最小价位（0.01 元）+ 浮点误差
MATCH_MIN = 0.99
OVERLAP_MIN_BARS = 10000
COVER_MIN = 0.90
COVER_BY = 20250102
SRC_WDZ, SRC_LC5 = 1, 2
_CODE_FILES = (
    "research/minute60_cache.py",
    "datasource/local_tdx/wdz_history.py",
    "datasource/local_tdx/minute_bars.py",
)


def code_sha() -> str:
    from custos.core import code_freeze  # noqa: PLC0415

    root = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for rel in _CODE_FILES:
        h.update(rel.encode())
        h.update(code_freeze.read_source(root / rel).encode("utf-8"))
    return h.hexdigest()[:16]


def stock_symbol(symbol: str) -> bool:
    """沪深 A 股个股（WDZ / lc5 证券名 ``SH600000``）。"""
    from custos.research.wdz_coverage import stock_key  # noqa: PLC0415

    return symbol[:2] in {"SH", "SZ"} and stock_key(symbol) is not None


def _months_overlap(period: tuple[str, str], lo: int, hi: int) -> bool:
    return int(period[0]) <= hi and int(period[1]) >= lo


# ---------------------------------------------------------------------------
# 读 WDZ 文件（worker）
# ---------------------------------------------------------------------------


def wdz_file_60m(
    path: str, sky_file: Optional[str], lo: int, hi: int
) -> dict[str, dict[str, np.ndarray]]:
    """一个 WDZ 文件 → {证券: 60 分钟根}，只留 [lo, hi] 日期内的沪深个股。"""
    parts: dict[str, list[dict[str, np.ndarray]]] = {}
    for _blk, symbol, cols in wh.iter_wdz_sections(
        path, stock_symbol, sky_file=sky_file
    ):
        if not cols["date"]:
            continue
        date, minute = wh.wall_date_minute(cols["date"])
        keep = (date >= lo) & (date <= hi)
        if not keep.any():
            continue
        parts.setdefault(symbol, []).append(
            mb.reduce_60m(
                date[keep],
                minute[keep],
                *(
                    np.asarray(cols[k], float)[keep]
                    for k in ("open", "high", "low", "close", "volume", "amount")
                ),
            )
        )
    return {s: mb.concat_60m(p) for s, p in parts.items()}


def _job(
    args: tuple[str, Optional[str], int, int],
) -> tuple[str, dict[str, dict[str, np.ndarray]], float]:
    began = time.time()
    return args[0], wdz_file_60m(*args), time.time() - began


def lc5_60m(
    tdx_root: Path, symbol: str, lo: int, hi: int
) -> Optional[dict[str, np.ndarray]]:
    path = mb.lc5_path(tdx_root, symbol)
    if not path.is_file():
        return None
    raw = mb.read_lc5(path)
    keep = (raw["date"] >= lo) & (raw["date"] <= min(hi, HOLDOUT_CAP))
    if not keep.any():
        return None
    return mb.reduce_60m(
        *(
            raw[k][keep]
            for k in (
                "date",
                "minute",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
            )
        )
    )


def lc5_symbols(tdx_root: Path) -> list[str]:
    out = []
    for mkt in ("sh", "sz"):
        d = Path(tdx_root) / "vipdoc" / mkt / "fzline"
        if d.is_dir():
            out += [f"{mkt.upper()}{p.stem[2:]}" for p in sorted(d.glob(f"{mkt}*.lc5"))]
    return [s for s in out if stock_symbol(s)]


# ---------------------------------------------------------------------------
# 拼接比对
# ---------------------------------------------------------------------------


def splice_compare(
    wdz: dict[str, np.ndarray], lc5: dict[str, np.ndarray]
) -> tuple[int, int]:
    """同一证券的 WDZ 与 lc5 60 分钟根：两边都满 12 根 5 分钟线的同键根数、其中 OHLC 一致的根数。"""
    if not len(wdz.get("date", ())) or not len(lc5.get("date", ())):
        return 0, 0
    kw = wdz["date"].astype(np.int64) * 10 + wdz["session"]
    kl = lc5["date"].astype(np.int64) * 10 + lc5["session"]
    common, iw, il = np.intersect1d(kw, kl, return_indices=True)
    if not len(common):
        return 0, 0
    full = (wdz["n5"][iw] == 12) & (lc5["n5"][il] == 12)
    iw, il = iw[full], il[full]
    agree = np.ones(len(iw), dtype=bool)
    for k in ("open", "high", "low", "close"):
        agree &= np.abs(wdz[k][iw] - lc5[k][il]) <= PRICE_TOL
    return int(len(iw)), int(agree.sum())


def splice_verdict(
    n_compared: int, n_agree: int, n_cover_base: int, n_covered: int
) -> dict[str, Any]:
    match = n_agree / n_compared if n_compared else None
    cover = n_covered / n_cover_base if n_cover_base else None
    ok = bool(
        n_compared >= OVERLAP_MIN_BARS
        and match is not None
        and match >= MATCH_MIN
        and cover is not None
        and cover >= COVER_MIN
    )
    return {
        "pass": ok,
        "n_compared": n_compared,
        "n_agree": n_agree,
        "match_rate": None if match is None else round(match, 5),
        "n_cover_base": n_cover_base,
        "n_covered": n_covered,
        "cover_rate": None if cover is None else round(cover, 5),
        "rule": (
            f"比对根数 ≥{OVERLAP_MIN_BARS} 且 OHLC 差 ≤{PRICE_TOL} 的一致率 ≥{MATCH_MIN}，"
            f"且 2024-12 有 WDZ 数据的个股中 lc5 首日 ≤{COVER_BY} 的比例 ≥{COVER_MIN}"
        ),
    }


# ---------------------------------------------------------------------------
# 构建
# ---------------------------------------------------------------------------


def _select_files(
    root: Path, lo_m: int, hi_m: int
) -> tuple[list[Path], list[dict[str, str]]]:
    take, skipped = [], []
    for path in sorted(root.rglob("*.wdz")):
        period = wh.file_period(path.name)
        if period is None or not _months_overlap(period, lo_m, hi_m):
            continue
        rel = path.relative_to(root).as_posix()
        if _months_overlap(period, *JUDGMENT_MONTHS):
            skipped.append({"file": rel, "reason": "覆盖月份与判定段相交，不打开"})
        elif int(period[1]) >= HOLDOUT_MONTH:
            skipped.append({"file": rel, "reason": "覆盖月份触及前向 holdout，不打开"})
        else:
            take.append(path)
    return take, skipped


def _run_files(
    files: list[Path], sky: Optional[str], lo: int, hi: int, procs: int, quiet: bool
) -> tuple[dict[str, list[dict[str, np.ndarray]]], list[dict[str, Any]]]:
    acc: dict[str, list[dict[str, np.ndarray]]] = {}
    info: list[dict[str, Any]] = []
    jobs = [(str(p), sky, lo, hi) for p in files]
    if procs > 1 and len(jobs) > 1:
        from concurrent.futures import ProcessPoolExecutor  # noqa: PLC0415

        with ProcessPoolExecutor(procs) as ex:
            results = ex.map(_job, jobs)
            for k, (name, res, sec) in enumerate(results, 1):
                _collect(acc, info, name, res, sec, k, len(jobs), quiet)
    else:
        for k, job in enumerate(jobs, 1):
            name, res, sec = _job(job)
            _collect(acc, info, name, res, sec, k, len(jobs), quiet)
    return acc, info


def _collect(
    acc: dict[str, list[dict[str, np.ndarray]]],
    info: list[dict[str, Any]],
    name: str,
    res: dict[str, dict[str, np.ndarray]],
    sec: float,
    k: int,
    n: int,
    quiet: bool,
) -> None:
    for s, bars in res.items():
        acc.setdefault(s, []).append(bars)
    info.append(
        {"file": Path(name).name, "symbols": len(res), "seconds": round(sec, 1)}
    )
    if not quiet:
        print(f"[m60] {k}/{n} {Path(name).name}：{len(res)} 只", file=sys.stderr)


def _write_seg(
    out_dir: Path, seg: str, bars: dict[str, dict[str, np.ndarray]]
) -> dict[str, Any]:
    d = out_dir / seg
    d.mkdir(parents=True, exist_ok=True)
    n_bars = n_short = 0
    for s, b in bars.items():
        if not len(b["date"]):
            continue
        np.savez_compressed(
            d / f"{s}.npz",
            date=b["date"].astype(np.int32),
            session=b["session"].astype(np.int8),
            open=b["open"].astype(np.float32),
            high=b["high"].astype(np.float32),
            low=b["low"].astype(np.float32),
            close=b["close"].astype(np.float32),
            volume=b["volume"].astype(np.float64),
            amount=b["amount"].astype(np.float64),
            n5=b["n5"].astype(np.int16),
            src=b["src"].astype(np.int8),
        )
        n_bars += len(b["date"])
        n_short += int((b["n5"] < 12).sum())
    return {"n_symbols": len(bars), "n_bars": n_bars, "n_short_bars": n_short}


def _with_src(b: dict[str, np.ndarray], src: int) -> dict[str, np.ndarray]:
    return {**b, "src": np.full(len(b["date"]), src, dtype=np.int8)}


def _cat(a: dict[str, np.ndarray], b: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    return {k: np.concatenate([a[k], b[k]]) for k in a}


def build(args: Any) -> tuple[int, Optional[dict[str, Any]]]:
    root = Path(args.wdz_root)
    if not root.is_dir():
        print(f"[FAIL] WDZ 根目录不存在: {root}", file=sys.stderr)
        return 2, None
    out_dir = Path(args.out_dir)
    sky = args.sky_file or None
    procs = int(args.procs or 0)
    manifest: dict[str, Any] = {
        "format": CACHE_FORMAT,
        "code_sha": code_sha(),
        "built_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(),
        "holdout_cap": HOLDOUT_CAP,
        "segments": {},
        "skipped_files": [],
        "files": {},
    }
    # 挖掘 A
    a_lo, a_hi = WDZ_RANGE["mining_a"]
    files, skipped = _select_files(root, a_lo // 100, a_hi // 100)
    manifest["skipped_files"] += skipped
    acc, info = _run_files(files, sky, a_lo, a_hi, procs, args.quiet)
    bars_a = {s: _with_src(mb.concat_60m(p), SRC_WDZ) for s, p in acc.items()}
    del acc
    manifest["files"]["mining_a"] = info
    manifest["segments"]["mining_a"] = {
        "range": [a_lo, a_hi],
        "lc5": False,
        **_write_seg(out_dir, "mining_a", bars_a),
    }
    del bars_a
    # 挖掘 B：WDZ 部分 + 比对用月份
    b_lo, b_hi = WDZ_RANGE["mining_b"]
    files, skipped = _select_files(root, b_lo // 100, SPLICE_WDZ_MONTHS[1])
    manifest["skipped_files"] += skipped
    acc, info = _run_files(
        files, sky, b_lo, SPLICE_WDZ_MONTHS[1] * 100 + 31, procs, args.quiet
    )
    manifest["files"]["mining_b"] = info
    wdz_b = {s: mb.concat_60m(p) for s, p in acc.items()}
    del acc
    tdx = Path(args.tdx_root) if args.tdx_root else None
    lc5: dict[str, dict[str, np.ndarray]] = {}
    splice: dict[str, Any]
    if tdx is None:
        splice = {"pass": False, "reason": "未给 --tdx-root，lc5 不参与"}
    else:
        n_cmp = n_ok = n_base = n_cov = 0
        names = sorted(set(lc5_symbols(tdx)) | set(wdz_b))
        for s in names:
            got = lc5_60m(tdx, s, SPLICE_WDZ_MONTHS[0] * 100 + 1, LC5_RANGE[1])
            w = wdz_b.get(s)
            if (
                w is not None
                and ((w["date"] >= 20241201) & (w["date"] <= 20241231)).any()
            ):
                n_base += 1
                n_cov += int(got is not None and int(got["date"].min()) <= COVER_BY)
            if got is None:
                continue
            if w is not None:
                c, ok = splice_compare(w, got)
                n_cmp, n_ok = n_cmp + c, n_ok + ok
            keep = got["date"] >= LC5_RANGE[0]
            if keep.any():
                lc5[s] = {k: v[keep] for k, v in got.items()}
        splice = splice_verdict(n_cmp, n_ok, n_base, n_cov)
    manifest["splice"] = splice
    bars_b: dict[str, dict[str, np.ndarray]] = {}
    for s, w in wdz_b.items():
        keep = w["date"] <= b_hi
        if keep.any():
            bars_b[s] = _with_src({k: v[keep] for k, v in w.items()}, SRC_WDZ)
    if splice["pass"]:
        for s, got in lc5.items():
            part = _with_src(got, SRC_LC5)
            bars_b[s] = _cat(bars_b[s], part) if s in bars_b else part
    manifest["segments"]["mining_b"] = {
        "range": [b_lo, LC5_RANGE[1] if splice["pass"] else b_hi],
        "lc5": bool(splice["pass"]),
        **_write_seg(out_dir, "mining_b", bars_b),
    }
    if not any(v["n_bars"] for v in manifest["segments"].values()):
        print("[FAIL] 空结果护栏：0 根 60 分钟线——不写 manifest", file=sys.stderr)
        return 2, None
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0, manifest


# ---------------------------------------------------------------------------
# 读取（研究终端用）
# ---------------------------------------------------------------------------


def read_manifest(cache_dir: Path) -> dict[str, Any]:
    """读 manifest 并核对格式与源码摘要；不一致 ⇒ RuntimeError（缓存须由当前代码重建）。"""
    path = Path(cache_dir) / "manifest.json"
    if not path.is_file():
        raise RuntimeError(f"60 分钟缓存不存在: {path}（先跑 minute60_cache）")
    man = json.loads(path.read_text(encoding="utf-8"))
    if man.get("format") != CACHE_FORMAT:
        raise RuntimeError(
            f"60 分钟缓存格式 {man.get('format')} ≠ {CACHE_FORMAT}，须重建"
        )
    if man.get("code_sha") != code_sha():
        raise RuntimeError(
            f"60 分钟缓存由不同代码构建（{man.get('code_sha')} ≠ {code_sha()}），须重建"
        )
    return man


def load_symbol(
    cache_dir: Path, seg: str, symbol: str
) -> Optional[dict[str, np.ndarray]]:
    path = Path(cache_dir) / seg / f"{symbol}.npz"
    if not path.is_file():
        return None
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


Loader = Callable[[str, str], Optional[dict[str, np.ndarray]]]


def summary_payload(args: Any, manifest: dict[str, Any]) -> dict[str, Any]:
    from custos.research import provenance as _provenance  # noqa: PLC0415

    segs = manifest["segments"]
    last = max(v["range"][1] for v in segs.values())
    return {
        "generated_at": manifest["built_at"],
        "kind": "minute60_cache",
        "tag": args.tag,
        "code_sha": manifest["code_sha"],
        "segments": segs,
        "splice": manifest["splice"],
        "skipped_files": manifest["skipped_files"],
        "n_files": {k: len(v) for k, v in manifest["files"].items()},
        "provenance": _provenance.build(
            args,
            unit="R55",
            data_last_date=f"{str(last)[:4]}-{str(last)[4:6]}-{str(last)[6:]}",
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wdz-root", default="artifacts/cache/wdz_history")
    ap.add_argument(
        "--sky-file", default="", help="WDZ 密钥文件；也可用 CUSTOS_WDZ_SKY_FILE"
    )
    ap.add_argument(
        "--tdx-root",
        default="",
        help="通达信根目录（lc5 拼接；不给 ⇒ 挖掘 B 止于 2024-12-31）",
    )
    ap.add_argument("--out-dir", default=str(DEFAULT_DIR))
    ap.add_argument(
        "--procs", type=int, default=0, help="逐文件进程并行路数（建议 = 物理核数 − 2）"
    )
    ap.add_argument("--tag", default="m60_v1")
    ap.add_argument(
        "--summary", default="", help="默认 artifacts/logs/minute60_cache__<tag>.json"
    )
    ap.add_argument("--quiet", action="store_true")
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    args = build_parser().parse_args(argv)
    args.cmdline = " ".join(sys.argv if argv is None else ["minute60_cache", *argv])
    try:
        code, manifest = build(args)
    except wh.WdzError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    if manifest is None:
        return code
    payload = summary_payload(args, manifest)
    out = (
        Path(args.summary)
        if args.summary
        else Path("artifacts/logs") / f"minute60_cache__{args.tag}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    sp = manifest["splice"]
    print(f"[OK] 缓存 {args.out_dir}；摘要 {out}")
    for seg, v in manifest["segments"].items():
        print(
            f"  {seg}: {v['n_symbols']} 只 / {v['n_bars']} 根（不足 12 根 5 分钟的 {v['n_short_bars']}），止于 {v['range'][1]}，lc5={v['lc5']}"
        )
    print(
        f"  拼接比对: pass={sp.get('pass')} 一致率={sp.get('match_rate')} 比对根数={sp.get('n_compared')} 覆盖率={sp.get('cover_rate')}"
    )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
