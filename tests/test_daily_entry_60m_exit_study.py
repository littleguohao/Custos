"""R58 daily_entry_60m_exit_study（v0.694）：60 分钟出场引擎（阻力 / 站稳后连续跌破 / 止损）、随机卖点表、
逐票记录、C4 零假设两连测（成簇）+ 真效应哨兵 + 回归哨兵（逐信号抽签）、护栏与产物字段。"""

from __future__ import annotations

import json
import random

import numpy as np
import pytest

from custos.research import daily_entry_60m_exit_study as de
from custos.research import result_digest
from test_right_side_60m_study import _arr, _daily, _m60_from_daily

# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------


def test_resistance_once_sells():
    # 买价 9.8（信号日收盘），t0=4；第 5 根触及 BBI×0.99 收在下方，第 6 根收得更低 ⇒ BBI 成为阻力，第 6 根收盘卖
    c = [9.8] * 4 + [9.8, 9.95, 9.90] + [9.9] * 20
    h = np.asarray(c) + 0.02
    h[5] = 9.95
    r = de.exit_60m(_arr(c, h=h), 4, 9.8)
    assert r["reason"] == "resist" and r["m"] == 6 and r["stood"] is None
    assert r["ret"] == pytest.approx(9.90 / 9.8 - 1)
    # S1：要受压 2 次 ⇒ 这一次不卖
    with pytest.raises(de._Edge):
        de.exit_60m(_arr(c, h=h), 4, 9.8, press_max=2)


def test_failed_cross_counts_as_resistance():
    c = [9.8] * 4 + [10.2, 9.9] + [9.8] * 20  # 第 4 根上穿、第 5 根跌回
    r = de.exit_60m(_arr(c), 4, 9.8)
    assert r["reason"] == "resist" and r["m"] == 5


def test_stood_then_two_consecutive_breaks():
    c = [9.8] * 4 + [10.2, 10.1, 10.4, 9.9, 10.1, 9.95, 9.9] + [9.9] * 10
    r = de.exit_60m(_arr(c), 4, 9.8)
    assert (
        r["stood"] == 5 and r["reason"] == "bbi2" and r["m"] == 10
    )  # 第 7 根单根跌破不算，第 9、10 根连续
    assert r["ret"] == pytest.approx(9.9 / 9.8 - 1)
    # S2：累计跌破 2 次（第 7 根、第 9 根）⇒ 第 9 根就卖
    r2 = de.exit_60m(_arr(c), 4, 9.8, breaks="count")
    assert r2["reason"] == "bbi2" and r2["m"] == 9


def test_stop_and_next_open_fill():
    c = [10.0] * 4 + [9.5, 8.95, 8.9] + [8.9] * 10
    r = de.exit_60m(_arr(c, b=12.0), 4, 10.0)
    assert r["reason"] == "stop" and r["m"] == 5
    a = _arr(c, b=12.0)
    a["o"][6] = 8.8
    r2 = de.exit_60m(a, 4, 10.0, fill="next_open")
    assert r2["ret"] == pytest.approx(8.8 / 10.0 - 1)


def test_next_open_fill_rejects_gap():
    c = [10.0] * 4 + [9.5, 8.95, 8.9] + [8.9] * 10
    a = _arr(c, b=12.0)
    a["ok"][6] = False
    with pytest.raises(de._Gap):
        de.exit_60m(a, 4, 10.0, fill="next_open")


def test_until_day_and_gap():
    c = [9.0] * 40
    r = de.exit_60m(_arr(c), 4, 9.0, use_stop=False, until_day=3)
    assert r["reason"] == "none" and r["m"] == 16
    a = _arr(c)
    a["ok"][8] = False
    with pytest.raises(de._Gap):
        de.exit_60m(a, 4, 9.0)


def test_random_path_stops_and_freezes():
    c = np.full(400, 10.0)
    c[4:10] = [10.5, 10.2, 8.9, 9.5, 11.0, 12.0]  # 第 3 根触到 −10% ⇒ 之后都按 8.9
    p = de.random_path(_arr(c), 4, 10.0)
    assert len(p) == de.H_CAP
    assert p[0] == pytest.approx(5.0) and p[1] == pytest.approx(2.0)
    assert np.allclose(p[2:], -11.0)
    a = _arr(np.full(400, 10.0))
    a["ok"][10] = False
    q = de.random_path(a, 4, 9.0)
    assert np.allclose(q[6:], q[5])  # 缺日之后按缺日前最后一根


# ---------------------------------------------------------------------------
# 逐票
# ---------------------------------------------------------------------------


def test_code_records_shape_and_segment_end():
    df = _daily(900, start="2013-01-01", seed=4)
    regime = {d: "做多" for d in df["date"]}
    recs, drops = de.code_records(
        "600001",
        df,
        _m60_from_daily(df),
        regime,
        "mining_a",
        ("2000-01-01", "2016-12-31"),
    )
    assert recs, drops
    x = recs[0]
    assert set(x["ret"]) == set(de.ARMS) and len(x["rand"]) == de.H_CAP
    assert x["reason"] in {"resist", "bbi2", "stop"}
    for r in recs:
        h = min(r["hold"], de.H_CAP)
        assert r["rand"][h - 1] - 0.25 == pytest.approx(
            r["ret"]["N"], abs=1e-3
        )  # 随机表在 N 的卖点上与 N 一致
    df2 = df.copy()
    cut = df2.index[df2["date"] > "2016-12-31"]
    df2.loc[cut, ["open", "high", "low", "close"]] *= 3
    recs2, _ = de.code_records(
        "600001",
        df2,
        _m60_from_daily(df2),
        regime,
        "mining_a",
        ("2000-01-01", "2016-12-31"),
    )
    assert [r["ret"] for r in recs] == [r["ret"] for r in recs2]


# ---------------------------------------------------------------------------
# 成簇合成世界（C4 校准）
# ---------------------------------------------------------------------------


def _world(seed, *, edge=0.0, n_clusters=120, per=8):
    """同簇共用一条价格路径（同票相邻信号的后市相同，随卖点 h 变化）、同簇同持有长度；
    零假设下 N 的持有长度与路径无关（等于在自己的路径上随机挑一根卖）。"""
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    out = {"mining_a": [], "mining_b": []}
    years = {"mining_a": list(range(2005, 2016)), "mining_b": [2022, 2023, 2024]}
    for seg in out:
        for c in range(n_clusters):
            code = f"{600000 + c}"
            u = float(nrng.normal(0, 3))
            hold = rng.randrange(1, 60)
            y = rng.choice(years[seg])
            i0 = rng.randrange(400, 3000)
            path = u + np.cumsum(nrng.normal(0, 1.5, de.H_CAP))
            for k in range(per):
                rand = (path + nrng.normal(0, 0.5, de.H_CAP)).astype(np.float32)
                n_ret = float(rand[hold - 1]) - 0.25 + edge
                b0 = u + float(nrng.normal(0, 4)) - 0.25
                out[seg].append(
                    {
                        "code": code,
                        "i": i0 + k,
                        "date": f"{y}-06-{10 + k:02d}",
                        "_seg": seg,
                        "year": y,
                        "b0": b0,
                        "b0_gross": b0 + 0.25,
                        "ret": {a: n_ret for a in de.ARMS},
                        "gross": {a: n_ret + 0.25 for a in de.ARMS},
                        "hold": hold,
                        "reason": "bbi2",
                        "stood": True,
                        "above_at_buy": False,
                        "d1_src": "live",
                        "n_next_open": n_ret,
                        "rand": rand,
                    }
                )
    return out


#: 校准口径：60 簇 × 每窗、100 臂、20 个种子（开发机实测：整簇抽签 0/20 误判，逐信号抽签 5/20）
NULL_SEEDS = tuple(range(1, 21))


def _c4(seed, **kw):
    res = de.judge(_world(seed, n_clusters=60, **kw), n_random=100, seed=seed)
    return res["N"]["c4"]["state"], res


def test_null_calibration_two_runs():
    for seed in (1, 2):
        st, res = _c4(seed)
        assert st != "confirmed_pass", res["N"]["c4"]


def test_sentinel_true_exit_effect_detected():
    st, res = _c4(7, edge=3.0)
    assert st == "confirmed_pass", res["N"]["c4"]


def test_regression_sentinel_per_signal_draw_breaks_calibration(monkeypatch):
    """逐信号抽持有长度（不整簇）⇒ 同簇同长度的相关被拆散，池偏窄 ⇒ 零假设世界出现误判。"""
    ok = [_c4(s)[0] for s in NULL_SEEDS]
    assert ok.count("confirmed_pass") <= 2, ok  # ≤10% 帽
    monkeypatch.setattr(de, "DRAW_PER_SIGNAL", True)
    bad = [_c4(s)[0] for s in NULL_SEEDS]
    assert bad.count("confirmed_pass") >= 4, bad


# ---------------------------------------------------------------------------
# 端到端
# ---------------------------------------------------------------------------


def _args(tmp_path, *extra):
    a = de._build_parser().parse_args(
        ["--tag", "t", "--n-random", "20", "--out-dir", str(tmp_path), *extra]
    )
    a.cmdline = "daily_entry_60m_exit_study test"
    return a


def _meta():
    return {
        "segments": {
            "mining_a": ["2000-01-01", "2016-12-31"],
            "mining_b": ["2022-01-01", "2024-12-31"],
        },
        "cache": {"code_sha": "x", "built_at": "t", "splice": {"pass": False}},
        "n_codes_excluded_bj": 3,
        "drops": {"mining_a.gap": 1},
    }


def world_report(tmp_path):
    """result_digest 夹具。"""
    return de.run_study(
        _args(tmp_path), recs_fn=lambda a: (_world(5, n_clusters=50), _meta())
    )


def test_run_study_shape_and_digest(tmp_path):
    rep = world_report(tmp_path)
    assert rep["kind"] == "r58" and set(rep["verdicts"]) == {"N"}
    assert rep["arms"]["D1"]["role"] == "descriptive" and "c4" not in rep["arms"]["D1"]
    assert rep["window_usage"]["window"] == "not_read"
    _, missing = result_digest.extract("r58", json.loads(json.dumps(rep, default=str)))
    assert missing == []


def test_empty_guard_and_window_guard(tmp_path):
    rc = de.main(
        ["--tag", "e", "--out-dir", str(tmp_path)],
        recs_fn=lambda a: ({"mining_a": [], "mining_b": []}, _meta()),
    )
    assert rc == 2 and not list(tmp_path.iterdir())
    meta = _meta()
    meta["segments"]["mining_b"] = ["2021-01-01", "2024-12-31"]
    with pytest.raises(RuntimeError, match="窗口校验失败"):
        de.run_study(
            _args(tmp_path), recs_fn=lambda a: (_world(5, n_clusters=10), meta)
        )
