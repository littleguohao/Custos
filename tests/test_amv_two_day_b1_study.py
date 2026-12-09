# -*- coding: utf-8 -*-
"""R53 amv_two_day_b1_study（v0.673 探索单元）：零假设两连测（成簇）+ 回归哨兵（下一步规则）+ 状态重放分组 + 段末不读 + 护栏。"""

from __future__ import annotations

import random

import numpy as np
import pandas as pd
import pytest

from custos.research import amv_two_day_b1_study as tds
from custos.research import criteria_kit as kit

CAL_A = [str(d)[:10] for d in pd.bdate_range("2005-01-03", "2011-12-30")]
CAL_B = [str(d)[:10] for d in pd.bdate_range("2022-01-03", "2025-12-31")]
CALENDAR = CAL_A + CAL_B


def _pattern(cal, rng):
    """D → E → D → L 循环（段长随机）⇒ 逐日组；返回 (s0, s1) 查询函数与组表。"""
    grp, k = {}, 0
    order = ("D", "E", "D", "L")
    j = 0
    while k < len(cal):
        g = order[j % 4]
        ln = rng.randint(12, 22) if g == "D" else rng.randint(4, 9)
        for d in cal[k : k + ln]:
            grp[d] = g
        k += ln
        j += 1
    return grp


def _world(seed, *, boost_e=0.0, per_day=25):
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    grp = {**_pattern(CAL_A, rng), **_pattern(CAL_B, rng)}

    def s0(d):
        return "做多" if grp.get(d) == "L" else "空头"

    def s1(d):
        return "做多" if grp.get(d) in ("L", "E") else "空头"

    stats = {w: {"days": {}, "n_open_end": 0} for w in tds.SEGS}
    shock, prev = 0.0, None
    for d in CALENDAR:
        w = "mining_a" if d < "2017" else "mining_b"
        if grp[d] != prev:  # 段级冲击：同段交易同向偏移（成簇）
            shock, prev = float(nrng.normal(0, 1.5)), grp[d]
        mu = 0.3 + shock + (boost_e if grp[d] == "E" else 0.0)
        r = nrng.normal(mu, 6.0, per_day)
        row = np.zeros(len(tds.COLS))
        row[tds._BASE] = kit.margin_sums(r)
        row[tds._SIDE] = kit.margin_sums(r - 0.25)
        row[tds._ALT] = kit.margin_sums(np.maximum(r, -7.0))
        row[tds._IX["n_big"]] = float((r >= 20).sum())
        row[tds._IX["n_stop"]] = float((r <= -10).sum())
        row[tds._IX["s_hold"]] = 12.0 * per_day
        stats[w]["days"][d] = row
    return s0, s1, stats


def _explore(seed, **kw):
    s0, s1, st = _world(seed, **kw)
    return tds.explore(CALENDAR, s0, s1, st, n_random=60, n_boot=400, seed=seed)


def test_null_calibration_two_runs_not_worth():
    """零假设（组与收益无关、段级成簇）：两次独立种子下一步都不是「值得验证」。"""
    for seed in (1, 2):
        r = _explore(seed)
        assert r["next_step"]["value"] != "值得验证", r["next_step"]


def test_sentinel_true_effect_worth_validating():
    """回归哨兵：E 日收益系统性 +4pp ⇒ A 段 E 在随机池分位 ≥0.9、两段 E − L >−0.05 ⇒「值得验证」。"""
    r = _explore(3, boost_e=4.0)
    ns = r["next_step"]
    assert ns["value"] == "值得验证", ns
    a = r["windows"]["mining_a"]
    assert (
        a["s0_long_not_s1"] == 0 and a["random_pool"]["E_percentile"] >= tds.PCTL_WORTH
    )
    assert a["E_minus_D"]["point"] > 0


def test_negative_effect_not_worth():
    r = _explore(4, boost_e=-4.0)
    assert r["next_step"]["value"] == "不值得", r["next_step"]


def test_too_few_e_segments_cannot_tell():
    """A 段 E 有交易的段 <20 ⇒「判断不了」。"""
    s0, s1, st = _world(5)
    st["mining_a"]["days"] = {
        d: v for d, v in st["mining_a"]["days"].items() if d >= "2011-06-01"
    }
    r = tds.explore(CALENDAR, s0, s1, st, n_random=30, n_boot=200, seed=5)
    assert r["windows"]["mining_a"]["groups"]["E"]["n_segments_traded"] < tds.MIN_SEGS
    assert r["next_step"]["value"] == "判断不了"


def test_pool_percentile():
    assert tds.pool_percentile([1.0, 2.0, 3.0, 4.0], 3.0) == 0.625
    assert (
        tds.pool_percentile([], 1.0) is None
        and tds.pool_percentile([1.0], None) is None
    )


def test_state_maps_two_day_flip_makes_E_days():
    """台账增量：−3% 进空头 → +2.5% / +2.0%（两日合计 4.5%）⇒ S1 做多、S0 仍空头（E）→ +4.5% 单日 ⇒ 两边做多（L）→ −2.5% 两边空头。"""
    cal = [str(d)[:10] for d in pd.bdate_range("2023-01-02", periods=12)]
    chg = [-3.0, 0.5, 2.5, 2.0, 1.0, -1.0, 4.5, 0.2, -2.5, 0.3, 2.1, 1.0]
    recs = [{"date": d, "change_pct": c} for d, c in zip(cal, chg)]
    s0, s1 = tds.state_maps(recs, cal)
    grp, seg, bad = tds.day_groups(cal, s0, s1)
    assert [grp[d] for d in cal] == [
        "D",
        "D",
        "D",
        "E",
        "E",
        "E",
        "L",
        "L",
        "D",
        "D",
        "D",
        "D",
    ]
    assert bad == 0 and seg[cal[3]] == seg[cal[5]] != seg[cal[6]]
    assert s1(cal[-1]) == "空头"  # 2.1 + 1.0 = 3.1 <4 不翻多


def test_random_arm_blocks_match_e_lengths_and_stay_in_d():
    s0, s1, st = _world(5)
    days = tds.window_days(CALENDAR, "mining_a")
    grp, _seg, _bad = tds.day_groups(days, s0, s1)
    rng = random.Random(0)
    arm = tds.random_arm(days, st["mining_a"]["days"], grp, rng)
    assert arm is not None and arm["n_segments_traded"] == len(
        tds._runs(days, grp, "E")
    )


def test_code_day_stats_never_reads_past_segment_end():
    """K 线截到段末：段外剧变不改变任何逐日汇总；进场日都在段内且不晚于隔离带。"""
    rng = np.random.default_rng(0)
    n = 900
    c = 10 * np.cumprod(1 + rng.normal(0, 0.025, n))
    df = pd.DataFrame(
        {
            "date": [str(d)[:10] for d in pd.bdate_range("2014-01-01", periods=n)],
            "open": c * 1.002,
            "high": c * 1.02,
            "low": c * 0.98,
            "close": c,
            "volume": rng.lognormal(13, 0.4, n),
        }
    )
    a = tds.code_day_stats("600001", df, "mining_a")
    df2 = df.copy()
    cut = df2.index[df2["date"] > "2016-12-31"]
    assert len(cut)
    df2.loc[cut, ["open", "high", "low", "close"]] *= 3
    b = tds.code_day_stats("600001", df2, "mining_a")
    assert a["days"] and a["days"].keys() == b["days"].keys()
    assert all(np.array_equal(a["days"][d], b["days"][d]) for d in a["days"])
    dl = tds.lw.entry_deadline(tds.SEGS["mining_a"][1])
    assert all(d <= dl for d in a["days"])


def test_snapshot_mode_refuses(monkeypatch, tmp_path):
    from custos.research import backtest_factors as bt

    monkeypatch.setattr(bt, "is_snapshot_mode", lambda: True)
    with pytest.raises(RuntimeError, match="快照模式"):
        tds._production_regime()
    rc = tds.main(["--tag", "s", "--out-dir", str(tmp_path)], stats_fn=lambda a: {})
    assert rc == 2 and not list(tmp_path.iterdir())


def test_empty_guard(tmp_path):
    s0, s1, _st = _world(6)
    rc = tds.main(
        ["--tag", "e", "--out-dir", str(tmp_path)],
        regime_fn=lambda: (CALENDAR, s0, s1),
        stats_fn=lambda a: {w: {"days": {}, "n_open_end": 0} for w in tds.SEGS},
    )
    assert rc == 2 and not list(tmp_path.iterdir())


def world_report(tmp_path):
    """result_digest 夹具。"""
    s0, s1, st = _world(7, boost_e=1.0)
    args = tds._build_parser().parse_args(
        [
            "--tag",
            "t",
            "--n-random",
            "20",
            "--n-boot",
            "200",
            "--out-dir",
            str(tmp_path),
        ]
    )
    args.cmdline = "amv_two_day_b1_study test"
    return tds.run_study(
        args, regime_fn=lambda: (CALENDAR, s0, s1), stats_fn=lambda a: st
    )


def test_report_shape(tmp_path):
    rep = world_report(tmp_path)
    assert rep["unit"] == "R53" and rep["next_step"]["value"] in (
        "值得验证",
        "不值得",
        "判断不了",
    )
    assert "verdict" not in rep and "C1" not in rep  # v0.673 探索单元不出判决
    assert len(rep["perfect_b1_states"]) == 10
    a = rep["windows"]["mining_a"]
    assert set(a["groups"]) == {"L", "E", "D", "N"} and a["power"]["n_segments"] > 0
    assert a["by_year"] and a["E_minus_L_side_cost"]["point"] is not None


# ── v0.672 review 修订 ───────────────────────────────────────────────────────


def test_production_regime_cuts_ledger_and_calendar_before_holdout(monkeypatch):
    """P1：台账与上证日历在重放前物理截到 2026-09-04——冻结期记录不进重放、不进日历。"""
    from custos.datasource.local_tdx import local_tdx_data
    from custos.research import backtest_factors as bt

    days = [str(d)[:10] for d in pd.bdate_range("2026-08-24", "2026-09-18")]
    recs = [
        {"date": d, "change_pct": (9.0 if d >= "2026-09-05" else -3.0)} for d in days
    ]
    monkeypatch.setattr(bt, "is_snapshot_mode", lambda: False)
    monkeypatch.setattr(bt, "_amv_ledger_records", lambda *a, **k: list(recs))
    monkeypatch.setattr(
        local_tdx_data,
        "get_ohlcv_table",
        lambda *a, **k: pd.DataFrame({"date": days, "close": 1.0}),
    )
    seen = {}

    def spy(records, calendar):
        seen["r"], seen["c"] = records, calendar
        return (lambda d: "空头"), (lambda d: "空头")

    monkeypatch.setattr(tds, "state_maps", spy)
    cal, _s0, _s1 = tds._production_regime()
    assert max(r["date"] for r in seen["r"]) <= tds.DATA_END == "2026-09-04"
    assert max(seen["c"]) <= tds.DATA_END and max(cal) <= tds.DATA_END


def test_run_study_refuses_calendar_touching_holdout(tmp_path):
    s0, s1, st = _world(9)
    cal = CALENDAR + ["2026-09-07"]
    rc = tds.main(
        ["--tag", "h", "--out-dir", str(tmp_path)],
        regime_fn=lambda: (cal, s0, s1),
        stats_fn=lambda a: st,
    )
    assert rc == 2 and not list(tmp_path.iterdir())


def test_neutral_days_form_own_group_and_stay_out_of_random_pool():
    """P2：中性日单列 N，不进 D、不进 C4 随机池；E 要求 S0 为空头。"""
    days = CAL_A[:400]
    neutral = set(days[:30])

    def s0(d):
        return (
            "中性" if d in neutral else ("做多" if days.index(d) % 40 < 6 else "空头")
        )

    def s1(d):
        if d in neutral:
            return (
                "做多" if d in days[:5] else "中性"
            )  # S0 中性而 S1 做多 ⇒ 也归 N，不算 E
        return "做多" if days.index(d) % 40 < 12 else "空头"

    grp, _seg, _bad = tds.day_groups(days, s0, s1)
    assert {grp[d] for d in neutral} == {"N"}
    assert "E" in grp.values() and "D" in grp.values()
    stats = {d: np.ones(len(tds.COLS)) for d in days}
    rng = random.Random(1)
    for _ in range(20):
        arm = tds.random_arm(days, stats, grp, rng)
        if arm is None:
            continue
        assert all(grp[d] == "D" for b in arm["blocks"] for d in b)
        assert not neutral & {d for b in arm["blocks"] for d in b}


def test_count_defaults_to_resolve_count(monkeypatch):
    """P3：--count 缺省 None ⇒ 生产路径走 load_window.resolve_count。"""
    from custos.research import backtest_factors as bt
    from custos.research import exit_c5_terminal as ect

    args = tds._build_parser().parse_args(["--codes", "600000"])
    assert args.count is None
    monkeypatch.setattr(bt, "_resolve_universe", lambda ns, ap: [])
    seen = {}
    monkeypatch.setattr(
        ect, "check_reach", lambda count, start: seen.setdefault("count", count)
    )
    tds._production_stats(args)
    assert (
        seen["count"]
        == tds.lw.resolve_count(None, tds.lw.SEG_MINING_A[0])
        == args.count
    )
