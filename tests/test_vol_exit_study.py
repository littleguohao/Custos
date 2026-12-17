"""R57 vol_exit_study（v0.689）：引擎 BBI 下移参数、档位映射、C4 零假设两连测（成簇）+ 真效应哨兵 + 回归哨兵（逐信号抽 σ）、护栏。"""

from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd
import pytest

from custos.research import backtest_factors as bt
from custos.research import plan_rules_replay as prr
from custos.research import vol_exit_study as ves

# ---------------------------------------------------------------------------
# 引擎：bbi_exit_band
# ---------------------------------------------------------------------------


def _df(closes):
    c = np.asarray(closes, float)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2023-01-02", periods=len(c)),
            "open": c,
            "high": c * 1.002,
            "low": c * 0.998,
            "close": c,
            "volume": np.full(len(c), 1e6),
        }
    )


def test_bbi_band_delays_break_and_zero_is_identical():
    closes = [9.5, 10.5, 10.4, 9.9, 9.85, 10.3, 10.2, 9.7, 9.6, 9.5, 9.4]
    df = _df(closes)
    bbi = pd.Series(np.full(len(closes), 10.0))
    kw = {**prr.LIVE_PARAMS, "scale_out_frac": 0.0}
    base = bt.simulate_b1_trade(df, 0, bbi, **kw)
    zero = bt.simulate_b1_trade(df, 0, bbi, **kw, bbi_exit_band=0.0)
    wide = bt.simulate_b1_trade(df, 0, bbi, **kw, bbi_exit_band=0.02)
    assert base == zero
    assert (
        base["reason"] == "bbi_exit" and base["exit_idx"] == 4
    )  # 9.9、9.85 两日跌破 BBI
    assert (
        wide["reason"] == "bbi_exit" and wide["exit_idx"] == 8
    )  # 判定线 9.8：9.7、9.6 才算两日跌破


# ---------------------------------------------------------------------------
# 档位映射
# ---------------------------------------------------------------------------


def test_levels_mapping():
    med = 0.025
    tab, lv = ves.levels("S", [med, 0.5 * med, 0.85 * med, 2 * med], med)
    assert tab == "stop" and [ves.STOP_GRID[k] for k in lv] == [10.0, 7.0, 8.5, 10.0]
    tab, lv = ves.levels("V1", [0.02, 0.5], med)
    assert tab == "band" and [ves.BAND_GRID[k] for k in lv] == [
        0.01,
        0.08,
    ]  # 0.5σ；超上限夹到 8%
    _, lv = ves.levels("F2", [0.01, 0.04], med)
    assert [ves.BAND_GRID[k] for k in lv] == [0.025, 0.025]  # 所有票同一幅度 = σ_med
    _, lv = ves.levels("B0", [0.01], med)
    assert ves.STOP_GRID[lv[0]] == 10.0


# ---------------------------------------------------------------------------
# 成簇合成世界
# ---------------------------------------------------------------------------


def _world(seed, *, edge=0.0, n_clusters=150, per=8):
    """同簇同 σ、同簇随机效应 u（成簇）；零假设下下移档对收益的影响与 σ 无关，edge>0 时收益在「下移 = 自身 σ」处最高。"""
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    out = {s: [] for s in ves.SEGS}
    years = {"mining_a": list(range(2005, 2016)), "mining_b": [2022, 2023, 2024, 2025]}
    bands = np.asarray(ves.BAND_GRID)
    for seg in ves.SEGS:
        for c in range(n_clusters):
            code = f"{600000 + c}"
            sig = float(np.clip(nrng.lognormal(np.log(0.025), 0.35), 0.008, 0.07))
            u = float(nrng.normal(0, 1))
            y = rng.choice(years[seg])
            i0 = rng.randrange(400, 3000)
            for k in range(per):
                base = float(nrng.normal(0.8, 6.0))
                stop = np.full(len(ves.STOP_GRID), base)
                band = base + u * 3.0 * bands / bands[-1]
                if edge:
                    band = band + edge * (
                        1 - np.minimum(np.abs(bands - sig) / sig, 2.0)
                    )
                out[seg].append(
                    {
                        "code": code,
                        "i": i0 + k,
                        "date": f"{y}-06-{10 + k:02d}",
                        "_seg": seg,
                        "year": y,
                        "sigma": sig,
                        "sigma60": sig,
                        "edge": False,
                        "stop": stop,
                        "band": band,
                        "hold_stop": np.full(len(ves.STOP_GRID), 10),
                        "hold_band": np.full(len(ves.BAND_GRID), 10),
                        "why_stop": np.zeros(len(ves.STOP_GRID), dtype=int),
                        "why_band": np.zeros(len(ves.BAND_GRID), dtype=int),
                    }
                )
    return out


def _c4(seed, **kw):
    w = _world(seed, **kw)
    mats = {s: ves.window_matrix(w[s]) for s in ves.SEGS}
    med = float(np.median(np.concatenate([m["sigma"] for m in mats.values()])))
    res = ves.judge(mats, sigma_med=med, n_random=60, seed=seed)
    return {a: res["arms"][a]["c4"]["state"] for a in ves.ARMS}, res


NULL_SEEDS = (1, 2, 3, 4, 5, 6)


def test_null_calibration_two_runs():
    """零假设（下移档的影响与自身 σ 无关、同簇成簇）：两次独立种子下 V1 / V2 的 C4 都不过。"""
    for seed in (1, 2):
        st, _ = _c4(seed)
        assert st["V1"] != "confirmed_pass" and st["V2"] != "confirmed_pass", st


def test_sentinel_own_sigma_effect_detected():
    """真效应：收益在「下移 = 自身 σ」处最高 ⇒ V2（1 倍 σ）过 C4，且两窗都好于固定幅度对照 F2。"""
    st, res = _c4(7, edge=4.0)
    assert st["V2"] == "confirmed_pass", res["arms"]["V2"]["c4"]
    assert res["arms"]["V2"]["beats_fixed_twin"] is True


def test_regression_sentinel_per_signal_draw_breaks_calibration(monkeypatch):
    """回归哨兵：随机臂逐信号独立抽 σ（不整簇）⇒ 池方差被低估 ⇒ 零假设世界里出现误判，校准必须失败。"""
    ok = [_c4(s)[0] for s in NULL_SEEDS]
    assert not any(v == "confirmed_pass" for st in ok for v in st.values()), ok
    monkeypatch.setattr(ves, "DRAW_PER_SIGNAL", True)
    bad = [_c4(s)[0] for s in NULL_SEEDS]
    assert any(v == "confirmed_pass" for st in bad for v in st.values()), bad


# ---------------------------------------------------------------------------
# 端到端
# ---------------------------------------------------------------------------


def _args(tmp_path, *extra):
    a = ves._build_parser().parse_args(
        ["--tag", "t", "--n-random", "20", "--out-dir", str(tmp_path), *extra]
    )
    a.cmdline = "vol_exit_study test"
    return a


def world_report(tmp_path):
    """result_digest 夹具。"""
    return ves.run_study(_args(tmp_path), recs_fn=lambda a: _world(5, n_clusters=60))


def test_run_study_shape(tmp_path):
    rep = world_report(tmp_path)
    assert (
        rep["kind"] == "r57"
        and rep["sigma_bars"] == 120
        and rep["stop_range"] == [7.0, 10.0]
    )
    assert set(rep["arms"]) == {"S", "V1", "V2"} and set(rep["controls"]) == {
        "F1",
        "F2",
    }
    assert all(
        v["c4"]["state"] == "provisional" for v in rep["arms"].values()
    )  # 池 20 < 50
    assert set(rep["desc"]["V2"]["mining_b"]["terciles_sigma120"]) == {
        "low",
        "mid",
        "high",
    }
    assert rep["window_usage"]["window"] == "not_read"


def test_edge_and_no_sigma_dropped(tmp_path):
    w = _world(5, n_clusters=60)
    w["mining_a"][0]["edge"] = True
    w["mining_b"].append(
        {
            "code": "600999",
            "i": 9,
            "date": "2023-01-01",
            "_seg": "mining_b",
            "no_sigma": True,
        }
    )
    rep = ves.run_study(_args(tmp_path), recs_fn=lambda a: w)
    assert rep["n_edge_dropped"]["mining_a"] == 1 and rep["n_no_sigma"]["mining_b"] == 1
    assert rep["n_signals"]["mining_a"] == 60 * 8 - 1


def test_empty_guard_no_artifact(tmp_path):
    rc = ves.main(
        ["--tag", "e", "--out-dir", str(tmp_path)],
        recs_fn=lambda a: {s: [] for s in ves.SEGS},
    )
    assert rc == 2 and not list(tmp_path.glob("*.json"))


def test_window_guard_rejects_judgment(monkeypatch, tmp_path):
    monkeypatch.setattr(
        ves, "SEGS", {**ves.SEGS, "mining_a": ("2017-01-01", "2021-12-31")}
    )
    with pytest.raises(RuntimeError, match="窗口校验失败"):
        ves.run_study(_args(tmp_path), recs_fn=lambda a: _world(5, n_clusters=10))


def test_main_writes_artifact_and_registered(tmp_path):
    from custos.research import __main__ as entry

    rc = ves.main(
        ["--tag", "m", "--n-random", "20", "--out-dir", str(tmp_path)],
        recs_fn=lambda a: _world(5, n_clusters=40),
    )
    out = tmp_path / "_vol_exit__m.json"
    assert rc == 0 and json.loads(out.read_text(encoding="utf-8"))["unit"] == "R57"
    assert "vol_exit_study" in entry.TOOLS


def test_audit_keep_open_end_and_time_cap_no_edge():
    """段末剔除偏差审计（v0.696）：缺省同预注册（段末未平 ⇒ edge 剔除）；keep_open ⇒ 不剔、按段末收盘标记；
    max_hold ⇒ 所有档统一时间止损。"""
    rng = np.random.default_rng(1)
    n = 900
    c = 10 * np.cumprod(1 + rng.normal(0.001, 0.02, n))
    df = pd.DataFrame(
        {
            "date": [str(d)[:10] for d in pd.bdate_range("2013-06-03", periods=n)],
            "open": c,
            "high": c * 1.01,
            "low": c * 0.99,
            "close": c,
            "volume": np.full(n, 1e6),
        }
    )
    regime = {d: "做多" for d in df["date"]}
    base = ves.code_records("600001", df, regime, "mining_a")
    kept = ves.code_records("600001", df, regime, "mining_a", keep_open=True)
    assert [x["date"] for x in base] == [x["date"] for x in kept]
    assert not any(x.get("edge") for x in kept)
    for x, y in zip(base, kept):
        if not x.get("edge") and not x.get("no_sigma"):
            assert np.array_equal(x["stop"], y["stop"])  # 已实现的笔逐位不变
    capped = ves.code_records(
        "600001", df, regime, "mining_a", max_hold=5, keep_open=True
    )
    ok = [x for x in capped if not x.get("no_sigma")]
    assert ok and all(int(np.max(x["hold_stop"])) <= 5 for x in ok)
