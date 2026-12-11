# -*- coding: utf-8 -*-
"""沙漏后的 B1（owner 2026-11-17：只看沙漏形态；v0.681 回看 40 根，上 live 证据标记）。"""

from __future__ import annotations

import inspect

import numpy as np
import pandas as pd

from custos.core.factors import s_shape as ss


def _df(close, rng, vol):
    c = np.asarray(close, float)
    r = np.asarray(rng, float)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=len(c)),
            "open": c,
            "high": c * (1 + r / 2),
            "low": c * (1 - r / 2),
            "close": c,
            "volume": np.asarray(vol, float),
        }
    )


def _world():
    n0 = 60
    c = [10.0] * n0 + [10.0] * 10 + [10.0] * 10 + [10.6]  # 宽幅 → 收敛 → 放量突破
    r = [0.02] * n0 + [0.04] * 10 + [0.01] * 10 + [0.03]
    v = [100.0] * n0 + [120.0] * 10 + [60.0] * 10 + [300.0]
    # 之后回调到 J 低位
    c += list(np.linspace(10.5, 8.6, 15))
    r += [0.02] * 15
    v += [80.0] * 15
    return _df(c, r, v)


def test_event_found_and_b1_after_hourglass():
    df = _world()
    ev = ss.hourglass_events(df)
    assert any(e["t"] == 80 for e in ev)
    r = ss.detect_hourglass_then_b1(df)
    assert r["event"]["t"] == 80 and r["hit"] is (r["j"] is not None and r["j"] < 13)


def test_no_contraction_no_event():
    df = _world()
    df.loc[70:79, ["high", "low"]] = df.loc[70:79, ["high", "low"]].values * np.array(
        [1.03, 0.97]
    )  # 收敛段改宽
    assert not any(e["t"] == 80 for e in ss.hourglass_events(df))


def test_asof_prefix_consistent():
    df = _world()
    full = {e["t"] for e in ss.hourglass_events(df)}
    pre = {e["t"] for e in ss.hourglass_events(df.iloc[:85])}
    assert pre == {t for t in full if t < 85}


def test_not_part_of_s_shape_score():
    assert "hourglass" not in inspect.getsource(
        ss.compute_s_shape
    )  # 独立检测器，不进 S** 总分


def test_lookback_40_v0681():
    """owner 2026-12-11「最好不要识别太远的」：只看近 40 根（🔄 原 60）。"""
    assert ss.HOURGLASS_LOOKBACK == 40
    df = _world()  # 突破在 t=80，当根前 15 根
    assert ss.detect_hourglass_then_b1(df)["event"]["bars_ago"] == 15
    far = ss.detect_hourglass_then_b1(df, lookback=10)
    assert far["event"] is None and far["hit"] is False


def test_enrich_and_passthrough_carry_hourglass():
    from custos.pipeline.screening import (
        enrich_candidates as ec,
        score_candidates as sc,
    )

    assert "detect_hourglass_then_b1(df)" in inspect.getsource(ec)
    hg = {"hit": True, "event": {"bars_ago": 5}}
    assert sc._indicator_passthrough({"hourglass_b1": hg})["hourglass_b1"] == hg
