"""出货 ⑤ / ⑥ v2 钉测（owner 2026-12-07；v0.658 上 live，owner「换上」）。

⑤「主要看交易量，阴线长度不重要」：顶部 10 根阴量 > 阳量，且 ≥ 之前 10 根阳线均量。
⑥「上下影都长」「天量跟近 60 根最大量比」：v0.657 起上下影各 ≥ 前收 2%、量 ≥ 前 60 根最大量 0.9，次日不反包才确认。"""

import numpy as np
import pandas as pd

from custos.core.factors import distribution as dsm


def _df(o, h, lo, c, v):
    n = len(c)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-02", periods=n).strftime("%Y-%m-%d"),
            "open": np.asarray(o, float),
            "high": np.asarray(h, float),
            "low": np.asarray(lo, float),
            "close": np.asarray(c, float),
            "volume": np.asarray(v, float),
        }
    )


def _green(bear_vol, bull_vol=900.0, prev_bull_vol=1000.0):
    """50 根慢涨 + 10 根放量阳线（之前 10 根）+ 顶部 10 根阴阳交替（阴线实体很小）。"""
    o, h, lo, c, v = [], [], [], [], []
    px = 10.0
    for i in range(60):
        o.append(px)
        px *= 1.01
        c.append(px)
        h.append(px * 1.002)
        lo.append(o[-1] * 0.998)
        v.append(prev_bull_vol if i >= 50 else 500.0)
    for k in range(10):
        if k % 2 == 0:  # 阳：+0.5%
            o.append(px)
            px *= 1.005
            vv = bull_vol
        else:  # 阴：−0.3%（实体比阳线小，「阴线长度不重要」）
            o.append(px)
            px *= 0.997
            vv = bear_vol
        c.append(px)
        h.append(max(o[-1], px) * 1.002)
        lo.append(min(o[-1], px) * 0.998)
        v.append(vv)
    return _df(o, h, lo, c, v)


def test_green_heavy_v2_volume_only():
    r = dsm.check_top_green_heavy(_green(bear_vol=1200.0))
    assert r["hit"] and r["near_top"]
    assert r["bear_vs_bull"] > 1 and r["bear_vs_prev_bull"] == 1.2


def test_green_heavy_v2_needs_more_than_prior_bulls():
    """#9「前面的阳量远大于阴」：阴量 > 顶部阳量，但只有之前阳线的 0.95 ⇒ 不算。"""
    r = dsm.check_top_green_heavy(_green(bear_vol=950.0, bull_vol=600.0))
    assert r["hit"] is False and r["bear_vs_prev_bull"] == 0.95


def _windmill(upper_pct=3.0, lower_pct=3.0, vol_mult=1.2, next_close=None):
    """70 根慢涨（量 1000）后一根顶部大风车（实体 0.5%，上 / 下影各占前收 upper_pct / lower_pct %），再接一根。"""
    o, h, lo, c, v = [], [], [], [], []
    px = 10.0
    for _ in range(70):
        o.append(px)
        px *= 1.005
        c.append(px)
        h.append(px * 1.002)
        lo.append(o[-1] * 0.998)
        v.append(1000.0)
    body = px * 0.005
    o.append(px)
    c.append(px + body)
    h.append(px + body + px * upper_pct / 100)
    lo.append(px - px * lower_pct / 100)
    v.append(1000.0 * vol_mult)
    nc = (px - 0.3) if next_close is None else next_close
    o.append(px)
    c.append(nc)
    h.append(px + 0.01)
    lo.append(nc - 0.01)
    v.append(800.0)
    return _df(o, h, lo, c, v)


def _wm_confirmed(df) -> bool:
    return dsm.detect_distribution(df)["signals"]["top_windmill"]["hit"]


def test_windmill_v2_both_shadows_and_huge_volume():
    r = dsm.detect_top_windmill(_windmill())
    d = r["detail"]
    assert r["hit"] and r["status"] == "confirmed" and d["bars_ago"] == 1
    assert d["vol_vs_max60"] == 1.2 and d["upper_pct"] >= 2 and d["lower_pct"] >= 2
    assert _wm_confirmed(_windmill())


def test_windmill_v2_rejects_short_shadow_low_volume_and_recovered():
    """v0.657：影线按前收算（#15「没有下影线」1.5%、#16「上影线不够」0.5%）；量 ≥ 60 根最大量 0.9（#16 0.81）。"""
    assert dsm.detect_top_windmill(_windmill(lower_pct=1.5))["hit"] is False
    assert dsm.detect_top_windmill(_windmill(upper_pct=0.5))["hit"] is False
    assert dsm.detect_top_windmill(_windmill(vol_mult=0.85))["hit"] is False
    df = _windmill()
    recovered = _windmill(next_close=float(df["close"].iloc[-2]) + 0.05)
    r = dsm.detect_top_windmill(recovered)
    assert r["status"] == "revoked" and not _wm_confirmed(recovered)  # 次日反包豁免


def test_live_distribution_uses_v2_v0658():
    """detect_distribution 的 ⑤ / ⑥ 就是新判法（唯一实现）；旧实现已删。"""
    g = _green(bear_vol=1200.0)
    sig = dsm.detect_distribution(g)["signals"]["top_green_heavy_red_light"]
    r = dsm.check_top_green_heavy(g)
    assert sig["hit"] is r["hit"] is True
    assert sig["detail"] == {
        "bear_vs_bull": r["bear_vs_bull"],
        "bear_vs_prev_bull": r["bear_vs_prev_bull"],
    }
    for name in (
        "_leg_top_green_heavy_red_light",
        "check_green_heavy_v2",
        "check_windmill_v2",
        "DIST_WINDMILL_SHADOW_BODY",
        "DIST_WINDMILL_RANGE_PCT",
        "DIST_WINDMILL_VOL_RATIO",
    ):
        assert not hasattr(dsm, name), name
