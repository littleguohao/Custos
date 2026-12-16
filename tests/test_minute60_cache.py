"""minute60_cache（R55，v0.693）：合成 WDZ + lc5 → 分段缓存；判定段 / holdout 文件不打开、lc5 截 holdout、拼接比对门、manifest 源码摘要。"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pytest

from custos.datasource.local_tdx import minute_bars as mb
from custos.research import minute60_cache as mc
from custos.research import result_digest
from test_wdz_history import _bar, _file, _section

SKY = "k"
MINUTES = [9 * 60 + 35 + 5 * k for k in range(24)] + [
    13 * 60 + 5 + 5 * k for k in range(24)
]


def _day_bars(day: dt.date, base: float) -> bytes:
    return b"".join(
        _bar(
            dt.datetime(day.year, day.month, day.day, m // 60, m % 60), base + 0.01 * k
        )
        for k, m in enumerate(MINUTES)
    )


def _wdz(path: Path, days: dict[str, list[dt.date]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = b"".join(
        _section(sym, b"".join(_day_bars(d, 10.0) for d in ds))
        for sym, ds in days.items()
    )
    path.write_bytes(_file(body, SKY))


def _lc5(path: Path, days: list[dt.date], *, shift: float = 0.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = np.zeros(len(days) * 48, dtype=mb.LC5_DTYPE)
    k = 0
    for d in days:
        for j, m in enumerate(MINUTES):
            px = 10.0 + 0.01 * j + shift
            rows[k] = (
                (d.year - 2004) * 2048 + d.month * 100 + d.day,
                m,
                px,
                px + 0.05,
                px - 0.05,
                px,
                1.0,
                1,
                0,
            )
            k += 1
    rows.tofile(path)


def _fixture(tmp_path: Path, *, shift: float = 0.0) -> tuple[Path, Path, Path]:
    root = tmp_path / "wdz"
    _wdz(
        root / "2000-2010/wstock_SHSZ_2005_5Min.wdz",
        {
            "SH600000": [dt.date(2005, 3, 1), dt.date(2005, 3, 2)],
            "SZ000001": [dt.date(2005, 3, 1)],
            "SH000001": [dt.date(2005, 3, 1)],  # 指数：不收
        },
    )
    bad = b"\x01" * 64  # 打开就会报错：用来证明判定段 / holdout 文件没被打开
    for rel in (
        "2016-2020/wstock_SHSZ_2017_5Min.wdz",
        "2016-2020/wstock_SHSZ_201607-201706_5Min.wdz",  # 跨挖掘 A 与判定段
        "2026/wstock_SHSZ_202609_5Min.wdz",
    ):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(bad)
    _wdz(
        root / "2024/wstock_SHSZ_202412_5Min.wdz", {"SH600000": [dt.date(2024, 12, 2)]}
    )
    _wdz(root / "2025/wstock_SHSZ_202506_5Min.wdz", {"SH600000": [dt.date(2025, 6, 3)]})
    tdx = tmp_path / "tdx"
    _lc5(
        mb.lc5_path(tdx, "SH600000"),
        [
            dt.date(2024, 12, 2),
            dt.date(2025, 1, 2),
            dt.date(2025, 6, 3),
            dt.date(2026, 9, 7),
        ],
        shift=shift,
    )
    sky = tmp_path / "sky.txt"
    sky.write_text(SKY, encoding="utf-8")
    return root, tdx, sky


def _run(tmp_path, root, tdx, sky, monkeypatch):
    monkeypatch.setattr(mc, "OVERLAP_MIN_BARS", 1)
    out = tmp_path / "cache"
    summary = tmp_path / "sum.json"
    rc = mc.main(
        [
            "--wdz-root",
            str(root),
            "--sky-file",
            str(sky),
            "--tdx-root",
            str(tdx),
            "--out-dir",
            str(out),
            "--summary",
            str(summary),
            "--quiet",
        ]
    )
    return rc, out, json.loads(summary.read_text(encoding="utf-8"))


def test_build_splice_pass(tmp_path, monkeypatch):
    root, tdx, sky = _fixture(tmp_path)
    rc, out, payload = _run(tmp_path, root, tdx, sky, monkeypatch)
    assert rc == 0
    man = mc.read_manifest(out)
    assert man["splice"]["pass"] is True and man["splice"]["match_rate"] == 1.0
    assert man["segments"]["mining_b"]["range"] == [20220101, 20260904]
    # 坏文件一个都没被打开（打开即报错）；跨判定段的文件登记为跳过
    skipped = {x["file"] for x in man["skipped_files"]}
    assert skipped == {"2016-2020/wstock_SHSZ_201607-201706_5Min.wdz"}
    a = mc.load_symbol(out, "mining_a", "SH600000")
    assert a["date"].tolist() == [20050301] * 4 + [20050302] * 4
    assert a["n5"].tolist() == [12] * 8 and set(a["src"].tolist()) == {mc.SRC_WDZ}
    assert mc.load_symbol(out, "mining_a", "SZ000001") is not None
    assert mc.load_symbol(out, "mining_a", "SH000001") is None
    b = mc.load_symbol(out, "mining_b", "SH600000")
    days = sorted(set(b["date"].tolist()))
    assert days == [20241202, 20250102, 20250603]  # 2026-09-07（holdout）已截掉
    src = dict(zip(b["date"].tolist(), b["src"].tolist()))
    assert src[20241202] == mc.SRC_WDZ and src[20250102] == mc.SRC_LC5
    assert src[20250603] == mc.SRC_LC5  # WDZ 2025-06 只作比对
    _, missing = result_digest.extract("minute60_cache", payload)
    assert missing == []


def test_build_splice_fail_stops_b_at_2024(tmp_path, monkeypatch):
    root, tdx, sky = _fixture(tmp_path, shift=0.05)  # lc5 价格整体差 5 分 ⇒ 比对不过
    rc, out, _ = _run(tmp_path, root, tdx, sky, monkeypatch)
    assert rc == 0
    man = mc.read_manifest(out)
    assert man["splice"]["pass"] is False and man["splice"]["match_rate"] == 0.0
    assert man["segments"]["mining_b"]["range"] == [20220101, 20241231]
    b = mc.load_symbol(out, "mining_b", "SH600000")
    assert b["date"].max() <= 20241231


def test_manifest_code_mismatch_rejected(tmp_path, monkeypatch):
    root, tdx, sky = _fixture(tmp_path)
    _, out, _ = _run(tmp_path, root, tdx, sky, monkeypatch)
    path = out / "manifest.json"
    man = json.loads(path.read_text(encoding="utf-8"))
    man["code_sha"] = "0" * 16
    path.write_text(json.dumps(man), encoding="utf-8")
    with pytest.raises(RuntimeError, match="须重建"):
        mc.read_manifest(out)


def test_no_tdx_root_means_no_lc5(tmp_path, monkeypatch):
    root, _, sky = _fixture(tmp_path)
    monkeypatch.setattr(mc, "OVERLAP_MIN_BARS", 1)
    out = tmp_path / "c2"
    rc = mc.main(
        [
            "--wdz-root",
            str(root),
            "--sky-file",
            str(sky),
            "--out-dir",
            str(out),
            "--summary",
            str(tmp_path / "s.json"),
            "--quiet",
        ]
    )
    assert rc == 0
    man = mc.read_manifest(out)
    assert man["splice"]["pass"] is False
    assert man["segments"]["mining_b"]["range"][1] == 20241231


def test_empty_guard(tmp_path):
    root = tmp_path / "wdz"
    root.mkdir()
    out = tmp_path / "c"
    rc = mc.main(
        [
            "--wdz-root",
            str(root),
            "--out-dir",
            str(out),
            "--summary",
            str(tmp_path / "s.json"),
            "--quiet",
        ]
    )
    assert rc == 2 and not (out / "manifest.json").exists()
