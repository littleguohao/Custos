"""TODO #136（v0.675）：持仓量价判定自 technical_monitor 迁入 core/factors/holding_price_volume，判定逐位不变。

``FROZEN`` 是迁移**前**（technical_monitor 内的旧实现）在同一批 40 组合成输入上的输出摘要；开发机另对拍 2910 个快照真实
as-of 点全部一致（见 CHANGELOG v0.675）。改判定语义 ⇒ 本测试红，须 --bump 并更新摘要。"""

import hashlib
import json

import numpy as np
import pandas as pd

from custos.core.factors import holding_price_volume as hpv
from custos.pipeline.market_timing import technical_monitor as tm

FROZEN = "40d681f5ac4a"
CODES = ["600000", "300750", "688321", "002074", "830799", "000001"]


def _synth(seed, n=260):
    rng = np.random.default_rng(seed)
    c = 10 * np.cumprod(1 + rng.normal(0.001, 0.03, n))
    o = c * (1 + rng.normal(0, 0.012, n))
    h = np.maximum(c, o) * (1 + np.abs(rng.normal(0, 0.01, n)))
    lo = np.minimum(c, o) * (1 - np.abs(rng.normal(0, 0.01, n)))
    v = rng.lognormal(13, 0.5, n)
    if seed % 3 == 0:  # 放量大阴
        c[-1] = c[-2] * 0.94
        o[-1] = c[-2] * 1.0
        v[-1] = v[-6:-1].mean() * 2
    if seed % 5 == 0:  # 两根中大阳
        c[-2] = c[-3] * 1.06
        o[-2] = c[-3]
        c[-1] = c[-2] * 1.06
        o[-1] = c[-2]
        h[-2:] = c[-2:] * 1.005
        lo[-2:] = o[-2:] * 0.995
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2023-01-02", periods=n),
            "open": o,
            "high": h,
            "low": lo,
            "close": c,
            "volume": v,
        }
    )


def _digest(obj):
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


def test_outputs_bitwise_equal_to_pre_migration():
    got = {
        str(s): hpv.price_volume_state(_synth(s), CODES[s % len(CODES)])
        for s in range(40)
    }
    assert _digest(got) == FROZEN
    flags = {
        k: sum(bool(v.get(k)) for v in got.values())
        for k in ("heavy_large_bear", "two_medium_large_bull")
    }
    assert (
        flags["heavy_large_bear"] > 0 and flags["two_medium_large_bull"] > 0
    )  # 夹具确实覆盖到两类信号


def test_technical_monitor_assembles_from_factor():
    df = _synth(3)
    df["amount"] = df["close"] * df["volume"]  # analyze 的周 / 月重采样要成交额列
    assert tm.price_volume_state is hpv.price_volume_state
    assert tm.analyze(df, "600000")["price_volume"] == hpv.detect(df, "600000")
    assert hpv.detect(None) is None


def test_technical_monitor_holds_no_price_volume_judgement():
    """technical_monitor 只留读数与拼装：不再定义量价判定函数，版本表不再单独跟踪它。"""
    from custos.core import factor_versions as fv

    for name in (
        "_pv_snapshot",
        "_pv_bear_flags",
        "_pv_shrink_reversal_flags",
        "_pv_two_medium_large_bull",
        "_bull_metrics",
    ):
        assert not hasattr(tm, name), name
    assert (
        "technical_monitor" not in fv.tracked_files()
        and "holding_price_volume" in fv.tracked_files()
    )
    entry = fv.load()["factors"]["holding_price_volume"]
    assert entry["migrated_from"] == "technical_monitor" and entry["version"] >= 7
