"""回调缩量企稳 v2（owner 2026-11-25；v0.659 上 live，owner 2026-12-07「换吧」）。"""

import numpy as np
import pandas as pd

from custos.core.factors import ignition as ig
from helpers_rally import fixed_rally  # noqa: F401  v0.591 合成序列无平台点，固定上涨段


def _df(bar_vol=500.0, bar_body=0.005):
    up = np.linspace(10, 15, 40)
    down = np.linspace(15, 14.0, 9)
    close = np.r_[np.full(30, 10.0), up, down]
    vol = np.r_[
        np.full(30, 800.0),
        np.full(40, 1000.0),
        [1500, 1300, 1100, 800, 700, 600, 500, 450],
        [bar_vol],
    ]
    open_ = close * (1 + 0.001)
    open_[-1] = close[-1] * (1 + bar_body)
    return pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) * 1.01,
            "low": np.minimum(open_, close) * 0.99,
            "close": close,
            "volume": vol,
        }
    )


def test_v2_hit_on_decaying_pullback(fixed_rally):
    assert ig.check_pullback_shrink(_df(), dks_last=12.0)["hit"] is True


def test_v2_miss_when_bar_volume_spikes(fixed_rally):
    """owner #40：当根放量（阴线量 ≥ 前 5 日均量 0.9 倍）不算。"""
    r = ig.check_pullback_shrink(_df(bar_vol=1500.0), dks_last=12.0)
    assert r["hit"] is False and r["conditions"]["bar_vol"] is False


def test_v2_miss_when_bar_body_large(fixed_rally):
    """owner #42：缩量但 K 线大（实体 ≥4%）不算。"""
    r = ig.check_pullback_shrink(_df(bar_body=0.05), dks_last=12.0)
    assert r["hit"] is False and r["conditions"]["bar_body"] is False


def test_v2_hold_dks_or_prev_low_pinned_v0585(fixed_rally):
    """owner 2026-11-25：守住支撑是数值判断，退出人工校准，由本钉测管——DKS 或前一低点守住其一即可。"""
    df = _df()
    assert (
        ig.check_pullback_shrink(df, dks_last=12.0)["conditions"]["hold"] is True
    )  # 守 DKS
    assert (
        ig.check_pullback_shrink(df, dks_last=20.0)["conditions"]["hold"] is True
    )  # 破 DKS 但守前低（上涨起点 10）
    low = df.copy()
    low.loc[low.index[-1], "close"] = 9.5
    low.loc[low.index[-1], "open"] = 9.5 * 1.005
    assert (
        ig.check_pullback_shrink(low, dks_last=20.0)["conditions"]["hold"] is False
    )  # 两者都破


def test_live_pullback_shrink_is_v2_v0659():
    """v0.659：check_pullback_shrink 即 v2（末 / 初 1/3 均量、当根量与实体、守 DKS 或前一低点）；v1 常量已删。"""
    assert not hasattr(ig, "check_pullback_shrink_v2")
    assert not hasattr(ig, "PULLBACK_VOL_RATIO") and not hasattr(
        ig, "PULLBACK_MIN_DROP"
    )
    from custos.pipeline.screening import enrich_candidates as ec

    assert ec.check_pullback_shrink is ig.check_pullback_shrink


def test_perfect_b1_fit_shrink_reads_v2_decay_v0659():
    """完美 B1 贴合的缩量项读 v2 的 vol_decay（≤0.5 → 2 分，≤0.75 → 1 分）。"""
    from custos.core.factors import perfect_b1_fit as pf

    def pts(decay):
        return pf._shrink_degree_component(
            {"available": True, "detail": {"vol_decay": decay}}
        )["points"]

    assert (pts(0.45), pts(0.7), pts(0.8)) == (2.0, 1.0, 0.0)
