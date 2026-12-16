"""wdz_coverage（R55 / TODO #134）钉测：合成 WDZ 目录 + 合成 vipdoc 日线。"""

from __future__ import annotations

import datetime as dt
import json
import struct
from pathlib import Path

import pandas as pd

from custos.research import result_digest
from custos.research import wdz_coverage as wc
from test_wdz_history import _bar, _file, _section

SKY = "k"


def _wdz(path: Path, symbols: list[str], day: dt.datetime, *, tail=b"\0" * 4):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = b"".join(_section(s, _bar(day, 10.0)) for s in symbols)
    path.write_bytes(_file(body, SKY, tail=tail))


def _day_file(path: Path, start: str, n: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        for d in pd.bdate_range(start, periods=n):
            fh.write(
                struct.pack(
                    "<IIIIIfII", int(d.strftime("%Y%m%d")), 1, 1, 1, 1, 1.0, 1, 0
                )
            )


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    root = tmp_path / "wdz"
    _wdz(
        root / "2024/wstock_SHSZ_202402_5Min.wdz",
        ["SH600000", "SZ000001", "SH000001"],  # SH000001 = 上证指数，不计个股
        dt.datetime(2024, 2, 1, 9, 35),
    )
    _wdz(
        root / "2011-2015/wstock_SHSZ_201201-201204_5Min.wdz",
        ["SH600000", "SH600999"],  # SH600999 vipdoc 没有（退市股情形）
        dt.datetime(2012, 1, 4, 9, 35),
    )
    _wdz(
        root / "2026/wstock_SHSZ_202609_5Min.wdz",
        ["SH600000"],
        dt.datetime(2026, 9, 7, 9, 35),
    )
    _wdz(
        root / "2024/wstock_SHSZ_202413_5Min.wdz",
        ["SH600000"],
        dt.datetime(2024, 12, 2, 9, 35),
    )
    (root / "2024/readme.wdz").write_bytes(b"")
    tdx = tmp_path / "tdx"
    _day_file(tdx / "vipdoc/sh/lday/sh600000.day", "2012-01-04", 3300)
    _day_file(tdx / "vipdoc/sz/lday/sz000001.day", "2024-01-02", 40)
    _day_file(tdx / "vipdoc/sz/lday/sz000002.day", "2024-01-02", 40)
    sky = tmp_path / "sky.txt"
    sky.write_text(SKY, encoding="utf-8")
    return root, tdx, sky


def _args(root, tdx, sky, out, *extra):
    return [
        "--wdz-root",
        str(root),
        "--sky-file",
        str(sky),
        "--tdx-root",
        str(tdx),
        "--out",
        str(out),
        "--quiet",
        *extra,
    ]


def test_coverage_yearly_ratio_and_holdout_skip(tmp_path):
    root, tdx, sky = _fixture(tmp_path)
    out = tmp_path / "cov.json"
    assert wc.main(_args(root, tdx, sky, out)) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    yearly = {row["year"]: row for row in payload["yearly"]}
    assert sorted(yearly) == [2012, 2024]
    assert yearly[2012]["months"] == 4
    assert yearly[2012]["n_wdz"] == 2
    assert yearly[2012]["n_both"] == 1
    assert yearly[2012]["n_wdz_only"] == 1
    assert yearly[2024]["months"] == 1
    assert yearly[2024]["n_wdz"] == 2  # 指数不计
    assert yearly[2024]["n_vipdoc"] == 3  # 600000（2012 起连续）+ 000001 + 000002
    assert yearly[2024]["ratio"] == round(2 / 3, 4)
    assert yearly[2024]["missing_examples"] == ["SZ000002"]
    reasons = {item["file"]: item["reason"] for item in payload["skipped"]}
    assert "holdout" in reasons["2026/wstock_SHSZ_202609_5Min.wdz"]
    assert "2024/wstock_SHSZ_202413_5Min.wdz" in reasons
    assert "2024/readme.wdz" in reasons
    assert payload["n_scanned"] == 2 and payload["errors"] == []
    seg = payload["segments"]
    assert seg["mining_a"]["years_with_data"] == 1
    assert seg["mining_b"]["years_with_data"] == 1
    assert seg["judgment"]["years_with_data"] == 0
    _, missing = result_digest.extract("wdz_coverage", payload)
    assert missing == []


def test_corrupt_file_recorded_and_exit_1(tmp_path):
    root, tdx, sky = _fixture(tmp_path)
    _wdz(
        root / "2023/wstock_SHSZ_202303_5Min.wdz",
        ["SH600000"],
        dt.datetime(2023, 3, 1, 9, 35),
        tail=struct.pack("<ii", 100, -1) + b"\x01" * 16,
    )
    out = tmp_path / "cov.json"
    assert wc.main(_args(root, tdx, sky, out)) == 1
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert [e["file"] for e in payload["errors"]] == [
        "2023/wstock_SHSZ_202303_5Min.wdz"
    ]
    assert 2023 not in {row["year"] for row in payload["yearly"]}


def test_empty_result_guard_writes_nothing(tmp_path):
    root = tmp_path / "wdz"
    root.mkdir()
    sky = tmp_path / "sky.txt"
    sky.write_text(SKY, encoding="utf-8")
    out = tmp_path / "cov.json"
    assert (
        wc.main(["--wdz-root", str(root), "--sky-file", str(sky), "--out", str(out)])
        == 2
    )
    assert not out.exists()


def test_without_tdx_root_ratio_is_none(tmp_path):
    root, _, sky = _fixture(tmp_path)
    out = tmp_path / "cov.json"
    assert (
        wc.main(
            [
                "--wdz-root",
                str(root),
                "--sky-file",
                str(sky),
                "--out",
                str(out),
                "--quiet",
            ]
        )
        == 0
    )
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert all(row["ratio"] is None for row in payload["yearly"])


def test_stock_key_filters_non_stocks():
    assert wc.stock_key("SH600000") == "SH600000"
    assert wc.stock_key("SZ300750") == "SZ300750"
    assert wc.stock_key("SH000001") is None
    assert wc.stock_key("SZ399001") is None
    assert wc.stock_key("HK00700") is None
