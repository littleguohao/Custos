"""底部放量合并候选（v0.647：先在图里找最低点定底部，再看底部 L 前后的放量）。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from custos.core.factors import b1_structure as bs
from custos.core.factors import volume_detectors as vd

N = 300


def _frame(
    low_i: int, *, head: float = 20.0, low: float = 9.5, end: float = 10.2
) -> tuple:
    """从 head 跌到 10、在 low_i 落到最低 low，之后回到 end；量全是 1000。"""
    close = np.r_[
        np.linspace(head, 10.0, low_i),
        [low],
        np.linspace(low + 0.1, end, N - low_i - 1),
    ]
    vol = np.full(N, 1000.0)
    return close, vol


def _df(close: np.ndarray, vol: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=len(close)).strftime(
                "%Y-%m-%d"
            ),
            "open": close * 0.99,
            "high": close * 1.01,
            "low": close * 0.98,
            "close": close,
            "volume": vol,
        }
    )


@pytest.fixture
def patch(monkeypatch):
    """走势三态与平台点注入：本测只钉底部放量的组合逻辑（平台点 / 走势各有专测）。"""

    def _set(state: str, ls: list[tuple[int, float]]) -> None:
        monkeypatch.setattr(
            bs, "check_swing_state", lambda d: {"available": True, "state": state}
        )
        monkeypatch.setattr(
            bs,
            "macd_platform_segments",
            lambda d: [
                {"kind": "L", "idx": i, "price": p, "date": "2024-01-02"} for i, p in ls
            ],
        )

    return _set


def test_two_star_at_bottom_l(patch):
    """⭐⭐：底部 L 当根和前后 1 根内有连续 3 根明显放量（owner v8 #7「找 L 当根和附近两根」）。"""
    b = N - 30
    close, vol = _frame(b)
    patch("震荡下跌", [(b, 9.5)])
    vol[b - 1 : b + 2] = 1900.0
    r = vd.check_base_volume(_df(close, vol))
    assert (
        r["level"] == 2
        and r["stars"] == "⭐⭐"
        and r["start"] == b - 1
        and r["stage_low_i"] == b
    )
    assert r["location"].startswith("下跌后企稳·底部 L")
    vol[:] = 1000.0
    vol[b + 3 : b + 6] = 1900.0  # 与 L 相隔 3 根（v8 #2「距离底部已经 5 根了」）
    assert vd.check_base_volume(_df(close, vol))["level"] == 0


def test_three_star_giant_near_bottom_l(patch):
    b = N - 30
    close, vol = _frame(b)
    patch("震荡下跌", [(b, 9.5)])
    vol[b + 4] = 5000.0  # 相隔 4 根 ≤ BV_GIANT_L_GAP
    r = vd.check_base_volume(_df(close, vol))
    assert r["level"] == 3 and r["start"] == b + 4
    vol[b + 4] = 1000.0
    vol[b + 8] = 5000.0  # 相隔 8 根
    assert vd.check_base_volume(_df(close, vol))["level"] == 0


def test_looks_back_whole_chart_window(patch):
    """owner 2026-12-02「图片里有多少根就看多少根」：底部在 80 根前也认（原只看近 20 根）。"""
    b = N - 80
    close, vol = _frame(b)
    patch("震荡下跌", [(b, 9.5)])
    vol[b : b + 3] = 1900.0
    assert vd.BV_LOOKBACK == 120
    assert vd.check_base_volume(_df(close, vol))["level"] == 2


def test_still_making_new_low_is_not_bottom(patch):
    """最低点就是当根 = 还在创新低，不知道底在哪（owner 2026-12-01）。"""
    close, vol = _frame(N - 1)
    patch("震荡下跌", [(N - 1, 9.5)])
    vol[N - 3 :] = 5000.0
    assert vd.check_base_volume(_df(close, vol))["level"] == 0


def test_l_must_be_at_bottom_price(patch):
    """只认与最低点同一个底的 L（价位 ≤ 最低收盘 × 1.1）；反弹高处的 L 放量不算。"""
    b = N - 40
    close, vol = _frame(b, end=11.5)
    hi_l = N - 10  # 收盘约 11.2，比最低 9.5 高 18%
    patch("震荡下跌", [(b, 9.5), (hi_l, float(close[hi_l]))])
    vol[hi_l - 1 : hi_l + 2] = 1900.0
    assert vd.check_base_volume(_df(close, vol))["level"] == 0


def test_bigger_volume_wins(patch):
    """「放量越大越好」：双底两个 L 都有放量时取更强的一处。"""
    b1, b2 = N - 60, N - 20
    close, vol = _frame(b1)
    close[b2] = 9.6  # 第二个底，价位在最低 9.5 的 10% 以内
    patch("横盘转下跌", [(b1, 9.5), (b2, 9.6)])
    vol[b1 : b1 + 3] = 1750.0
    vol[b2 : b2 + 3] = 1950.0  # 都没到巨量（250 日均量 2 倍）
    r = vd.check_base_volume(_df(close, vol))
    assert r["level"] == 2 and r["start"] == b2


def test_trend_and_prior_decline(patch):
    b = N - 30
    close, vol = _frame(b)
    vol[b : b + 3] = 1900.0
    patch("下跌转上涨", [(b, 9.5)])  # L 前已在涨
    assert vd.check_base_volume(_df(close, vol))["level"] == 0
    patch("横盘震荡", [(b, 9.5)])  # 从 20 跌到 9.5：下跌后的横盘
    assert vd.check_base_volume(_df(close, vol))["location"].startswith("横盘·底部 L")
    close2, _ = _frame(b, head=10.5)  # 只比高点低 10%：不是下跌后的横盘
    patch("横盘震荡", [(b, 9.5)])
    assert vd.check_base_volume(_df(close2, vol))["level"] == 0


def test_volume_must_be_clear_relative_to_recent(patch):
    """v0.643（owner v6「底部没有明显放量」）：⭐⭐ 3 根均量须 ≥ 前 20 日均量 1.5 倍。"""
    b = N - 30
    close, vol = _frame(b)
    patch("震荡下跌", [(b, 9.5)])
    vol[b - 70 : b] = 1600.0  # 近期量已放大（前 60 日均量约 1550）
    vol[b - 12 : b - 9] = 500.0  # 几根地量：「≥ 地量 1.7 倍」很容易满足
    vol[b : b + 3] = 1900.0  # 只有前 20 日均量 1.3 倍
    assert vd.check_base_volume(_df(close, vol))["level"] == 0
    vol[b : b + 3] = 2600.0
    assert vd.check_base_volume(_df(close, vol))["level"] == 2


def test_bottom_must_be_low_in_year(patch):
    """v0.643（owner v6「高位横盘」）：底部 L 须在近 250 根收盘区间下半部。"""
    b = N - 30
    close = np.r_[
        np.linspace(5, 20, N - 60), np.linspace(20, 15, 30), np.linspace(15, 15.5, 30)
    ]
    close[b] = 14.8
    vol = np.full(N, 1000.0)
    vol[b : b + 3] = 1900.0
    patch("震荡下跌", [(b, 14.8)])
    assert vd.check_base_volume(_df(close, vol))["level"] == 0


def test_short_history_unavailable():
    close = np.linspace(20, 10, 100)
    r = vd.check_base_volume(_df(close, np.full(100, 1000.0)))
    assert r["available"] is False and r["level"] == 0
