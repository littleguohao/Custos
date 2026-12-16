# -*- coding: utf-8 -*-
"""R55 / TODO #134：60 分钟定义校准探针（只读，不是回测终端）。

工作链：WDZ 按需解码 → 标准 5 分钟标签合成 60 分钟 → 现有权息前复权 →
现有 indicators 的 BBI / KDJ → 抽「成立」与「参数边界」案例出交互图集。

只读挖掘 A / B；不读 2017~2021 判定段，不读前向 holdout，不跑交易、不算收益、
不调用 criteria_kit / rdd / cost_sensitivity（本工具不产生研究判据，故这些条款不适用）。
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd

from custos.core.code_utils import market_of
from custos.core.indicators import bbi_series, kdj_series
from custos.datasource.local_tdx.adjust_factors import apply_qfq, get_xdxr
from custos.datasource.local_tdx.wdz_history import load_wdz_month, to_60m
from custos.research import load_window as _lw
from custos.research import provenance as _provenance
from custos.research import universe as _universe

SAMPLE_DEFAULT = "2015-06,2016-02,2016-03,2024-02,2024-06,2025-06"
EARLY_CODES = ("600000",)
CALIB_CODES = ("600000", "000001", "600036", "601318", "600519", "300750")


def full_symbol(code: str) -> str:
    market = market_of(code)
    if not market:
        raise ValueError(f"无法识别交易所: {code}")
    return market + code


def month_file(root: Path, year_month: str) -> Path:
    year = int(year_month[:4])
    directory = (
        "2000-2010"
        if year <= 2010
        else "2011-2015"
        if year <= 2015
        else "2016-2020"
        if year <= 2020
        else str(year)
    )
    compact = year_month.replace("-", "")
    direct = root / directory / f"wstock_SHSZ_{compact}_5Min.wdz"
    if direct.is_file():
        return direct
    candidates = []
    for path in sorted((root / directory).glob("wstock_SHSZ_*_5Min.wdz")):
        match = re.fullmatch(
            r"wstock_SHSZ_(\d{4})(\d{2})?(?:-(\d{4})(\d{2})?)?_5Min\.wdz",
            path.name,
        )
        if not match:
            continue
        start = f"{match.group(1)}{match.group(2) or '01'}"
        end = f"{match.group(3) or match.group(1)}{match.group(4) or match.group(2) or '12'}"
        if start <= compact <= end:
            candidates.append(path)
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise FileNotFoundError(f"找不到 {year_month} 的 WDZ 文件: {direct}")
    raise RuntimeError(f"{year_month} 有多个同名候选文件，拒绝猜测: {candidates}")


def enrich_60m(frame: pd.DataFrame, events: list[dict[str, Any]]) -> pd.DataFrame:
    """现有 60 分钟合成 / 前复权 / BBI / KDJ 的唯一调用链。"""
    out = apply_qfq(to_60m(frame), events)
    out["bbi"] = bbi_series(out["close"].astype(float))
    _, _, out["j"] = kdj_series(out)
    return out


def find_cases(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """成立与参数边界候选，不用收益挑选。"""
    rows: list[dict[str, Any]] = []
    if len(frame) < 3:
        return rows
    c = frame["close"].to_numpy(float)
    h = frame["high"].to_numpy(float)
    b = frame["bbi"].to_numpy(float)
    j = frame["j"].to_numpy(float)
    dates = frame["datetime"].astype(str).to_numpy()
    for i in range(1, len(frame) - 1):
        if not np.isfinite(b[i - 1 : i + 2]).all():
            continue
        up = c[i - 1] <= b[i - 1] and c[i] > b[i] and c[i + 1] >= b[i + 1]
        pressure = h[i] >= b[i] * 0.99 and c[i] < b[i] and c[i + 1] < c[i]
        up_boundary = (
            not up and c[i - 1] <= b[i - 1] and c[i] > b[i] and c[i + 1] < b[i + 1]
        )
        pressure_boundary = (
            not pressure and h[i] >= b[i] * 0.98 and h[i] < b[i] * 0.99 and c[i] < b[i]
        )
        if up or pressure:
            kind, pattern = "hit", "上穿站稳" if up else "BBI受压"
        elif up_boundary or pressure_boundary:
            kind, pattern = "boundary", "上穿后未站稳" if up_boundary else "BBI受压边界"
        else:
            continue
        rows.append(
            {
                "index": i,
                "kind": kind,
                "pattern": pattern,
                "datetime": dates[i],
                "close": c[i],
                "bbi": b[i],
                "j": j[i],
                "next_close": c[i + 1],
                "next_bbi": b[i + 1],
            }
        )
    return rows


def _evenly(rows: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    if len(rows) <= n:
        return rows
    indices = np.linspace(0, len(rows) - 1, n, dtype=int)
    return [rows[int(i)] for i in sorted(set(indices))]


def chart_payload(frame: pd.DataFrame, index: int) -> dict[str, Any]:
    lo, hi = max(0, index - 20), min(len(frame), index + 3)
    part = frame.iloc[lo:hi]
    return {
        "dates": part["datetime"]
        .map(lambda value: pd.Timestamp(value).strftime("%Y-%m-%dT%H:%M:%S+08:00"))
        .tolist(),
        "open": part["open"].astype(float).tolist(),
        "high": part["high"].astype(float).tolist(),
        "low": part["low"].astype(float).tolist(),
        "close": part["close"].astype(float).tolist(),
        "volume": part["volume"].astype(float).tolist(),
        "bbi": part["bbi"].astype(float).tolist(),
        "j": part["j"].astype(float).tolist(),
        "event": index - lo,
    }


def chart_script(data: dict[str, Any]) -> str:
    from custos.research import calib_probe as cp  # noqa: PLC0415

    asset = cp.kc_assets()
    if not asset:
        raise RuntimeError("KLineChart 资源缺失或摘要不符")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (
        "<script>"
        + asset.replace("</script", "<\\/script")
        + "</script>"
        + r"""
<script>
const CASES = __PAYLOAD__;
const UP = '#F23645', DN = '#089981';
const nullable = v => Number.isFinite(v) ? v : null;
klinecharts.registerIndicator({
  name: 'CVOL60', shortName: '量', precision: 0,
  figures: [{ key: 'v', title: 'VOL: ', type: 'bar', baseValue: 0,
    styles: ({ data }) => ({ color: data.current && data.current.up ? UP : DN, style: 'fill' }) }],
  calc: rows => rows.map(d => ({ v: d.volume, up: d.close >= d.open }))
});
klinecharts.registerIndicator({
  name: 'CJ60', shortName: 'J', precision: 2,
  figures: [{ key: 'j', title: 'J: ', type: 'line' }, { key: 'l13', title: '13: ', type: 'line' }],
  calc: rows => rows.map(d => ({ j: nullable(d.j), l13: 13 }))
});
klinecharts.registerIndicator({
  name: 'CBBI60', shortName: 'BBI', precision: 3,
  figures: [{ key: 'bbi', title: 'BBI: ', type: 'line', styles: () => ({ color: '#E5A50A', size: 2 }) }],
  calc: rows => rows.map(d => ({ bbi: nullable(d.bbi) }))
});
function draw60(el) {
  const p = CASES[el.dataset.id], box = el.querySelector('.kc');
  if (!p || box.dataset.done) return;
  box.dataset.done = '1';
  const ch = klinecharts.init(box, {styles: {candle: {bar: {
    upColor: UP, downColor: DN, upBorderColor: UP, downBorderColor: DN, upWickColor: UP, downWickColor: DN
  }}}});
  ch.setSymbol({ ticker: p.code, pricePrecision: 2, volumePrecision: 0 });
  ch.setPeriod({ span: 1, type: 'hour' });
  const bars = p.dates.map((d, i) => ({ timestamp: Date.parse(d), open: p.open[i], high: p.high[i],
    low: p.low[i], close: p.close[i], volume: p.volume[i], bbi: p.bbi[i], j: p.j[i] }));
  ch.setDataLoader({ getBars: ({ callback }) => callback(bars, false) });
  ch.createIndicator({ name: 'CVOL60', paneId: 'p_vol' });
  ch.createIndicator({ name: 'CJ60', paneId: 'p_j' });
  ch.createIndicator({ name: 'CBBI60', paneId: 'candle_pane' }, true);
  const event = bars[p.event];
  if (event) {
    const low = Math.min(...p.low), high = Math.max(...p.high);
    ch.createOverlay({ name: 'segment', lock: true,
      points: [{ timestamp: event.timestamp, value: low }, { timestamp: event.timestamp, value: high }],
      styles: { line: { color: '#4C8BF5', size: 1.5, style: 'dashed' } } });
    ch.createOverlay({ name: 'simpleAnnotation', points: [{ timestamp: event.timestamp, value: event.high }],
      extendData: p.pattern, styles: { line: { color: '#4C8BF5' }, text: { backgroundColor: '#4C8BF5', borderColor: '#4C8BF5' } } });
  }
}
const observer60 = new IntersectionObserver(entries => entries.forEach(entry => {
  if (entry.isIntersecting) { draw60(entry.target); observer60.unobserve(entry.target); }
}), { rootMargin: '600px 0px' });
document.querySelectorAll('div.s').forEach(el => observer60.observe(el));
</script>
""".replace("__PAYLOAD__", payload)
    )


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wdz-root", default="artifacts/cache/wdz_history")
    ap.add_argument(
        "--sky-file", default="", help="WDZ 密钥文件；也可用 CUSTOS_WDZ_SKY_FILE"
    )
    ap.add_argument(
        "--samples", default=SAMPLE_DEFAULT, help="逗号分隔 YYYY-MM，仅允许挖掘 A / B"
    )
    ap.add_argument(
        "--codes-file", default="governance/research/minute60_calibration_codes.txt"
    )
    ap.add_argument("--universe-local", action="store_true")
    ap.add_argument("--universe-sample", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--codes", default="")
    ap.add_argument("--per-kind", type=int, default=4, help="成立 / 参数边界各抽多少图")
    ap.add_argument("--tag", default="r55_calib_v1")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--summary", default="")
    return ap


def run(
    args: Any,
    month_loader: Callable[..., dict[str, pd.DataFrame]] = load_wdz_month,
    event_loader: Callable[..., list[dict[str, Any]]] = get_xdxr,
) -> dict[str, Any]:
    codes = _universe.resolve(args, build_parser())
    args.cmdline = " ".join(sys.argv)
    out_dir = (
        Path(args.out_dir)
        if args.out_dir
        else Path("artifacts/reports/calibration") / f"minute60__{args.tag}"
    )
    summary_path = (
        Path(args.summary)
        if args.summary
        else Path("artifacts/logs") / f"minute60_probe__{args.tag}.json"
    )
    samples = [item.strip() for item in str(args.samples).split(",") if item.strip()]
    if not samples:
        raise RuntimeError("空结果护栏：未指定样本月份")
    for ym in samples:
        start = f"{ym}-01"
        end = pd.Period(ym).end_time.strftime("%Y-%m-%d")
        bad = _lw.mining_violation(start, end)
        if bad:
            raise RuntimeError(f"窗口校验失败 {ym}: {bad}")
    coverage: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    data_last_date = None
    for ym in samples:
        start = f"{ym}-01"
        end = pd.Period(ym).end_time.strftime("%Y-%m-%d")
        year = int(ym[:4])
        wanted_bare = EARLY_CODES if year <= 2016 else CALIB_CODES
        wanted = [full_symbol(code) for code in wanted_bare if code in codes]
        if not wanted:
            continue
        path = month_file(Path(args.wdz_root), ym)
        loaded = month_loader(
            path,
            wanted,
            sky_file=args.sky_file or None,
            start=start,
            end=end,
        )
        for symbol, frame in loaded.items():
            enriched = enrich_60m(frame, event_loader(symbol[2:]))
            data_last_date = max(data_last_date or "", str(enriched["date"].max()))
            coverage.append(
                {
                    "sample": ym,
                    "symbol": symbol,
                    "bars_5m": len(frame),
                    "bars_60m": len(enriched),
                    "first": str(frame["datetime"].min()),
                    "last": str(frame["datetime"].max()),
                    "adjust": enriched.attrs.get("adjust"),
                    "adjust_events": enriched.attrs.get("adjust_events"),
                }
            )
            for case in find_cases(enriched):
                case.update({"sample": ym, "symbol": symbol, "frame": enriched})
                candidates.append(case)
    if not coverage:
        raise RuntimeError("空结果护栏：0 段有效 60 分钟数据——不写产物")
    selected: list[dict[str, Any]] = []
    for kind in ("hit", "boundary"):
        pool = [row for row in candidates if row["kind"] == kind]
        selected.extend(_evenly(pool, args.per_kind))
    if not selected:
        raise RuntimeError("空结果护栏：0 个成立 / 参数边界案例——不写产物")
    out_dir.mkdir(parents=True, exist_ok=True)
    chart_data: dict[str, Any] = {}
    label_rows: list[list[Any]] = []
    parts: list[str] = []
    for number, case in enumerate(selected, 1):
        frame = case.pop("frame")
        chart_data[str(number)] = {
            **chart_payload(frame, case["index"]),
            "code": case["symbol"],
            "pattern": case["pattern"],
        }
        row = [
            number,
            case["sample"],
            case["symbol"],
            case["datetime"],
            case["kind"],
            case["pattern"],
            round(case["close"], 4),
            "",
            "",
            round(case["bbi"], 4),
            round(case["j"], 2),
            round(case["next_close"], 4),
            round(case["next_bbi"], 4),
        ]
        label_rows.append(row)
        parts.append(
            f"<div class='s' data-id='{number}'><div class='t'>#{number} {html.escape(case['symbol'])} "
            f"{html.escape(case['datetime'])} · {html.escape(case['pattern'])} · {html.escape(case['kind'])}"
            f"<br><small>close={case['close']:.3f}，BBI={case['bbi']:.3f}，J={case['j']:.2f}；"
            f"下一根 close={case['next_close']:.3f}，BBI={case['next_bbi']:.3f}</small></div>"
            "<div class='kc' style='height:560px'></div></div>"
        )
    with (out_dir / "labels.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "id",
                "sample",
                "symbol",
                "datetime",
                "kind",
                "pattern",
                "close",
                "verdict",
                "note",
                "bbi",
                "j",
                "next_close",
                "next_bbi",
            ]
        )
        writer.writerows(label_rows)
    (out_dir / "chart_data.json").write_text(
        json.dumps(chart_data, ensure_ascii=False), encoding="utf-8"
    )
    from custos.research import calib_probe as cp  # noqa: PLC0415

    page = (
        "<html><meta charset='utf-8'><title>R55 60 分钟定义校准</title>"
        "<body style='font-family:sans-serif;max-width:1280px;margin:auto'>"
        f"<h1>R55 60 分钟定义校准 · {html.escape(args.tag)}</h1>"
        "<p>只抽「成立」与「参数边界」，不按收益选例。主图 = 前复权 60 分钟 K 线与 BBI，副图 = 成交量和 J。"
        "蓝线 / 注释为当前案例根，右侧一根是确认根。请按图形定义判断，不做收益寻优。</p>"
        + cp.label_ui(
            label_rows,
            "sample",
            f"minute60:{args.tag}",
            head=[
                "id",
                "sample",
                "symbol",
                "datetime",
                "kind",
                "pattern",
                "close",
                "verdict",
                "note",
                "bbi",
                "j",
                "next_close",
                "next_bbi",
            ],
            hint="请按图形定义判「对 / 错 / 不确定」，批语写形态依据，不写后来涨跌；标注存在本浏览器，换机器请先导出",
        )
        + "".join(parts)
        + chart_script(chart_data)
        + "<style>body{background:#fafafa}.s{background:#fff;margin:20px 0;padding:14px;border:1px solid #ddd}.t{font-weight:600;margin-bottom:8px}.kc{margin-top:8px}</style>"
        + "</body></html>"
    )
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    summary = {
        "generated_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(),
        "kind": "minute60_probe",
        "tag": args.tag,
        "samples": coverage,
        "cases": [
            {
                "id": row[0],
                "sample": row[1],
                "symbol": row[2],
                "datetime": row[3],
                "kind": row[4],
                "pattern": row[5],
                "close": row[6],
                "bbi": row[9],
                "j": row[10],
                "next_close": row[11],
                "next_bbi": row[12],
            }
            for row in label_rows
        ],
        "counts": {
            "files": len({row["sample"] for row in coverage}),
            "symbols": len({row["symbol"] for row in coverage}),
            "bars_5m": sum(row["bars_5m"] for row in coverage),
            "bars_60m": sum(row["bars_60m"] for row in coverage),
            "hit": sum(row[4] == "hit" for row in label_rows),
            "boundary": sum(row[4] == "boundary" for row in label_rows),
        },
        "gallery": str(out_dir / "index.html"),
        "provenance": _provenance.build(
            args, unit="R55", data_last_date=data_last_date
        ),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    summary = run(args)
    print(
        json.dumps(
            {"gallery": summary["gallery"], "counts": summary["counts"]},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
