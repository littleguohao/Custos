# -*- coding: utf-8 -*-
"""R54 amv_two_day_judgment_study（v0.677）：零假设两连测（段级成簇）+ 回归哨兵 + 结局映射 + 批次门 / 台账生产方向钉。"""

from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd
import pytest

from custos.research import amv_two_day_b1_study as r53
from custos.research import amv_two_day_judgment_study as r54
from custos.research import criteria_kit as kit
from custos.research import judgment_batch as jb

CAL = [str(d)[:10] for d in pd.bdate_range("2016-06-01", "2021-12-31")]


def _world(seed, *, boost_e=0.0, per_day=25, e_len=(4, 9), d_len=(12, 22)):
    """D → E → D → L 循环；段级冲击让同段交易同向偏移（成簇）。返回 (s0, s1, stats)。"""
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    grp, k, j = {}, 0, 0
    order = ("D", "E", "D", "L")
    while k < len(CAL):
        g = order[j % 4]
        ln = rng.randint(*d_len) if g == "D" else rng.randint(*e_len)
        for d in CAL[k : k + ln]:
            grp[d] = g
        k += ln
        j += 1

    def s0(d):
        return "做多" if grp.get(d) == "L" else "空头"

    def s1(d):
        return "做多" if grp.get(d) in ("L", "E") else "空头"

    days, shock, prev = {}, 0.0, None
    for d in CAL:
        if grp[d] != prev:
            shock, prev = float(nrng.normal(0, 1.5)), grp[d]
        r = nrng.normal(0.3 + shock + (boost_e if grp[d] == "E" else 0.0), 6.0, per_day)
        row = np.zeros(len(r53.COLS))
        row[r53._BASE] = kit.margin_sums(r)
        row[r53._SIDE] = kit.margin_sums(r - 0.25)
        row[r53._ALT] = kit.margin_sums(np.maximum(r, -7.0))
        row[r53._IX["n_big"]] = float((r >= 20).sum())
        row[r53._IX["n_stop"]] = float((r <= -10).sum())
        row[r53._IX["s_hold"]] = 12.0 * per_day
        days[d] = row
    return s0, s1, {"days": days, "n_open_end": 0}


_N = {"k": 0}


def _open(m=1):
    """开一个 m 人的合成批次（登记文件已被 conftest 改道 tmp）；批次号每次唯一。"""
    _N["k"] += 1
    bid = f"bt{_N['k']}"
    jb.open_batch(
        bid,
        [
            {"id": f"c{i}", "config_hash": f"h{i}", "unit": "R54", "note": ""}
            for i in range(m)
        ],
    )
    return bid


def _judge(seed, *, m=1, **kw):
    s0, s1, st = _world(seed, **kw)
    return r54.judge(
        CAL, s0, s1, st, batch_id=_open(m), n_random=80, n_boot=300, seed=seed
    )


def test_null_calibration_two_runs_no_candidate():
    """零假设（E 与 D 同分布、段级成簇）：两次独立种子都不出 candidate。

    ⚠️ 种子 1 恰是那 5% 的误过（整段置换在名义水平上，见 TestNullCalibrationRate），故用 2 / 3。"""
    for seed in (2, 3):
        r = _judge(seed)
        assert r["verdict"] != "candidate", (r["delta"], r["line"], r["C1"], r["C3"])
        assert r["C1"], "夹具须有足够 E 段与随机池，否则零假设测不到判定线"


class TestNullCalibrationRate:
    """整段置换池的误过率钉（v0.677，类名含 Calibration ⇒ 自动 slow）：零假设 200 个种子 C2 过线比例 ≤ 8%（名义 5%）。

    R53 的「在 D 段里随机放开」在同一世界里约 14%，换成整段置换后约 5%（开发机 400 种子 4.75%）。"""

    def test_c2_false_pass_rate_near_nominal(self):
        hits = sum(_judge(seed)["C2"] for seed in range(1000, 1200))
        assert hits / 200 <= 0.08, hits


def test_sentinel_true_effect_candidate():
    """回归哨兵：E 日收益系统性 +4pp ⇒ 过判定线、方向对 ⇒ candidate。"""
    r = _judge(3, boost_e=4.0)
    assert r["C1"] and r["C2"] and r["C3"], (r["delta"], r["line"])
    assert r["verdict"] == "candidate" and r["line"]["m"] == 1
    assert r["random_pool"]["delta_percentile"] >= 0.95 and r["power"]["pool_sd"] > 0


def test_negative_effect_falsified():
    r = _judge(4, boost_e=-4.0)
    assert r["C1"] and r["delta"] < 0 and r["groups"]["E"]["margin"] < 0
    assert r["verdict"] == "falsified"


def test_fail_with_positive_direction_is_provisional_not_falsified():
    """功效低：没过判定线但方向为正 ⇒ provisional（confirmed_fail 不映射为 falsified）。"""
    seen = []
    for seed in range(20, 40):
        r = _judge(seed, boost_e=0.4)
        if r["C1"] and not r["C2"] and r["delta"] is not None and r["delta"] > 0:
            seen.append(r["verdict"])
    assert seen and set(seen) == {"provisional"}


def test_too_few_e_segments_untested():
    s0, s1, st = _world(5, e_len=(4, 9), d_len=(300, 400))
    r = r54.judge(CAL, s0, s1, st, batch_id=_open(), n_random=40, n_boot=200, seed=5)
    assert (
        r["groups"]["E"]["n_segments_traded"] < r54.MIN_E_SEGS
        and r["verdict"] == "untested"
    )


def test_no_batch_preview_only_reports_pool():
    s0, s1, st = _world(6)
    r = r54.judge(CAL, s0, s1, st, batch_id=None, n_random=40, n_boot=200, seed=6)
    assert (
        r["verdict"] == "no_batch"
        and r["line"] is None
        and r["random_pool"]["pool_n"] == 40
    )


def test_larger_batch_raises_line():
    """m 从名册读：同一读数，4 人批的判定线不低于单独成批。"""
    a, b = _judge(7, m=1), _judge(7, m=4)
    assert a["line"]["m"] == 1 and b["line"]["m"] == 4
    assert b["line"]["threshold"] >= a["line"]["threshold"] and a["delta"] == b["delta"]


def _args(*extra):
    a = r54._build_parser().parse_args(
        ["--tag", "t", "--n-random", "60", "--n-boot", "200", *extra]
    )
    a.cmdline = "amv_two_day_judgment_study test"
    return a


class TestProductionDirection:
    """注入件全 None（生产路径）：数据加载前过批次门、读完 record_use(synthetic=False) + mark_read 关批。"""

    def _patch(self, monkeypatch, boost=0.0):
        s0, s1, st = _world(8, boost_e=boost)
        monkeypatch.setattr(r54, "_production_regime", lambda: (CAL, s0, s1))
        monkeypatch.setattr(r54, "_production_stats", lambda args: st)

    def test_records_use_and_closes_batch(self, monkeypatch):
        from custos.research import window_usage as wu

        calls = []
        monkeypatch.setattr(
            wu,
            "record_use",
            lambda unit, window, tag, purpose, *, synthetic=False, path=None: (
                calls.append((unit, window, synthetic)) or 3
            ),
        )
        self._patch(monkeypatch)
        args = _args("--batch-id", "b1", "--candidate-id", "r54_s1")
        h = jb.config_hash(r54.TOOL, args)
        jb.open_batch(
            "b1", [{"id": "r54_s1", "config_hash": h, "unit": "R54", "note": "t"}]
        )
        rep = r54.run_study(args)
        assert calls == [("R54", "judgment_2017_2021", False)]
        assert (
            rep["window_usage"]["k"] == 3
            and rep["line"]["m"] == 1
            and rep["verdict"] != "no_batch"
        )
        rows = [
            json.loads(x)
            for x in jb.REGISTRY.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
        assert [r["ev"] for r in rows] == ["open", "claim", "read", "close"]
        with pytest.raises(SystemExit):  # 一批只读一次：再跑被批次门拒
            r54.run_study(_args("--batch-id", "b1", "--candidate-id", "r54_s1"))

    def test_without_batch_rejected_before_loading(self, monkeypatch):
        def boom():
            raise AssertionError("批次门必须在数据加载之前")

        monkeypatch.setattr(r54, "_production_regime", boom)
        with pytest.raises(SystemExit):
            r54.run_study(_args())

    def test_hash_mismatch_rejected(self, monkeypatch):
        self._patch(monkeypatch)
        jb.open_batch(
            "b1",
            [
                {
                    "id": "r54_s1",
                    "config_hash": "deadbeefdeadbeef",
                    "unit": "R54",
                    "note": "",
                }
            ],
        )
        with pytest.raises(SystemExit):
            r54.run_study(_args("--batch-id", "b1", "--candidate-id", "r54_s1"))

    def test_snapshot_mode_rejected(self, monkeypatch):
        monkeypatch.setattr(jb, "is_snapshot_mode", lambda: True)
        with pytest.raises(SystemExit):
            r54.run_study(_args("--batch-id", "b1", "--candidate-id", "r54_s1"))


def test_synthetic_run_does_not_touch_batch_or_ledger(monkeypatch, tmp_path):
    from custos.research import window_usage as wu

    s0, s1, st = _world(9)
    seen = []
    monkeypatch.setattr(jb, "claim_read", lambda *a, **k: seen.append("claim"))
    rc = r54.main(
        [
            "--tag",
            "s",
            "--n-random",
            "40",
            "--n-boot",
            "200",
            "--out-dir",
            str(tmp_path),
        ],
        regime_fn=lambda: (CAL, s0, s1),
        stats_fn=lambda a: st,
    )
    assert (
        rc == 0 and seen == [] and not jb.REGISTRY.exists() and not wu.LEDGER.exists()
    )
    rep = json.loads(
        (tmp_path / "_amv_two_day_judgment__s.json").read_text(encoding="utf-8")
    )
    assert rep["verdict"] == "no_batch" and rep["window_usage"]["k"] is None


def test_calendar_past_judgment_end_refused(tmp_path):
    s0, s1, st = _world(10)
    rc = r54.main(
        ["--tag", "c", "--out-dir", str(tmp_path)],
        regime_fn=lambda: (CAL + ["2022-01-04"], s0, s1),
        stats_fn=lambda a: st,
    )
    assert rc == 2 and not list(tmp_path.iterdir())


def test_empty_guard(tmp_path):
    s0, s1, _st = _world(11)
    rc = r54.main(
        ["--tag", "e", "--out-dir", str(tmp_path)],
        regime_fn=lambda: (CAL, s0, s1),
        stats_fn=lambda a: {"days": {}, "n_open_end": 0},
    )
    assert rc == 2 and not list(tmp_path.iterdir())


def test_print_config_hash_does_not_touch_data(monkeypatch, capsys):
    def boom():
        raise AssertionError("打印哈希不得碰数据")

    monkeypatch.setattr(r54, "_production_regime", boom)
    assert r54.main(["--print-config-hash", "--tag", "x", "--warm-procs", "8"]) == 0
    out = capsys.readouterr().out.strip()
    # tag / warm_procs 不进冻结哈希 ⇒ 与缺省参数的指纹相同
    assert (
        out
        == f"{r54.TOOL}:{jb.config_hash(r54.TOOL, r54._build_parser().parse_args([]))}"
    )


def world_report(tmp_path):
    """result_digest 夹具（合成，带批次）。"""
    s0, s1, st = _world(12, boost_e=1.0)
    args = _args("--batch-id", _open(), "--out-dir", str(tmp_path))
    return r54.run_study(args, regime_fn=lambda: (CAL, s0, s1), stats_fn=lambda a: st)


def test_report_shape(tmp_path):
    rep = world_report(tmp_path)
    assert rep["unit"] == "R54" and rep["verdict"] in (
        "candidate",
        "provisional",
        "falsified",
        "untested",
    )
    assert rep["segments"] and all("year_L_margin" in s for s in rep["segments"])
    assert rep["span"][0].startswith("2017-01") and rep["span"][1] <= "2021-12-31"
    assert (
        rep["random_pool"]["method"] == "whole_segment_permutation"
        and rep["random_pool"]["n_e_units"] > 0
    )
    assert rep["power"]["m"] == 1 and set(rep["power"]["pass_prob"]) == {
        "0.15",
        "0.075",
    }
