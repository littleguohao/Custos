"""修复信号三条的数值边界钉测（owner 2026-12-07「纯数值就不用了」：退出人工校准，由本测管）。

① J 拐头：昨日 J < REPAIR_J_PREV_MAX(20) 且今日 J > 昨日；② 缩量止跌：量比（当根 / 前 5 根均量）≤ REPAIR_VOL_SHRINK(0.7)
且 |涨跌幅| ≤ REPAIR_CHANGE_PCT(2%)；③ 5 日相对强度（对上证）由负转正：今日 ≥0 > 昨日。"""

import numpy as np
import pandas as pd

from custos.core.factors import b1_structure as bs


def test_j_turn_up_boundaries():
    f = bs._repair_j_turn_up
    assert (
        f({"available": True, "j": 25.0, "j_prev": 19.9})[0] is True
    )  # 昨日 19.9 < 20，今日上拐
    assert (
        f({"available": True, "j": 25.0, "j_prev": 20.0})[0] is False
    )  # 昨日 J 须 < 20
    assert f({"available": True, "j": 8.0, "j_prev": 8.0})[0] is False  # 须上拐
    assert f({"available": False})[0] is False


def _shrink(today_vol, today_close):
    close = np.array([10.0] * 6 + [today_close])
    vol = np.array([100.0] * 6 + [today_vol])
    return bs._repair_shrink_stop(close, vol, len(close))[0]


def test_shrink_stop_boundaries():
    assert _shrink(70.0, 10.199) is True  # 量比 0.70（含）、涨 1.99%
    assert _shrink(71.0, 10.0) is False  # 量比 0.71
    assert _shrink(60.0, 10.201) is False  # 涨 2.01%
    assert _shrink(60.0, 9.801) is True  # 跌 1.99%
    assert _shrink(60.0, 9.799) is False  # 跌 2.01%


def test_rs_turn_boundaries():
    idx = pd.DataFrame({"close": [100.0] * 8})
    # 指数不动：rs5 = 个股 5 日涨幅；昨日 −1%（<0），今日 0%（≥0）⇒ 由负转正
    close = np.array([10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 9.9, 10.0])
    assert bs._repair_rs_turn(close, len(close), idx)[0] is True
    up = np.array([10.0] * 7 + [10.1])  # 昨日 rs5 = 0（不 < 0）⇒ 不算
    assert bs._repair_rs_turn(up, len(up), idx)[0] is False
    assert bs._repair_rs_turn(close, len(close), None)[0] is False  # 无指数不判
