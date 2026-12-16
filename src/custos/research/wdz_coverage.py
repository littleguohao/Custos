# -*- coding: utf-8 -*-
"""R55 / TODO #134：WDZ 历史五分钟线覆盖普查（只列证券，不解 K 线价格）。

回答 R55 功效估算的前提：WDZ 每年有多少只 A 股个股的五分钟线、覆盖几个月、
占 vipdoc 日线当年在市个股的比例，挖掘 A / 判定段 / 挖掘 B 各覆盖多少。

只读：逐文件解密解压后只走段头（证券名、段长、段首记录日期），不解价格、不算收益，
与 ``data_coverage_probe`` 同口径不登记 window_usage。覆盖月份触及前向 holdout
（≥2026-09）的文件整个跳过。单个文件解不开 ⇒ 记进 errors 继续；最终有 errors ⇒
照常写产物、退出码 1；0 个文件解开 ⇒ 退出码 2、不写产物。

用法（生产机）::

    uv run python -m custos.research wdz_coverage --wdz-root <WDZ 根> \\
        --sky-file <密钥文件> --tdx-root <通达信根> --tag wdz_cov_v1
    uv run python -m custos.research result_digest wdz_coverage \\
        artifacts/logs/wdz_coverage__wdz_cov_v1.json --tag wdz_cov_v1 --write --backfill
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

from custos.core.code_utils import is_ashare_stock
from custos.datasource.local_tdx.wdz_history import (
    WdzError,
    file_period,
    scan_wdz_file,
)
from custos.research import load_window as _lw
from custos.research import provenance as _provenance

#: 覆盖月份 ≥ 该月的文件含 holdout 日，整个跳过（单源 = FORWARD_HOLDOUT_START）。
HOLDOUT_MONTH = _lw.FORWARD_HOLDOUT_START[:7].replace("-", "")

SEGMENTS = {
    "mining_a": _lw.SEG_MINING_A,
    "judgment": _lw.SEG_JUDGMENT,
    "mining_b": _lw.SEG_MINING_B,
}

#: 每年列出的「vipdoc 在市但 WDZ 没有」示例代码数
MISSING_EXAMPLES = 10


def stock_key(symbol: str) -> Optional[str]:
    """WDZ 证券名（``SH600000``）→ 个股键；非沪深京 A 股个股 ⇒ None。"""
    s = str(symbol).strip().upper()
    market, code = s[:2], s[2:]
    if market not in {"SH", "SZ", "BJ"}:
        return None
    return s if is_ashare_stock(f"{code}.{market}") else None


def _months(period: tuple[str, str]) -> list[str]:
    start = pd.Period(f"{period[0][:4]}-{period[0][4:]}", freq="M")
    end = pd.Period(f"{period[1][:4]}-{period[1][4:]}", freq="M")
    return [p.strftime("%Y%m") for p in pd.period_range(start, end, freq="M")]


def scan_root(
    root: Path, sky_file: Optional[str], *, quiet: bool = False
) -> dict[str, Any]:
    """普查目录下全部 WDZ 五分钟文件：逐文件摘要 + 每年个股集合与覆盖月份。"""
    files: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    year_stocks: dict[int, set[str]] = {}
    year_months: dict[int, set[str]] = {}
    paths = sorted(root.rglob("*.wdz"))
    for number, path in enumerate(paths, 1):
        rel = path.relative_to(root).as_posix()
        period = file_period(path.name)
        if period is None:
            skipped.append({"file": rel, "reason": "文件名不是 WDZ 五分钟命名"})
            continue
        if period[1] >= HOLDOUT_MONTH:
            skipped.append({"file": rel, "reason": "覆盖月份触及前向 holdout"})
            continue
        began = time.time()
        try:
            scanned = scan_wdz_file(path, sky_file=sky_file)
        except (WdzError, OSError) as exc:
            errors.append({"file": rel, "error": str(exc)})
            continue
        stocks = {}
        for symbol, info in scanned["symbols"].items():
            key = stock_key(symbol)
            if key is not None:
                stocks[key] = info
        firsts = [i["first_date"] for i in stocks.values() if i["first_date"]]
        lasts = [
            i["last_section_date"] for i in stocks.values() if i["last_section_date"]
        ]
        months = _months(period)
        for month in months:
            year = int(month[:4])
            year_stocks.setdefault(year, set()).update(stocks)
            year_months.setdefault(year, set()).add(month)
        files.append(
            {
                "file": rel,
                "period": f"{period[0]}-{period[1]}",
                "bytes": scanned["bytes"],
                "version": scanned["version"],
                "blocks": scanned["blocks"],
                "n_symbols": len(scanned["symbols"]),
                "n_stocks": len(stocks),
                "first_date": min(firsts) if firsts else None,
                "last_section_date": max(lasts) if lasts else None,
                "seconds": round(time.time() - began, 2),
            }
        )
        if not quiet:
            print(
                f"[wdz] {number}/{len(paths)} {rel}：个股 {len(stocks)}",
                file=sys.stderr,
            )
    return {
        "files": files,
        "skipped": skipped,
        "errors": errors,
        "year_stocks": year_stocks,
        "year_months": year_months,
    }


def vipdoc_year_stocks(tdx_root: Path) -> dict[int, set[str]]:
    """vipdoc 日线每年在市（该年 ≥1 根）的个股键集合；口径 = data_coverage_probe。"""
    from custos.research import data_coverage_probe as dcp  # noqa: PLC0415
    from custos.research import universe as _universe  # noqa: PLC0415

    rows = dcp.scan_vipdoc(tdx_root, min_bars=_universe.UNIVERSE_MIN_BARS, quiet=True)[
        "stocks"
    ]
    out: dict[int, set[str]] = {}
    for row in rows:
        key = f"{row['market'].upper()}{row['code']}"
        for year in row["years"]:
            out.setdefault(int(year), set()).add(key)
    return out


def yearly_rows(
    year_stocks: dict[int, set[str]],
    year_months: dict[int, set[str]],
    vipdoc: Optional[dict[int, set[str]]],
) -> list[dict[str, Any]]:
    rows = []
    for year in sorted(year_stocks):
        wdz = year_stocks[year]
        row: dict[str, Any] = {
            "year": year,
            "months": len(year_months.get(year, ())),
            "n_wdz": len(wdz),
            "n_vipdoc": None,
            "n_both": None,
            "ratio": None,
            "n_wdz_only": None,
            "missing_examples": None,
        }
        if vipdoc is not None:
            daily = vipdoc.get(year, set())
            both = wdz & daily
            row.update(
                {
                    "n_vipdoc": len(daily),
                    "n_both": len(both),
                    "ratio": round(len(both) / len(daily), 4) if daily else None,
                    "n_wdz_only": len(wdz - daily),
                    "missing_examples": sorted(daily - wdz)[:MISSING_EXAMPLES],
                }
            )
        rows.append(row)
    return rows


def segment_rows(yearly: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, (start, end) in SEGMENTS.items():
        lo, hi = int(start[:4]), int(end[:4])
        part = [r for r in yearly if lo <= r["year"] <= hi]
        ratios = [r["ratio"] for r in part if r["ratio"] is not None]
        out[name] = {
            "years_total": hi - lo + 1,
            "years_with_data": len(part),
            "full_years": sum(r["months"] == 12 for r in part),
            "n_wdz_min": min((r["n_wdz"] for r in part), default=None),
            "n_wdz_max": max((r["n_wdz"] for r in part), default=None),
            "ratio_min": min(ratios) if ratios else None,
            "ratio_max": max(ratios) if ratios else None,
        }
    return out


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wdz-root", default="artifacts/cache/wdz_history")
    ap.add_argument(
        "--sky-file", default="", help="WDZ 密钥文件；也可用 CUSTOS_WDZ_SKY_FILE"
    )
    ap.add_argument(
        "--tdx-root",
        default="",
        help="通达信根目录；给了才算「占 vipdoc 当年在市个股」的比例",
    )
    ap.add_argument("--tag", default="wdz_cov_v1")
    ap.add_argument(
        "--out", default="", help="默认 artifacts/logs/wdz_coverage__<tag>.json"
    )
    ap.add_argument("--quiet", action="store_true")
    return ap


def run(args: Any) -> tuple[int, Optional[dict[str, Any]]]:
    root = Path(args.wdz_root)
    if not root.is_dir():
        print(f"[FAIL] WDZ 根目录不存在: {root}", file=sys.stderr)
        return 2, None
    vipdoc = None
    if args.tdx_root:
        from custos.datasource.local_tdx import local_tdx_data  # noqa: PLC0415

        try:
            local_tdx_data._assert_tdx_root(Path(args.tdx_root))
        except Exception as exc:  # noqa: BLE001 — 配错=护栏非零退出（不落盘）
            print(f"[FAIL] {exc}", file=sys.stderr)
            return 2, None
        vipdoc = vipdoc_year_stocks(Path(args.tdx_root))
    scanned = scan_root(root, args.sky_file or None, quiet=args.quiet)
    for item in scanned["errors"]:
        print(f"[ERR] {item['file']}: {item['error']}", file=sys.stderr)
    if not scanned["files"]:
        print("[FAIL] 空结果护栏：0 个 WDZ 文件解开——不写产物", file=sys.stderr)
        return 2, None
    yearly = yearly_rows(scanned["year_stocks"], scanned["year_months"], vipdoc)
    lasts = [f["last_section_date"] for f in scanned["files"] if f["last_section_date"]]
    args.cmdline = " ".join(sys.argv)
    payload = {
        "generated_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(),
        "kind": "wdz_coverage",
        "tag": args.tag,
        "holdout_month": HOLDOUT_MONTH,
        "n_files": len(scanned["files"]) + len(scanned["errors"]),
        "n_scanned": len(scanned["files"]),
        "files": scanned["files"],
        "skipped": scanned["skipped"],
        "errors": scanned["errors"],
        "yearly": yearly,
        "segments": segment_rows(yearly),
        "provenance": _provenance.build(
            args, unit="R55", data_last_date=max(lasts) if lasts else None
        ),
    }
    out = (
        Path(args.out)
        if args.out
        else Path("artifacts/logs") / f"wdz_coverage__{args.tag}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 写出 {out}")
    print(f"{'年':<6}{'月数':>4}{'WDZ个股':>9}{'vipdoc':>8}{'交集':>7}{'占比':>8}")
    for row in yearly:
        ratio = "-" if row["ratio"] is None else f"{row['ratio']:.1%}"
        print(
            f"{row['year']:<6}{row['months']:>4}{row['n_wdz']:>9}"
            f"{row['n_vipdoc'] if row['n_vipdoc'] is not None else '-':>8}"
            f"{row['n_both'] if row['n_both'] is not None else '-':>7}{ratio:>8}"
        )
    if scanned["errors"]:
        print(
            f"[WARN] {len(scanned['errors'])} 个文件解不开，见产物 errors",
            file=sys.stderr,
        )
        return 1, payload
    return 0, payload


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    code, _ = run(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
