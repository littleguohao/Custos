"""R55 right_side_60m_study（v0.693）：进场扫描 / 两段持有引擎、复权映射与缺日、逐票记录、
C4 零假设两连测（成簇）+ 真效应哨兵 + 回归哨兵（逐信号抽签）、护栏与产物字段。"""

from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd
import pytest

from custos.research import criteria_kit as kit
from custos.research import result_digest
from custos.research import right_side_60m_study as rs

# ---------------------------------------------------------------------------
# 引擎夹具：每日 4 根，dayi = k // 4
# ---------------------------------------------------------------------------


def _arr(c, *, h=None, lo=None, b=10.0, j=None, plats=()):
    c = np.asarray(c, float)
    n = len(c)
    h = c + 0.02 if h is None else np.asarray(h, float)
    lo = c - 0.02 if lo is None else np.asarray(lo, float)
    dayi = np.arange(n) // 4
    nd = int(dayi[-1]) + 1
    return {
        "o": c.copy(),
        "h": h,
        "l": lo,
        "c": c,
        "b": np.full(n, float(b)) if np.isscalar(b) else np.asarray(b, float),
        "j": np.full(n, 50.0) if j is None else np.asarray(j, float),
        "dayi": dayi,
        "sess": (np.arange(n) % 4 + 1).astype(np.int8),
        "n5": np.full(n, 12),
        "ok": np.ones(n, dtype=bool),
        "first": np.arange(nd) * 4,
        "count": np.full(nd, 4),
        "dclose": c[3::4].copy(),
        "dlow": np.full(nd, 1.0),
        "plat_end": np.asarray([p[0] for p in plats], dtype=np.int64),
        "plat_px": np.asarray([p[1] for p in plats], dtype=float),
    }


def test_scan_entry_cross_and_confirm():
    c = [9.9] * 8 + [10.2, 10.1] + [10.3] * 30 + [10.3] * 10
    a = _arr(c)
    assert rs.scan_entry(a, 8, 5.0) == ("entry", 9, 0)


def test_scan_entry_failed_confirm_then_pressure_abandons():
    # 8 上穿、9 跌回（受压 1，本根不再作受压候选）、10 触及 BBI 收在下方、11 收得更低（受压 2）
    c = [9.9] * 8 + [10.2, 9.95, 9.96, 9.90] + [9.9] * 40
    h = np.asarray(c) + 0.02
    h[10] = 9.995
    a = _arr(c, h=h)
    assert rs.scan_entry(a, 8, 5.0) == ("pressure", None, 2)


def test_scan_entry_new_low_and_timeout():
    a = _arr([9.0] * 60)
    assert rs.scan_entry(a, 8, 9.5)[0] == "new_low"
    assert rs.scan_entry(a, 8, 5.0) == (
        "timeout",
        None,
        0,
    )  # 最高价 < BBI×0.99，从不上穿


def test_scan_entry_gap_and_edge():
    a = _arr([9.0] * 20)
    a["ok"][10] = False
    with pytest.raises(rs._Gap):
        rs.scan_entry(a, 8, 5.0)
    with pytest.raises(rs._Edge):
        rs.scan_entry(_arr([9.0] * 20), 8, 5.0)


def test_hold_loss_stop_respects_t_plus_1():
    # 进场在第 1 天第 2 根（e=1，价 10）；当日第 3 根已跌破 −7% 但 T+1 不能卖；次日第 1 根触发
    c = [10.0, 10.0, 9.0, 9.1, 9.2] + [9.2] * 20
    r = rs.hold(_arr(c), 1, 1.0, rs.CFG["M"])
    assert r["reason"] == "loss" and r["hold_bars"] == 3
    assert r["gross"] == pytest.approx(50 * (9.2 / 10 - 1)) and r["n_half"] == 1


def test_hold_profit_to_loss():
    c = [10.0] * 4 + [10.2, 9.99] + [10.0] * 20
    r = rs.hold(_arr(c), 3, 1.0, rs.CFG["M"])
    assert r["reason"] == "profit_to_loss"
    assert r["gross"] == pytest.approx(50 * (9.99 / 10 - 1))
    # S3：浮盈 3% 才启动 ⇒ 不触发，最后走到末端
    with pytest.raises(rs._Edge):
        rs.hold(_arr(c), 3, 1.0, rs.CFG["S3"])


def test_hold_add_and_add_exit():
    n = 40
    c = np.full(n, 10.0)
    j = np.full(n, 50.0)
    b = np.full(n, 9.0)
    j[4], j[5] = 10.0, 12.0  # 第 5 根 J<13 且拐头 ⇒ 加仓 @10.0（第 1 天）
    c[6] = 10.5  # 有浮盈
    j[8] = 85.0  # 加仓后 J>80
    b[9:] = 11.0
    c[9], c[10] = (
        10.8,
        10.7,
    )  # 之后连续 2 根收盘 < BBI（仍高于成本）⇒ 卖加仓那半份 @10.7
    c[11:13] = 10.6
    c[13] = 9.9  # 回到成本下 ⇒ 盈转亏，底仓 @9.9
    a = _arr(c, b=b, j=j)
    r = rs.hold(a, 3, 5.0, rs.CFG["M"])
    assert r["adds"] == 1 and r["reason"] == "profit_to_loss" and r["n_half"] == 2
    assert r["gross"] == pytest.approx(50 * (10.7 / 10 - 1) + 50 * (9.9 / 10 - 1))
    # S2：底仓没浮盈时不加 ⇒ 第 5 根（收盘 = 成本）不加
    r2 = rs.hold(a, 3, 5.0, rs.CFG["S2"])
    assert r2["adds"] == 0 and r2["n_half"] == 1


def test_hold_base_n_low_with_platform_known_two_days_later():
    c = np.full(30, 10.0)
    c[15] = 9.4  # 第 3 天收盘 9.4 < 平台底 9.45（平台段末 = 第 0 天 ⇒ 第 2 天起已知）
    a = _arr(c, b=8.0, plats=[(0, 9.45)])
    a["dclose"] = c[3::4].copy()
    r = rs.hold(a, 3, 5.0, rs.CFG["M"])
    assert r["reason"] == "n_low" and r["hold_bars"] == 12
    assert r["gross"] == pytest.approx(50 * (9.4 / 10 - 1))


def test_hold_initial_stop_uses_signal_low_when_platform_above_entry():
    c = np.full(30, 10.0)
    c[11] = (
        9.7  # 第 3 天收盘 9.7：低于平台底 9.8，但平台在进场价之上 ⇒ 用信号日以来最低 9.5
    )
    c[15] = 9.4  # 第 4 天收盘 9.4 < 9.5 ⇒ 底仓离场
    a = _arr(c, b=8.0, plats=[(0, 10.5)])
    a["dclose"] = c[3::4].copy()
    r = rs.hold(a, 3, 9.5, rs.CFG["S1"])
    assert r["reason"] == "n_low" and r["hold_bars"] == 12


# ---------------------------------------------------------------------------
# 复权映射与缺日
# ---------------------------------------------------------------------------


def _daily(n=200, start="2010-01-04", seed=0):
    rng = np.random.default_rng(seed)
    c = 10 * np.cumprod(1 + rng.normal(0, 0.02, n))
    o = c * (1 + rng.normal(0, 0.005, n))
    return pd.DataFrame(
        {
            "date": [str(d)[:10] for d in pd.bdate_range(start, periods=n)],
            "open": o,
            "high": np.maximum(o, c) * 1.01,
            "low": np.minimum(o, c) * 0.99,
            "close": c,
            "volume": rng.lognormal(13, 0.3, n),
        }
    )


def _m60_from_daily(df, factor=None):
    """每根日线拆 4 根 60 分钟：开 → 收线性走，第 4 根收盘 = 日收盘（未复权 = 日线 / 因子）。"""
    f = np.ones(len(df)) if factor is None else np.asarray(factor, float)
    rows = {k: [] for k in ("date", "session", "open", "high", "low", "close", "n5")}
    for k, r in df.reset_index(drop=True).iterrows():
        path = np.linspace(r["open"], r["close"], 5)
        for s in range(4):
            o, c = path[s], path[s + 1]
            rows["date"].append(int(r["date"].replace("-", "")))
            rows["session"].append(s + 1)
            rows["open"].append(o / f[k])
            rows["high"].append(max(o, c) / f[k] * 1.001)
            rows["low"].append(min(o, c) / f[k] * 0.999)
            rows["close"].append(c / f[k])
            rows["n5"].append(12)
    return {k: np.asarray(v) for k, v in rows.items()}


def test_prepare_maps_daily_factor_and_flags_gaps():
    df = _daily(30)
    fac = np.where(np.arange(30) < 10, 0.5, 1.0)  # 前 10 天前复权因子 0.5
    df["raw_close"] = df["close"] / fac
    m60 = _m60_from_daily(df, fac)
    a = rs.prepare(df, m60)
    assert a["c"][3::4] == pytest.approx(df["close"].to_numpy())  # 与日线同一基准
    assert a["ok"].all()
    keep = m60["date"] != int(
        df["date"][12].replace("-", "")
    )  # 删掉第 13 天的 60 分钟线
    b = rs.prepare(df, {k: v[keep] for k, v in m60.items()})
    assert not b["ok"][48] and b["ok"][47] and b["first"][12] == -1


def test_code_records_shape_and_segment_end(monkeypatch):
    df = _daily(900, start="2013-01-01", seed=4)
    m60 = _m60_from_daily(df)
    regime = {d: "做多" for d in df["date"]}
    recs, drops = rs.code_records(
        "600001", df, m60, regime, "mining_a", rs._DEF_SEGS["mining_a"]
    )
    assert recs, drops
    x = recs[0]
    assert set(x["ret"]) == set(rs.ARMS) and len(x["rand"]) == rs.N_WAIT
    assert all(r["date"] <= "2016-12-31" for r in recs)
    for r in recs:
        if r["wait"] is not None:
            assert 1 <= r["wait"] < rs.N_WAIT and r["part"]["M"]
            assert r["rand"][r["wait"]] == pytest.approx(r["ret"]["M"], abs=1e-4)
        else:
            assert r["ret"]["M"] == 0.0 and not r["part"]["M"]
    # 段外剧变不改变段内读数
    df2 = df.copy()
    cut = df2.index[df2["date"] > "2016-12-31"]
    df2.loc[cut, ["open", "high", "low", "close"]] *= 3
    recs2, _ = rs.code_records(
        "600001",
        df2,
        _m60_from_daily(df2),
        regime,
        "mining_a",
        rs._DEF_SEGS["mining_a"],
    )
    assert [r["ret"] for r in recs] == [r["ret"] for r in recs2]


def test_code_records_without_minute_data_counts_drop():
    df = _daily(400, start="2014-01-01", seed=2)
    regime = {d: "做多" for d in df["date"]}
    recs, drops = rs.code_records(
        "600001", df, None, regime, "mining_a", rs._DEF_SEGS["mining_a"]
    )
    assert recs == [] and drops["no_minute"] > 0


# ---------------------------------------------------------------------------
# 成簇合成世界（C4 校准）
# ---------------------------------------------------------------------------


def _world(seed, *, edge=0.0, n_clusters=120, per=8):
    """同簇同「等待 / 放弃」、同簇随机效应 u（成簇）；零假设下进场根数与结果无关。"""
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    out = {s: [] for s in rs._DEF_SEGS}
    years = {"mining_a": list(range(2005, 2016)), "mining_b": [2022, 2023, 2024, 2025]}
    for seg in out:
        for c in range(n_clusters):
            code = f"{600000 + c}"
            u = float(nrng.normal(0, 3))
            wait = None if rng.random() < 0.3 else rng.randrange(1, rs.N_WAIT)
            y = rng.choice(years[seg])
            i0 = rng.randrange(400, 3000)
            for k in range(per):
                rand = (u + nrng.normal(0, 4, rs.N_WAIT)).astype(np.float32)
                rand[0] = np.nan
                b0 = u + float(nrng.normal(0, 4))
                m = 0.0 if wait is None else float(rand[wait]) + edge
                ret = {a: m for a in rs.ARMS}
                out[seg].append(
                    {
                        "code": code,
                        "i": i0 + k,
                        "date": f"{y}-06-{10 + k:02d}",
                        "_seg": seg,
                        "year": y,
                        "b0": b0,
                        "b0_gross": b0 + 0.25,
                        "ret": ret,
                        "gross": {a: m for a in rs.ARMS},
                        "n_half": {a: (0 if wait is None else 1) for a in rs.ARMS},
                        "part": {a: wait is not None for a in rs.ARMS},
                        "wait": wait,
                        "outcome": "timeout" if wait is None else "entry",
                        "pressure": 0,
                        "m_next_open": None if wait is None else m,
                        "m_desc": None
                        if wait is None
                        else {
                            "reason": "loss",
                            "adds": 0,
                            "hold_bars": 10,
                            "base_ret": 0.01,
                            "mfe": 0.02,
                            "mae": -0.02,
                        },
                        "rand": rand,
                    }
                )
    return out


NULL_SEEDS = (1, 2, 3, 4, 5, 6)


def _c4(seed, **kw):
    res = rs.judge(_world(seed, **kw), n_random=60, seed=seed)
    return res["M"]["c4"]["state"], res


def test_null_calibration_two_runs():
    for seed in (1, 2):
        st, res = _c4(seed)
        assert st != "confirmed_pass", res["M"]["c4"]


def test_sentinel_true_entry_effect_detected():
    st, res = _c4(7, edge=3.0)
    assert st == "confirmed_pass", res["M"]["c4"]


def test_regression_sentinel_per_signal_draw_breaks_calibration(monkeypatch):
    ok = [_c4(s)[0] for s in NULL_SEEDS]
    assert "confirmed_pass" not in ok, ok
    monkeypatch.setattr(rs, "DRAW_PER_SIGNAL", True)
    bad = [_c4(s)[0] for s in NULL_SEEDS]
    assert "confirmed_pass" in bad, bad


def test_paired_mean_bounds_basic():
    d = [1.0] * 10 + [3.0] * 10
    out = kit.paired_mean_bounds(d, [k // 2 for k in range(20)], seed=0, n_boot=200)
    assert out["delta"] == pytest.approx(2.0) and out["n_clusters"] == 10
    assert out["lo"] < 2.0 < out["hi"] and out["se"] > 0
    one = kit.paired_mean_bounds([1.0, 2.0], [0, 0], seed=0)
    assert one["delta"] == pytest.approx(1.5) and one["lo"] is None


# ---------------------------------------------------------------------------
# 端到端
# ---------------------------------------------------------------------------


def _args(tmp_path, *extra):
    a = rs._build_parser().parse_args(
        ["--tag", "t", "--n-random", "20", "--out-dir", str(tmp_path), *extra]
    )
    a.cmdline = "right_side_60m_study test"
    return a


def _meta():
    return {
        "segments": {k: list(v) for k, v in rs._DEF_SEGS.items()},
        "cache": {"code_sha": "x", "built_at": "t", "splice": {"pass": True}},
        "n_codes_excluded_bj": 3,
        "drops": {"mining_a.gap": 1},
    }


def world_report(tmp_path):
    """result_digest 夹具。"""
    return rs.run_study(
        _args(tmp_path), recs_fn=lambda a: (_world(5, n_clusters=50), _meta())
    )


def test_run_study_shape_and_digest(tmp_path):
    rep = world_report(tmp_path)
    assert rep["kind"] == "r55" and set(rep["verdicts"]) == {"M"}
    assert rep["arms"]["S1"]["role"] == "descriptive" and "c4" not in rep["arms"]["S1"]
    assert rep["window_usage"]["window"] == "not_read"
    _, missing = result_digest.extract(
        "r55", json.loads(json.dumps(rep, default=rs._jsonable))
    )
    assert missing == []


def test_empty_guard_no_artifact(tmp_path):
    rc = rs.main(
        ["--tag", "e", "--out-dir", str(tmp_path)],
        recs_fn=lambda a: ({"mining_a": [], "mining_b": []}, _meta()),
    )
    assert rc == 2 and not list(tmp_path.iterdir())


def test_window_guard_rejects_judgment_segment(tmp_path):
    meta = _meta()
    meta["segments"]["mining_b"] = ["2021-01-01", "2024-12-31"]
    with pytest.raises(RuntimeError, match="窗口校验失败"):
        rs.run_study(
            _args(tmp_path), recs_fn=lambda a: (_world(5, n_clusters=10), meta)
        )


def test_seg_ranges_follow_manifest():
    man = {"segments": {"mining_b": {"range": [20220101, 20241231]}}}
    assert rs.seg_ranges(man)["mining_b"] == ("2022-01-01", "2024-12-31")
    man["segments"]["mining_b"]["range"] = [20220101, 20260904]
    assert rs.seg_ranges(man)["mining_b"] == ("2022-01-01", "2026-09-04")


def test_main_writes_artifact(tmp_path):
    rc = rs.main(
        ["--tag", "w", "--n-random", "20", "--out-dir", str(tmp_path)],
        recs_fn=lambda a: (_world(3, n_clusters=40), _meta()),
    )
    assert rc == 0
    rep = json.loads((tmp_path / "_right_side_60m__w.json").read_text(encoding="utf-8"))
    assert rep["unit"] == "R55" and "M" in rep["verdicts"]


# ---------------------------------------------------------------------------
# 段末剔除偏差审计（v0.696）
# ---------------------------------------------------------------------------


def test_hold_audit_time_cap_and_open_end():
    c = np.full(30, 10.0)
    c[8:] = 10.5  # 有浮盈后一直不回成本、平台底也不破 ⇒ 预注册口径走到末端
    a = _arr(c, b=8.0)
    with pytest.raises(rs._Edge):
        rs.hold(a, 3, 5.0, rs.CFG["M"])
    r = rs.hold(a, 3, 5.0, rs.CFG["M"], keep_open=True)
    assert r["reason"] == "open_end" and r["gross"] == pytest.approx(50 * 0.05)
    t = rs.hold(a, 3, 5.0, rs.CFG["M"], max_days=3)
    assert (
        t["reason"] == "time" and t["hold_bars"] == 12
    )  # 第 0 天进场 ⇒ 第 3 天第 4 根（第 15 根）收盘


def test_audit_block_only_when_flags_set(tmp_path):
    assert rs.audit_block(_args(tmp_path)) is None
    blk = rs.audit_block(_args(tmp_path, "--max-hold", "200", "--keep-open-end"))
    assert blk["max_hold"] == 200 and blk["keep_open_end"] is True
