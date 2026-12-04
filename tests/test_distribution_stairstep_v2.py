"""出货 ③ 阶梯放量 v2 钉测（owner 2026-12-03「120 根 K 线都看，找到顶部附近有特征的才行」；v0.652 上 live，owner 2026-12-04「可以换了」）。"""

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


def test_live_stairstep_is_v2_v0652():
    """detect_distribution 的 ③ 就是 check_stairstep_top（唯一实现）；旧实现已删。"""
    df = _rise_then_stair()
    st = dsm.check_stairstep_top(df)
    sig = dsm.detect_distribution(df)["signals"]["stairstep_vol_decline"]
    assert sig["hit"] is st["hit"] is True
    n = len(df)
    assert sig["detail"]["bars_ago"] == st["bars_ago"]
    assert sig["detail"]["top_bars_ago"] == n - 1 - st["top_i"]
    assert not hasattr(dsm, "_leg_stairstep_vol_decline")


def _stair_after_strong_bulls(bear_vols):
    """200 根慢涨，顶部前最后 3 根阳线量 2000；顶部后 3 根阴线按 bear_vols 放量。"""
    close = [10 + 0.05 * i for i in range(200)]  # 200 根：DKS 要足够历史才有值
    open_ = [c - 0.02 for c in close]
    vol = [1000.0] * 197 + [2000.0] * 3
    top = close[-1]
    for k, v in enumerate(bear_vols):  # 每根跌 7%，第 3 根收盘跌破 DKS（平量也算）
        o = top * (1 - 0.08 * k)
        close.append(o * 0.93)
        open_.append(o)
        vol.append(v)
    close += [close[-1]] * 10
    open_ += [close[-1]] * 10
    vol += [800.0] * 10
    return _df(close, open_, vol)


def test_stair_volume_compared_with_bulls_v0651():
    """owner 2026-12-03 #14「量放的不大，跟阳线比」：连阴段均量 < 段前 3 根阳线均量 × 0.9 ⇒ 不算。"""
    weak = dsm.check_stairstep_top(_stair_after_strong_bulls((1700.0, 1720.0, 1740.0)))
    assert weak["hit"] is False  # 段均 1720 / 阳线 2000 = 0.86
    ok = dsm.check_stairstep_top(_stair_after_strong_bulls((1900.0, 1950.0, 2000.0)))
    assert ok["hit"] and ok["vol_vs_bull"] == 0.975
