import datetime as dt
import struct
import zlib

import pandas as pd
import pytest

from custos.datasource.local_tdx import wdz_history as wh


def _pack_block(plain: bytes, sky: str) -> bytes:
    compressed = zlib.compress(plain)
    packed_length = len(compressed) + 4
    original_length = len(plain)
    key = wh._block_key(sky, packed_length, original_length)
    return struct.pack("<ii", packed_length, original_length) + wh._xor_bytes(
        compressed, key
    )


def _sample_wdz(sky: str) -> bytes:
    header = struct.pack(
        "<iiiiiiiiiiiiiiiii",
        -1315,
        261,
        0,
        0,
        1,
        0,
        100,
        1000,
        10000,
        2688,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
    )
    header = header.ljust(68, b"\0")
    timestamp = int(dt.datetime(2024, 2, 1, 9, 35, tzinfo=dt.timezone.utc).timestamp())
    section = b"SH600000\0\0\0\0" + b"\0" * 16
    bar = (
        b"\0"
        + struct.pack("<i", timestamp)
        + struct.pack("<fffffff", 6.78, 6.8, 6.85, 6.83, 1200.0, 82000.0, 0.0)
    )
    section += struct.pack("<i", len(bar)) + bar
    return _pack_block(header, sky) + _pack_block(section, sky) + b"\0" * 4


def test_load_wdz_month_and_to_60m(tmp_path):
    sky = "test-sky"
    sample = tmp_path / "sample.wdz"
    sample.write_bytes(_sample_wdz(sky))
    sky_file = tmp_path / "sky.txt"
    sky_file.write_text(sky, encoding="utf-8")
    result = wh.load_wdz_month(sample, ["SH600000"], sky_file=sky_file)
    assert "SH600000" in result
    frame = result["SH600000"]
    assert len(frame) == 1
    assert frame.iloc[0]["open"] == pytest.approx(6.8)
    assert frame.iloc[0]["high"] == pytest.approx(6.85)
    assert frame.iloc[0]["low"] == pytest.approx(6.78)
    assert frame.iloc[0]["close"] == pytest.approx(6.83)
    assert frame.iloc[0]["source"] == "wdz"


def test_load_wdz_month_requires_sky(tmp_path):
    sample = tmp_path / "sample.wdz"
    sample.write_bytes(_sample_wdz("test-sky"))
    with pytest.raises(wh.WdzError, match="密钥文件"):
        wh.load_wdz_month(sample, ["SH600000"], sky_file=tmp_path / "missing.txt")


def test_to_60m_four_sessions():
    rows = []
    morning = dt.datetime(2024, 2, 1, 9, 35)
    afternoon = dt.datetime(2024, 2, 1, 13, 5)
    times = [morning + dt.timedelta(minutes=index * 5) for index in range(24)]
    times += [afternoon + dt.timedelta(minutes=index * 5) for index in range(24)]
    for index, current in enumerate(times):
        rows.append(
            {
                "date": "2024-02-01",
                "datetime": current,
                "open": float(index),
                "high": float(index + 1),
                "low": float(index - 1),
                "close": float(index),
                "volume": 100.0,
                "amount": 1000.0,
                "oi": 0.0,
                "block": 1,
                "source": "wdz",
            }
        )
    out = wh.to_60m(pd.DataFrame(rows))
    assert len(out) == 4
    assert out["session"].tolist() == [1, 2, 3, 4]
    assert out["bars_5m"].tolist() == [12, 12, 12, 12]
    assert out["datetime"].dt.strftime("%H:%M").tolist() == [
        "10:30",
        "11:30",
        "14:00",
        "15:00",
    ]
    assert out.iloc[0]["open"] == 0
    assert out.iloc[0]["close"] == 11
    assert out.iloc[0]["high"] == 12
    assert out.iloc[0]["low"] == -1
    assert out.iloc[0]["volume"] == 1200
    assert out.iloc[0]["amount"] == 12000
