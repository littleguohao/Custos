import datetime as dt

import numpy as np
import pandas as pd
import pytest

from custos.core.indicators import bbi_series, kdj_series
from custos.datasource.local_tdx.adjust_factors import event_ratio
from custos.research import minute60_probe as mp
from custos.research import result_digest


def _five_minute_frame(closes):
    times = []
    morning = dt.datetime(2024, 2, 1, 9, 35)
    afternoon = dt.datetime(2024, 2, 1, 13, 5)
    times = [morning + dt.timedelta(minutes=i * 5) for i in range(24)]
    times += [afternoon + dt.timedelta(minutes=i * 5) for i in range(24)]
    close = np.asarray(closes, dtype=float)
    return pd.DataFrame(
        {
            "date": "2024-02-01",
            "datetime": times,
            "open": close,
            "high": close + 0.1,
            "low": close - 0.1,
            "close": close,
            "volume": 100.0,
            "amount": close * 10000,
            "oi": 0.0,
            "block": 1,
            "source": "wdz",
        }
    )


def _frame(close, high=None, bbi=10.0):
    close = np.asarray(close, dtype=float)
    high = np.asarray(high if high is not None else close + 0.1, dtype=float)
    return pd.DataFrame(
        {
            "datetime": pd.date_range("2024-02-01 10:30", periods=len(close), freq="h"),
            "open": close,
            "high": high,
            "low": close - 0.1,
            "close": close,
            "volume": 100.0,
            "amount": close * 10000,
            "oi": 0.0,
            "bbi": float(bbi),
            "j": 0.0,
        }
    )


def test_enrich_60m_uses_existing_qfq_and_indicators():
    events = [
        {
            "date": "2024-02-02",
            "fenhong": 1.0,
            "songzhuangu": 0,
            "peigu": 0,
            "peigujia": 0,
            "suogu": 0,
        }
    ]
    day1 = _five_minute_frame([10.0] * 48)
    day2 = _five_minute_frame([9.0] * 48)
    day2["date"] = "2024-02-02"
    day2["datetime"] = day2["datetime"] + dt.timedelta(days=1)
    frame = pd.concat([day1, day2], ignore_index=True)
    out = mp.enrich_60m(frame, events)
    assert len(out) == 8
    ratio = event_ratio(10.0, events[0])
    assert out.iloc[3]["close"] == pytest.approx(10.0 * ratio)
    assert out.iloc[4]["close"] == pytest.approx(9.0)
    assert out["bbi"].equals(bbi_series(out["close"]))
    _, _, j = kdj_series(out)
    assert out["j"].equals(j)


def test_find_cases_patterns():
    up = _frame([9.9, 10.2, 10.1, 10.0, 10.0])
    assert any(row["pattern"] == "上穿站稳" for row in mp.find_cases(up))
    pressure = _frame([10.0, 10.0, 9.8, 9.7, 9.6], high=[10.0, 10.1, 10.1, 10.0, 10.0])
    assert any(row["pattern"] == "BBI受压" for row in mp.find_cases(pressure))
    up_boundary = _frame([9.9, 10.2, 9.9, 9.8, 9.7])
    assert any(row["pattern"] == "上穿后未站稳" for row in mp.find_cases(up_boundary))
    pressure_boundary = _frame(
        [10.0, 9.8, 9.7, 9.6, 9.5], high=[10.0, 9.85, 10.0, 10.0, 10.0]
    )
    assert any(
        row["pattern"] == "BBI受压边界" for row in mp.find_cases(pressure_boundary)
    )


def _synthetic_month(path, symbols, **kwargs):
    closes = (
        [10.0] * 4 + [9.9, 10.2, 10.1, 10.0, 9.8, 9.7, 9.9, 10.2, 9.9, 9.8] + [10.0] * 6
    )
    rows = []
    for day, close in enumerate(closes, 1):
        frame = _five_minute_frame([close] * 48)
        frame["date"] = f"2024-02-{day:02d}"
        frame["datetime"] = frame["datetime"] + dt.timedelta(days=day - 1)
        rows.append(frame)
    frame = pd.concat(rows, ignore_index=True)
    return {symbol: frame.copy() for symbol in symbols}


def test_run_synthetic_loader_and_result_spec(tmp_path):
    root = tmp_path / "history"
    sample = root / "2024" / "wstock_SHSZ_202402_5Min.wdz"
    sample.parent.mkdir(parents=True)
    sample.write_bytes(b"")
    out_dir = tmp_path / "gallery"
    summary_path = tmp_path / "summary.json"
    args = mp.build_parser().parse_args(
        [
            "--wdz-root",
            str(root),
            "--samples",
            "2024-02",
            "--per-kind",
            "1",
            "--out-dir",
            str(out_dir),
            "--summary",
            str(summary_path),
        ]
    )
    summary = mp.run(args, month_loader=_synthetic_month, event_loader=lambda code: [])
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "labels.csv").is_file()
    html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "导出 labels.csv" in html
    assert '"verdict"' in html
    assert summary["counts"]["hit"] == 1
    assert summary["counts"]["boundary"] == 1
    _, missing = result_digest.extract("minute60_probe", summary)
    assert missing == []


def test_run_rejects_protected_window(tmp_path):
    args = mp.build_parser().parse_args(
        ["--samples", "2020-01", "--out-dir", str(tmp_path / "x")]
    )
    with pytest.raises(RuntimeError, match="相交"):
        mp.run(args, month_loader=_synthetic_month, event_loader=lambda code: [])


def test_month_file_supports_yearly_half_year_quarterly_and_monthly(tmp_path):
    early = tmp_path / "2000-2010"
    middle = tmp_path / "2011-2015"
    recent = tmp_path / "2024"
    for folder in (early, middle, recent):
        folder.mkdir(parents=True)
    yearly = early / "wstock_SHSZ_2000_5Min.wdz"
    half = early / "wstock_SHSZ_200801-200806_5Min.wdz"
    quarterly = middle / "wstock_SHSZ_201201-201204_5Min.wdz"
    monthly = recent / "wstock_SHSZ_202402_5Min.wdz"
    for path in (yearly, half, quarterly, monthly):
        path.write_bytes(b"")
    assert mp.month_file(tmp_path, "2000-05") == yearly
    assert mp.month_file(tmp_path, "2008-03") == half
    assert mp.month_file(tmp_path, "2012-03") == quarterly
    assert mp.month_file(tmp_path, "2024-02") == monthly
