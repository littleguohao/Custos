"""SB v2 候选（owner 2026-12-10 labels34 读回）：位置门 ≤ 前 120 根最高收盘 ×1.02、涨幅门 4%；缺省 v2=False 时 live 判定不变。"""

import numpy as np
import pandas as pd

from custos.core.factors import b2_surge_factor as b2


def _df(surge_close_vs_hi: float, gain_pct: float, n: int = 300):
    c = np.full(n, 10.0)
    c[200:240] = 12.0  # 异动前 120 根内的最高收盘 = 12
    c[240:] = 9.0
    t = n - 20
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


def test_position_gate_excludes_high_surge():
    lo = b2.detect_bottom_surge(_df(0.90, 6.0), v2=True)
    hi = b2.detect_bottom_surge(_df(1.06, 6.0), v2=True)
    assert lo["hit"] and lo["pos_vs_hi"] <= b2.SB2_POS_MAX
    assert not hi["hit"]
    assert b2.detect_bottom_surge(_df(1.06, 6.0))["hit"]  # 现行口径不看位置


def test_gain_gate_4pct_only_in_v2():
    d = _df(0.90, 4.5)  # 同 labels34 #11：涨 4.5%
    assert b2.detect_bottom_surge(d, v2=True)["hit"]
    assert not b2.detect_bottom_surge(d)["hit"]  # 现行 5% 门
    assert "pos_vs_hi" not in b2.detect_bottom_surge(_df(0.90, 6.0))  # 缺省输出形状不变
