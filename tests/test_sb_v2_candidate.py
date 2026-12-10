"""SB 异动后的 B1 v2（v0.680 上 live，owner 2026-12-10）：近 40 根、涨 ≥4%、位置 ≤ 前 120 根最高收盘 ×1.02、异动前 60 根区间宽 ≤50%；
``legacy=True`` = 原口径（近 60 根、涨 ≥5%、不看位置 / 区间），只给研究 gate 复现 R7 / R27。"""

import numpy as np
import pandas as pd

from custos.core.factors import b2_surge_factor as b2


def _df(
    surge_close_vs_hi: float,
    gain_pct: float,
    *,
    ago: int = 19,
    base_range: float = 0.20,
    n: int = 300,
):
    c = np.full(n, 10.0)
    c[200:240] = 12.0  # 异动前 120 根内的最高收盘 = 12
    c[240:] = 12.0 / (1 + base_range)  # 异动前 60 根区间宽 ≈ base_range
    t = n - 1 - ago
    c[t - 1] = 12.0 * surge_close_vs_hi / (1 + gain_pct / 100)
    c[t] = 12.0 * surge_close_vs_hi
    c[t + 1 :] = c[t] * 0.85  # 回落 ⇒ J 低
    v = np.full(n, 1000.0)
    v[t] = 4000.0
    v[t + 1 : t + 5] = 2500.0
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2020-01-02", periods=n),
            "open": c,
            "high": c * 1.01,
            "low": c * 0.99,
            "close": c,
            "volume": v,
        }
    )


def _surge(d, **kw):
    return b2.detect_surge_then_b1(d, **kw)["surge"]


def test_position_gate_excludes_high_surge():
    assert (
        _surge(_df(0.90, 6.0))["hit"]
        and _surge(_df(0.90, 6.0))["pos_vs_hi"] <= b2.SB2_POS_MAX
    )
    assert not _surge(_df(1.06, 6.0))["hit"]
    assert _surge(_df(1.06, 6.0), legacy=True)["hit"]  # 原口径不看位置


def test_gain_gate_4pct():
    d = _df(0.90, 4.5)  # 同 labels34 #11：涨 4.5%
    assert _surge(d)["hit"] and not _surge(d, legacy=True)["hit"]


def test_width_gate_excludes_surge_out_of_wide_range():
    assert _surge(_df(0.90, 6.0, base_range=0.30))["hit"]
    wide = _df(0.90, 6.0, base_range=0.30)
    wide.loc[230:240, "close"] = 20.0  # 异动前 60 根里有一段急涨 ⇒ 区间宽 > 50%
    assert not _surge(wide)["hit"] and _surge(wide, legacy=True)["hit"]


def test_only_last_40_bars():
    assert _surge(_df(0.90, 6.0, ago=39))["hit"]
    assert not _surge(_df(0.90, 6.0, ago=45))["hit"]
    assert _surge(_df(0.90, 6.0, ago=45), legacy=True)["hit"]  # 原口径 60 根


def test_legacy_output_shape_unchanged():
    assert "pos_vs_hi" not in _surge(_df(0.90, 6.0), legacy=True)
    assert "pos_vs_hi" not in b2.detect_bottom_surge(
        _df(0.90, 6.0)
    )  # 通用底部异动（研究 gate / SG）不变
