"""出货 ③ 阶梯放量 v2 候选钉测（owner 2026-12-03「120 根 K 线都看，找到顶部附近有特征的才行」；未接 live）。"""

import numpy as np
import pandas as pd

from custos.core.factors import distribution as dsm


def _df(close, open_, vol):
    n = len(close)
    c = np.asarray(close, float)
    o = np.asarray(open_, float)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-02", periods=n).strftime("%Y-%m-%d"),
            "open": o,
            "high": np.maximum(c, o) * 1.01,
            "low": np.minimum(c, o) * 0.99,
            "close": c,
            "volume": np.asarray(vol, float),
        }
    )


def _rise_then_stair(bear_vols=(1500.0, 1600.0, 1700.0), tail=10):
    """100 根慢涨到顶部，顶部后 3 根放量阴（逐根放大）一路跌破 QSX / DKS，再横 tail 根。"""
    close = [10 + 0.05 * i for i in range(100)]
    open_ = [c - 0.02 for c in close]
    vol = [1000.0] * 100
    top = close[-1]
    for k, v in enumerate(bear_vols):
        o = top * (1 - 0.04 * k)
        close.append(o * 0.95)
        open_.append(o)
        vol.append(v)
    last = close[-1]
    close += [last] * tail
    open_ += [last] * tail
    vol += [800.0] * tail
    return _df(close, open_, vol)


def test_hit_near_top():
    r = dsm.check_stairstep_top(_rise_then_stair())
    assert r["hit"] and r["consecutive_bears"] == 3
    assert r["start"] == r["top_i"] + 1 and r["start"] <= r["break_i"] <= r["end"] + 2
    assert r["below"] in ("qsx", "dks")


def test_shrinking_bears_not_stair():
    """阴线一根比一根量小、且低于前 5 日均量 ⇒ 不是放量阴。"""
    r = dsm.check_stairstep_top(_rise_then_stair(bear_vols=(900.0, 700.0, 500.0)))
    assert r["hit"] is False


def test_two_bears_not_enough():
    assert (
        dsm.check_stairstep_top(_rise_then_stair(bear_vols=(1500.0, 1600.0)))["hit"]
        is False
    )


def test_top_must_be_a_real_peak_not_left_edge():
    """图一开始就在跌：窗口最高收盘落在左边界，但它前面 20 根更高 ⇒ 不是顶部。"""
    close = [20 - 0.05 * i for i in range(200)]
    open_ = [c + 0.06 for c in close]  # 全是阴线、放量
    vol = [1000.0 + 5 * i for i in range(200)]
    r = dsm.check_stairstep_top(_df(close, open_, vol))
    assert r["hit"] is False


def test_live_stairstep_unchanged():
    """候选不进 live：detect_distribution 的 ③ 仍是旧口径字段。"""
    sig = dsm.detect_distribution(_rise_then_stair())["signals"][
        "stairstep_vol_decline"
    ]
    assert set(sig) == {"hit", "detail"}
