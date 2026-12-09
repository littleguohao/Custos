"""反转 K 缩量门 v0.666（owner 2026-12-07「这里的量比指的是通达信中的量比值」「可以」）：通达信量比 ≤0.8，不看 20 日量分位；
选股链（entry_patterns）与持仓链（technical_monitor）同口径；技术分「极致缩量 +15」仍是量比 ≤0.5 且 20 日量分位 ≤10。"""

from custos.core import b1_thresholds as thr
from custos.core.factors import entry_patterns as ep
from custos.core.factors import (
    holding_price_volume as tm,
)  # v0.675 持仓量价判定迁入（TODO #136）


def test_reversal_k_uses_tdx_vol_ratio_not_pctile():
    assert thr.REVERSAL_VOL_RATIO_MAX == 0.8 and thr.VOL_RATIO_MAX == 0.5
    # 盲标 #3：J −12.7、量比 0.75、20 日量分位 25、跌 0.9%、振幅 2.2% ⇒ owner 判「是」
    j_low, contraction, rk = ep.reversal_flags(-12.7, 0.75, 25.0, -0.9, 2.2)
    assert j_low and not contraction and rk
    assert ep.reversal_flags(-12.7, 0.80, 90.0, -0.9, 2.2)[2] is True  # 0.8 含边界
    assert ep.reversal_flags(-12.7, 0.84, 5.0, -0.9, 2.2)[2] is False  # 盲标 #18 不确定
    assert ep.reversal_flags(15.0, 0.4, 0.0, 0.0, 1.0)[2] is False  # J 不低
    assert ep.reversal_flags(-5.0, 0.4, 0.0, 2.5, 1.0)[2] is False  # 涨跌超 ±2%


def test_holding_chain_same_rule():
    snap = {
        "volume_ratio_5": 0.75,
        "volume_rank20": 0.25,
        "change_pct": -0.9,
        "amplitude_pct": 2.2,
    }
    r = tm._pv_shrink_reversal_flags(snap)
    assert r["reversal_k_candidate"] is True and r["extreme_shrink"] is False
    assert (
        tm._pv_shrink_reversal_flags({**snap, "volume_ratio_5": 0.85})[
            "reversal_k_candidate"
        ]
        is False
    )
    block = tm._pv_thresholds_block()
    assert (
        block["reversal_volume_ratio_5_max"] == 0.8
        and block["extreme_shrink_volume_ratio_5_max"] == 0.5
    )
