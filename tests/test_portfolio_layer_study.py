"""R56 portfolio_layer_study（v0.685）：盯市模拟口径、C4 排序维度零假设两连测（成簇）+ 真信号哨兵 + 回归哨兵（平分键不随种子）、护栏。"""

from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd
import pytest

from custos.research import portfolio_layer_study as pls

SPAN_B = pls.SEGS["mining_b"]
CAL_A = [str(d)[:10] for d in pd.bdate_range("2003-01-02", "2010-12-31")]
CAL_B = [str(d)[:10] for d in pd.bdate_range("2022-01-03", "2025-12-31")]
TWIN = (5, "eq", "rnd", "c80")


# ---------------------------------------------------------------------------
# 模拟器口径（手工小窗）
# ---------------------------------------------------------------------------


def _tr(code, entry, exit_, ret=0.0, score=50.0, risk=0.07):
    return {
        "code": code,
        "entry_date": entry,
        "exit_date": exit_,
        "ret": ret,
        "score": score,
        "risk_frac": risk,
    }


def _mini(trades, closes=None, n_days=12, long_days=None):
    cal = CAL_B[:n_days]
    codes = {t["code"] for t in trades}
    closes = closes or {c: {d: 100.0 for d in cal} for c in codes}
    long_days = cal if long_days is None else long_days
    regime = {d: ("做多" if d in long_days else "空头") for d in cal}
    return pls.prepare_window(trades, closes, regime, SPAN_B), cal


def _run(win, cell, seed=0):
    return pls.simulate(win, cell, pls.tie_keys(win["trades"], seed))


def test_equal_weight_width5_fills_80pct_on_flip_day():
    cal = CAL_B[:12]
    win, _ = _mini([_tr(f"60000{i}", cal[0], cal[10]) for i in range(6)])
    r = _run(win, (5, "eq", "v0", "c80"))
    assert r["n_taken"] == 5 and r["flip_expo"][1] == pytest.approx(0.8)
    assert r["reach80_day3"] == 1.0


def test_width3_capped_at_20pct_and_c100():
    cal = CAL_B[:12]
    win, _ = _mini([_tr(f"60000{i}", cal[0], cal[10]) for i in range(6)])
    assert _run(win, (3, "eq", "v0", "c80"))["flip_expo"][1] == pytest.approx(0.6)
    assert _run(win, (5, "eq", "v0", "c100"))["flip_expo"][1] == pytest.approx(1.0)


def test_ramp_caps_40_60_80():
    cal = CAL_B[:12]
    trades = [_tr(f"6000{d}{i}", cal[d], cal[11]) for d in range(3) for i in range(5)]
    win, _ = _mini(trades)
    r = _run(win, (5, "eq", "v0", "ramp"))
    fe = r["flip_expo"]
    assert fe[1] == pytest.approx(0.32) and fe[2] == pytest.approx(0.48)
    assert fe[3] == pytest.approx(0.80) and r["reach80_day3"] == 1.0


def test_mark_to_market_drawdown_deeper_than_realized():
    cal = CAL_B[:6]
    closes = {"600000": dict(zip(cal, [100.0, 80.0, 100.0, 100.0, 100.0, 100.0]))}
    win, _ = _mini([_tr("600000", cal[0], cal[3], ret=0.0)], closes=closes, n_days=6)
    r = _run(win, (1, "eq", "v0", "c80"))  # 单只 20%：浮亏 20% ⇒ 权益回撤 4%
    assert r["maxdd"] == pytest.approx(0.04) and r["maxdd_realized"] == 0.0


def test_held_code_not_bought_twice_and_v0_picks_top_score():
    cal = CAL_B[:12]
    win, _ = _mini(
        [
            _tr("600000", cal[0], cal[9], ret=0.05, score=90),
            _tr("600000", cal[1], cal[9], ret=0.05, score=90),
            _tr("600001", cal[0], cal[9], ret=-0.05, score=10),
        ]
    )
    r = _run(win, (1, "eq", "v0", "c80"))
    assert r["n_taken"] == 1 and r["expectancy"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# 成簇合成世界：零假设两连测 + 真信号哨兵 + 回归哨兵
# ---------------------------------------------------------------------------


def _regime(cal, rng):
    out, k, long_ = {}, 0, True
    while k < len(cal):
        ln = rng.randint(8, 20) if long_ else rng.randint(10, 25)
        for d in cal[k : k + ln]:
            out[d] = "做多" if long_ else "空头"
        k += ln
        long_ = not long_
    return out


def _world(seed, *, edge=0.0, n_codes=80, p=0.2):
    """做多段内按票成簇（同票连续 1~3 个信号同收益、同分数），段级冲击让同段交易同向；分数只在 edge>0 时与收益相关。"""
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    codes = [f"{600000 + i}" for i in range(n_codes)]
    regime: dict[str, str] = {}
    raw = {}
    for seg, cal in (("mining_a", CAL_A), ("mining_b", CAL_B)):
        reg = _regime(cal, rng)
        regime.update(reg)
        segs, cur = [], []
        for d in cal:
            if reg[d] == "做多":
                cur.append(d)
            elif cur:
                segs.append(cur)
                cur = []
        if cur:
            segs.append(cur)
        idx = {d: i for i, d in enumerate(cal)}
        trades = []
        for sd in segs:
            shock = float(nrng.normal(0, 0.03))
            for c in codes:
                if rng.random() >= p:
                    continue
                score = rng.uniform(0, 100)
                ret = float(nrng.normal(0.01, 0.08)) + shock + edge * (score - 50) / 50
                ret = max(ret, -0.10)
                st0 = rng.randrange(len(sd))
                for d in sd[st0 : st0 + rng.randint(1, 3)]:
                    ex = cal[min(idx[d] + rng.randint(5, 15), len(cal) - 1)]
                    trades.append(
                        {
                            "code": c,
                            "entry_date": d,
                            "exit_date": ex,
                            "ret": ret,
                            "score": score,
                            "risk_frac": 0.07,
                        }
                    )
        closes = {
            c: {d: 100.0 for d in cal} for c in codes
        }  # 平收盘 ⇒ 盯市 = 已实现（判据逻辑测试用）
        raw[seg] = {"trades": trades, "closes": closes, "mcap": {}}
    return raw, regime


def _ordering(seed, edge=0.0):
    raw, regime = _world(seed, edge=edge)
    agg = {}
    for s in pls.SEGS:
        w = pls.prepare_window(raw[s]["trades"], raw[s]["closes"], regime, pls.SEGS[s])
        runs = pls.run_cells(w, 4, 60, cells=[pls.REF, TWIN])
        agg[s] = {k: pls.aggregate(v) for k, v in runs.items()}
    return pls.ordering_state(agg, pls.REF, 1)


NULL_SEEDS = (1, 2, 3, 4, 5, 6)


def test_null_calibration_two_runs_ordering_not_passed():
    """零假设（分数与收益无关、同票成簇 + 段级冲击）：两次独立种子下 V0 排序都过不了 C4。"""
    for seed in (1, 2):
        assert _ordering(seed)["state"] != "confirmed_pass"


def test_sentinel_true_score_signal_detected():
    """真信号：分数每高 50 分收益多 10pp ⇒ 参照结构 V0 排序两窗都过随机池判定线。"""
    r = _ordering(7, edge=0.10)
    assert r["state"] == "confirmed_pass", r


def test_regression_sentinel_unseeded_ties_breaks_calibration(monkeypatch):
    """回归哨兵：平分键不随种子 ⇒ 随机排序池退化成一个值 ⇒ 零假设世界里出现误判，校准必须失败。"""
    ok = [_ordering(s)["state"] for s in NULL_SEEDS]
    assert "confirmed_pass" not in ok
    monkeypatch.setattr(pls, "TIE_UNSEEDED", True)
    bad = [_ordering(s)["state"] for s in NULL_SEEDS]
    assert "confirmed_pass" in bad, bad


# ---------------------------------------------------------------------------
# 端到端：产物形状、护栏、入口
# ---------------------------------------------------------------------------


def _args(tmp_path, *extra):
    a = pls._build_parser().parse_args(
        [
            "--tag",
            "t",
            "--n-seeds",
            "2",
            "--n-seeds-random",
            "3",
            "--out-dir",
            str(tmp_path),
            *extra,
        ]
    )
    a.cmdline = "portfolio_layer_study test"
    return a


def world_report(tmp_path):
    """result_digest 夹具。"""
    return pls.run_study(_args(tmp_path), data_fn=lambda a: _world(5, n_codes=40))


def test_run_study_shape(tmp_path):
    rep = world_report(tmp_path)
    assert rep["kind"] == "r56" and rep["ref"] == "w5_eq_v0_c80"
    assert rep["ref"] not in rep["cells"] and len(rep["cells"]) == len(pls.GRID) - 1
    assert (
        rep["verdict"] in {"candidate", "falsified", "untested"}
        and len(rep["candidates"]) <= 3
    )
    assert set(rep["desc"]) == {pls.cell_key(c) for c in pls.DESC_CELLS}
    assert rep["window_usage"]["window"] == "not_read"
    # 随机池只有 3 个种子 < C4_MIN_POOL ⇒ V0 格 C4 为 provisional，不能放行
    assert all(
        v["C4"]["state"] == "provisional"
        for v in rep["cells"].values()
        if v["C4"]["applicable"]
    )
    assert "w5_eq_v0_c80" in rep["ordering_value"]


def test_empty_guard_no_artifact(tmp_path):
    empty = lambda a: ({s: {"trades": [], "closes": {}} for s in pls.SEGS}, {})  # noqa: E731
    rc = pls.main(["--tag", "e", "--out-dir", str(tmp_path)], data_fn=empty)
    assert rc == 2 and not list(tmp_path.glob("*.json"))


def test_window_guard_rejects_judgment(monkeypatch, tmp_path):
    monkeypatch.setattr(
        pls, "SEGS", {**pls.SEGS, "mining_a": ("2017-01-01", "2021-12-31")}
    )
    with pytest.raises(RuntimeError, match="窗口校验失败"):
        pls.run_study(_args(tmp_path), data_fn=lambda a: _world(5, n_codes=10))


def test_main_writes_artifact_and_registered(tmp_path):
    from custos.research import __main__ as entry

    rc = pls.main(
        [
            "--tag",
            "m",
            "--n-seeds",
            "2",
            "--n-seeds-random",
            "3",
            "--out-dir",
            str(tmp_path),
        ],
        data_fn=lambda a: _world(5, n_codes=30),
    )
    out = tmp_path / "_portfolio_layer__m.json"
    assert rc == 0 and json.loads(out.read_text(encoding="utf-8"))["unit"] == "R56"
    assert "portfolio_layer_study" in entry.TOOLS
