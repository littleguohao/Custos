"""minute_bars（v0.693）：60 分钟时段、向量化合成与 to_60m 同口径、部分根合并、lc5 读取。"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from custos.datasource.local_tdx import minute_bars as mb
from custos.datasource.local_tdx import wdz_history as wh


def _day_minutes():
    morning = [9 * 60 + 35 + 5 * k for k in range(24)]
    afternoon = [13 * 60 + 5 + 5 * k for k in range(24)]
    return morning + afternoon


def test_session_of_edges():
    got = mb.session_of([-1, 0, 575, 630, 631, 690, 785, 840, 841, 900, 905])
    assert got.tolist() == [0, 1, 1, 1, 2, 2, 3, 3, 4, 4, 0]


def test_reduce_60m_matches_to_60m():
    rng = np.random.default_rng(3)
    rows = []
    for day in (1, 2):
        for k, m in enumerate(_day_minutes()):
            px = 10 + rng.normal()
            rows.append(
                {
                    "date": f"2024-02-0{day}",
                    "datetime": dt.datetime(2024, 2, day, m // 60, m % 60),
                    "open": px,
                    "high": px + 0.2,
                    "low": px - 0.2,
                    "close": px + 0.05,
                    "volume": float(k + 1),
                    "amount": float(10 * (k + 1)),
                    "oi": 0.0,
                    "block": 1,
                    "source": "wdz",
                }
            )
    frame = pd.DataFrame(rows)
    ref = wh.to_60m(frame)
    minutes = frame["datetime"].dt.hour * 60 + frame["datetime"].dt.minute
    dates = frame["date"].str.replace("-", "").astype(int)
    got = mb.reduce_60m(
        dates,
        minutes,
        frame["open"],
        frame["high"],
        frame["low"],
        frame["close"],
        frame["volume"],
        frame["amount"],
    )
    assert len(got["date"]) == len(ref) == 8
    for k in ("open", "high", "low", "close", "volume", "amount"):
        assert np.allclose(got[k], ref[k].to_numpy())
    assert got["session"].tolist() == ref["session"].tolist()
    assert got["n5"].tolist() == [12] * 8


def test_concat_merges_split_hour():
    """同一小时被拆在两段 / 两块里 ⇒ 合并后与整段一次合成相同。"""
    m = _day_minutes()[:12]
    px = np.arange(12, dtype=float) + 10
    whole = mb.reduce_60m(
        [20240201] * 12, m, px, px + 1, px - 1, px, np.ones(12), np.ones(12)
    )
    a = mb.reduce_60m(
        [20240201] * 5,
        m[:5],
        px[:5],
        px[:5] + 1,
        px[:5] - 1,
        px[:5],
        np.ones(5),
        np.ones(5),
    )
    b = mb.reduce_60m(
        [20240201] * 7,
        m[5:],
        px[5:],
        px[5:] + 1,
        px[5:] - 1,
        px[5:],
        np.ones(7),
        np.ones(7),
    )
    merged = mb.concat_60m([b, a])
    for k in mb.BAR60_FIELDS:
        assert np.array_equal(merged[k], whole[k]), k
    assert merged["n5"].tolist() == [12]


def test_read_lc5_and_path(tmp_path):
    path = mb.lc5_path(tmp_path, "SH600000")
    assert path == tmp_path / "vipdoc" / "sh" / "fzline" / "sh600000.lc5"
    path.parent.mkdir(parents=True)
    arr = np.zeros(3, dtype=mb.LC5_DTYPE)
    code = (2025 - 2004) * 2048 + 1 * 100 + 2
    arr["date"] = [code, code, 0]  # 第三条日期非法 ⇒ 丢弃
    arr["time"] = [575, 580, 585]
    arr["open"], arr["high"], arr["low"], arr["close"] = 10.0, 10.5, 9.5, 10.2
    arr["volume"], arr["amount"] = 100, 1000.0
    arr.tofile(path)
    got = mb.read_lc5(path)
    assert got["date"].tolist() == [20250102, 20250102]
    assert got["minute"].tolist() == [575, 580]
    assert np.allclose(got["close"], 10.2)


def test_wall_date_minute_matches_scalar():
    stamps = [
        int(dt.datetime(y, mo, d, h, mi, tzinfo=dt.timezone.utc).timestamp())
        for y, mo, d, h, mi in [
            (2000, 1, 4, 9, 35),
            (2016, 2, 29, 15, 0),
            (2024, 12, 31, 13, 5),
        ]
    ]
    dates, minutes = wh.wall_date_minute(stamps)
    for s, d, m in zip(stamps, dates, minutes):
        t = wh._wall_time(s)
        assert d == t.year * 10000 + t.month * 100 + t.day
        assert m == t.hour * 60 + t.minute
