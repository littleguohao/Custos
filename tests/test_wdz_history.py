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
    first = _pack_block(header, sky)
    last = _pack_block(section, sky)
    return first + last + struct.pack("<i", len(first))  # 尾标 = 末块起始偏移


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


# —— v0.691：块 / 段边界 fail-closed、未点名证券跳过、覆盖扫描 ——


def _header(version: int = 261) -> bytes:
    fields = [-1315, version, 0, 0, 1, 0, 100, 1000, 10000, 2688] + [0] * 7
    return struct.pack("<" + "i" * len(fields), *fields).ljust(68, b"\0")


def _bar(day: dt.datetime, close: float) -> bytes:
    timestamp = int(day.replace(tzinfo=dt.timezone.utc).timestamp())
    return (
        b"\0"
        + struct.pack("<i", timestamp)
        + struct.pack(
            "<fffffff", close - 0.05, close, close + 0.05, close, 1.0, 1.0, 0.0
        )
    )


def _section(symbol: str, body: bytes, length: int | None = None) -> bytes:
    size = len(body) if length is None else length
    return (
        symbol.encode().ljust(12, b"\0") + b"\0" * 16 + struct.pack("<i", size) + body
    )


def _file(sections: bytes, sky: str, *, version: int = 261, tail: bytes | None = None):
    first = _pack_block(_header(version), sky)
    last = _pack_block(sections, sky)
    if tail is None:
        tail = struct.pack("<i", len(first))  # 与真实 WDZ 一致：末块起始偏移
    return first + last + tail


def _write(tmp_path, data: bytes, sky: str = "k"):
    path = tmp_path / "x.wdz"
    path.write_bytes(data)
    sky_file = tmp_path / "sky.txt"
    sky_file.write_text(sky, encoding="utf-8")
    return path, sky_file


_DAY = dt.datetime(2024, 2, 1, 9, 35)


def test_small_v256_file_skips_unwanted_symbols(tmp_path):
    """原厂「v256 小文件全解」分支曾对未点名证券抛 KeyError。"""
    body = _section("SH600000", _bar(_DAY, 6.8)) + _section("SZ000001", _bar(_DAY, 9.1))
    path, sky = _write(tmp_path, _file(body, "k", version=256))
    result = wh.load_wdz_month(path, ["SH600000"], sky_file=sky)
    assert list(result) == ["SH600000"]
    assert result["SH600000"].iloc[0]["close"] == pytest.approx(6.8)


def test_corrupt_block_header_with_nonzero_tail_raises(tmp_path):
    body = _section("SH600000", _bar(_DAY, 6.8))
    garbage = struct.pack("<ii", 100, -1) + b"\x01" * 16
    path, sky = _write(tmp_path, _file(body, "k", tail=garbage))
    with pytest.raises(wh.WdzError, match="疑似文件损坏"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)
    with pytest.raises(wh.WdzError, match="疑似文件损坏"):
        wh.scan_wdz_file(path, sky_file=sky)


def test_short_nonzero_tail_raises_zero_tail_ok(tmp_path):
    body = _section("SH600000", _bar(_DAY, 6.8))
    path, sky = _write(tmp_path, _file(body, "k", tail=b"\0\0\x07"))
    with pytest.raises(wh.WdzError, match="疑似文件损坏"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)
    path, sky = _write(tmp_path, _file(body, "k", tail=b""))
    assert len(wh.load_wdz_month(path, ["SH600000"], sky_file=sky)["SH600000"]) == 1


def test_wrong_last_block_offset_raises(tmp_path):
    """不能为了兼容真实尾标而接受任意四字节。"""
    body = _section("SH600000", _bar(_DAY, 6.8))
    path, sky = _write(tmp_path, _file(body, "k", tail=struct.pack("<i", 1)))
    with pytest.raises(wh.WdzError, match="疑似文件损坏"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)
    with pytest.raises(wh.WdzError, match="疑似文件损坏"):
        wh.scan_wdz_file(path, sky_file=sky)


def test_partial_nonzero_section_tail_raises(tmp_path):
    body = _section("SH600000", _bar(_DAY, 6.8)) + b"\x01" * 7
    path, sky = _write(tmp_path, _file(body, "k"))
    with pytest.raises(wh.WdzError, match="非零残段字节"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)
    with pytest.raises(wh.WdzError, match="非零残段字节"):
        wh.scan_wdz_file(path, sky_file=sky)


def test_negative_section_length_in_skipped_symbol_raises(tmp_path):
    """跳过的段同样校验段长（负数曾可能让游标倒退）。"""
    body = _section("SZ000001", b"", length=-40) + _section("SH600000", _bar(_DAY, 6.8))
    path, sky = _write(tmp_path, _file(body, "k"))
    with pytest.raises(wh.WdzError, match="段长度非法"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)


def test_overlong_section_in_skipped_symbol_raises(tmp_path):
    body = _section("SZ000001", _bar(_DAY, 9.1), length=4096)
    path, sky = _write(tmp_path, _file(body, "k"))
    with pytest.raises(wh.WdzError, match="段长度非法"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)


def test_bad_zlib_payload_raises_wdz_error(tmp_path):
    payload = b"\x00" * 32
    block = struct.pack("<ii", len(payload) + 4, 64) + payload
    path, sky = _write(tmp_path, _pack_block(_header(), "k") + block)
    with pytest.raises(wh.WdzError, match="解压失败"):
        wh.load_wdz_month(path, ["SH600000"], sky_file=sky)


def test_xor_matches_reference():
    import random

    rng = random.Random(7)
    for size in (0, 1, 127, 128, 129, 5000):
        data = bytes(rng.randrange(256) for _ in range(size))
        key = bytes(rng.randrange(256) for _ in range(rng.choice((1, 3, 128))))
        expected = bytes(v ^ key[i % len(key)] for i, v in enumerate(data))
        assert wh._xor_bytes(data, key) == expected


def test_scan_wdz_file_lists_symbols_without_prices(tmp_path):
    later = _DAY + dt.timedelta(days=5)
    body = (
        _section(
            "SH600000", _bar(_DAY, 6.8) + _bar(_DAY + dt.timedelta(minutes=5), 6.9)
        )
        + _section("SZ000001", _bar(_DAY, 9.1))
        + _section("SH600000", _bar(later, 7.0))
    )
    path, sky = _write(tmp_path, _file(body, "k"))
    scanned = wh.scan_wdz_file(path, sky_file=sky)
    assert scanned["version"] == 261
    assert scanned["blocks"] == 2
    info = scanned["symbols"]["SH600000"]
    assert info["sections"] == 2
    assert info["bytes"] == 3 * 33
    assert info["first_date"] == "2024-02-01"
    assert info["last_section_date"] == "2024-02-06"
    assert scanned["symbols"]["SZ000001"]["sections"] == 1
    assert set(scanned["symbols"]) == {"SH600000", "SZ000001"}  # 首块头后的空段不计


def test_file_period_names():
    assert wh.file_period("wstock_SHSZ_2000_5Min.wdz") == ("200001", "200012")
    assert wh.file_period("wstock_SHSZ_200801-200806_5Min.wdz") == ("200801", "200806")
    assert wh.file_period("wstock_SHSZ_202402_5Min.wdz") == ("202402", "202402")
    assert wh.file_period("other.wdz") is None
    assert wh.file_period("wstock_SHSZ_202400_5Min.wdz") is None
    assert wh.file_period("wstock_SHSZ_202413_5Min.wdz") is None
    assert wh.file_period("wstock_SHSZ_202406-202401_5Min.wdz") is None
