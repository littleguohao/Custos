"""红肥绿瘦 v2 候选（v0.660，owner 2026-12-07）：近 120 根找底部，只看底部之后；阴阳按实体；
红肥绿瘦 = 阳根 > 阴根 ∧ 阳量 > 阴量 ∧ 最大阴量 ≤ 最大阳量 × 0.75 ∧ 阶段底部；巨量阴 = 最大阴量 ≥ 最大阳量（不看位置）。未接 live。"""

from __future__ import annotations

import inspect

import numpy as np
import pandas as pd

from custos.core.factors import bottom_patterns as bp


def _df(close, opn, vol):
    close, opn = np.asarray(close, float), np.asarray(opn, float)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=len(close)),
            "open": opn,
            "high": np.maximum(opn, close) * 1.005,
            "low": np.minimum(opn, close) * 0.995,
            "close": close,
            "volume": np.asarray(vol, float),
        }
    )


def _world(top=22.0, big_bear=None, fake_yin_big=False):
    """100 根从 top 跌到底部 12（最低收盘），之后 30 根在底部上方：阳 18（量 130）/ 阴 12（量 90）。"""
    c = list(np.linspace(top, 12.2, 99)) + [12.0]
    o = [x * 1.003 for x in c]
    v = [100.0] * 100
    px = 12.0
    for k in range(30):
        up = k % 5 not in (0, 3)
        o.append(px)
        px = px * (1.01 if up else 0.996)
        c.append(px)
        v.append(130.0 if up else 90.0)
    if big_bear is not None:
        o[-5], c[-5], v[-5] = c[-6] * 1.03, c[-6] * 0.97, big_bear
    if fake_yin_big:  # 收 < 开但比前收涨（假阴真阳），量 3 倍
        o[-5], c[-5], v[-5] = c[-6] * 1.06, c[-6] * 1.02, 400.0
    return _df(c, o, v)


def test_red_fat_after_bottom():
    r = bp.detect_red_green_v2(_world())
    d = r["detail"]
    assert r["status"] == "red_fat" and d["bull_n"] > d["bear_n"]
    assert d["max_bear_vs_bull"] <= bp.RG2_GOOD_MAX_BEAR and d["drawdown_pct"] >= 30


def test_big_bear_beats_bulls_is_bad():
    """#9 / #12「有远超阳线的巨量阴线」：底部之后最大阴量 ≥ 最大阳量 ⇒ 巨量阴。"""
    assert bp.detect_red_green_v2(_world(big_bear=300.0))["status"] == "big_bear"


def test_fake_yin_counts_as_bear_here():
    """owner 把收 < 开但上涨的放量 K 叫「巨量阴线」：这里阴阳按实体，不按底部区间算阳。"""
    assert bp.detect_red_green_v2(_world(fake_yin_big=True))["status"] == "big_bear"


def test_bear_between_075_and_1_is_neutral():
    r = bp.detect_red_green_v2(_world(big_bear=110.0))  # 110 / 130 = 0.85
    assert r["status"] == "neutral"


def test_not_at_stage_bottom_is_neutral():
    assert bp.detect_red_green_v2(_world(top=15.0))["status"] == "neutral"  # 回撤 < 30%


def test_not_wired_into_live():
    assert "red_green_v2" not in inspect.getsource(bp.detect)
