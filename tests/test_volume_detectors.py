"""底部放量合并候选。"""


def test_base_volume_levels_from_stage_low_v0570(monkeypatch):
    """owner 2026-11-24：点火 / 龙头量能 / 底部巨量合并为底部放量，按程度 1~3 星，当根形态不管。"""
    import numpy as np
    import pandas as pd

    from custos.core.factors import b1_structure as bs
    from custos.core.factors import volume_detectors as vd

    # 夹具全是阳线、MACD 平台点不足 ⇒ 走势三态固定为下跌（本测只钉放量档位；走势由 test_swing_state 管）
    monkeypatch.setattr(
        bs,
        "check_swing_state",
        lambda df: {"available": True, "state": "震荡下跌", "now": "震荡下跌"},
    )
    # v0.644 起只认 L 附近的放量：夹具里在放量处放一个平台底 L
    monkeypatch.setattr(
        bs,
        "macd_platform_segments",
        lambda d: [{"kind": "L", "idx": len(d) - 10, "price": 10.0}],
    )
    n = 200
    close = np.r_[
        np.linspace(20, 10, n - 12),
        [10.2, 10.8, 11.5, 12.0, 11.8, 11.6, 11.5, 11.4, 11.3, 11.2, 11.1, 11.0],
    ]
    vol = np.full(n, 1000.0)
    df = lambda v: pd.DataFrame(
        {
            "open": close * 0.99,
            "high": close * 1.01,
            "low": close * 0.98,
            "close": close,
            "volume": v,
        }
    )
    assert vd.check_base_volume(df(vol))["level"] == 0
    v1 = vol.copy()
    v1[n - 10] = 1600  # 单根放量阳线：v0.574 起不算（owner：一星没有实质意义）
    assert vd.check_base_volume(df(v1))["level"] == 0
    v2 = vol.copy()
    v2[n - 11 : n - 8] = 1800  # 连续 3 根 ≥ 地量 1.7 倍
    assert vd.check_base_volume(df(v2))["level"] == 2
    v3 = v2.copy()
    v3[n - 10] = 5000  # 巨量
    r = vd.check_base_volume(df(v3))
    assert r["level"] == 3 and r["stars"] == "⭐⭐⭐" and r["stage_low_i"] == n - 13


def test_base_volume_too_far_above_low_v0636(monkeypatch):
    """owner 2026-12-01（v3 #28 / #30）：放量时已离开底部太远不算底部放量——起点收盘 > 前 60 根最低收盘 × 1.2 ⇒ 不认。"""
    import numpy as np
    import pandas as pd

    from custos.core.factors import b1_structure as bs
    from custos.core.factors import volume_detectors as vd

    monkeypatch.setattr(
        bs,
        "check_swing_state",
        lambda df: {"available": True, "state": "震荡下跌", "now": "震荡下跌"},
    )
    # v0.644 起只认 L 附近的放量：夹具里在放量处放一个平台底 L
    monkeypatch.setattr(
        bs,
        "macd_platform_segments",
        lambda d: [{"kind": "L", "idx": len(d) - 10, "price": 10.0}],
    )
    n = 200

    def frame(rise: float, start_huge: int) -> pd.DataFrame:
        close = np.r_[np.linspace(20, 10, n - 15), np.linspace(10, 10 * (1 + rise), 15)]
        vol = np.full(n, 1000.0)
        vol[start_huge] = 5000
        return pd.DataFrame(
            {
                "open": close * 0.99,
                "high": close * 1.01,
                "low": close * 0.98,
                "close": close,
                "volume": vol,
            }
        )

    # 底部低点在 n-15（收盘 10）；巨量在最后一根
    near = vd.check_base_volume(frame(0.15, n - 1))  # 离低点 +15% ⇒ 认
    far = vd.check_base_volume(frame(0.30, n - 1))  # 离低点 +30% ⇒ 不认
    assert near["level"] == 3
    assert far["level"] == 0
    assert vd.BV_MAX_ABOVE_LOW == 0.20


def test_base_volume_location_by_trend_v0637(monkeypatch):
    """owner 2026-12-01「要看整体形态」：在跌 ⇒ 放量在 L 或 H 都算；横盘 ⇒ 只认 L 附近的放量；上涨 ⇒ 不算。
    每档只看最显著的那段放量（⭐⭐ 均量最大的 3 根）。"""
    import numpy as np
    import pandas as pd

    from custos.core.factors import b1_structure as bs
    from custos.core.factors import volume_detectors as vd

    n = 200
    close = np.r_[
        np.linspace(20, 10, n - 15), np.linspace(10, 11, 15)
    ]  # 底部低点在 n-15，之后离低点 ≤10%
    vol = np.full(n, 1000.0)
    vol[n - 12 : n - 9] = 1800  # 较弱的一段 ⭐⭐（n-12 ~ n-10）
    vol[n - 6 : n - 3] = 1900  # 最显著的一段 ⭐⭐（n-6 ~ n-4）
    df = pd.DataFrame(
        {
            "open": close * 0.99,
            "high": close * 1.01,
            "low": close * 0.98,
            "close": close,
            "volume": vol,
        }
    )

    def setup(state: str, l_idx: int, h_idx: int) -> None:
        monkeypatch.setattr(
            bs, "check_swing_state", lambda d: {"available": True, "state": state}
        )
        monkeypatch.setattr(
            bs,
            "macd_platform_segments",
            lambda d: [
                {"kind": "L", "idx": l_idx, "price": 10.0},
                {"kind": "H", "idx": h_idx, "price": 11.0},
            ],
        )

    # 🔄 v0.644（owner「只过滤出在 L 点附近放量」）：在跌时 H 上的放量也不算，L 附近才算
    setup("震荡下跌", l_idx=n - 15, h_idx=n - 5)
    assert vd.check_base_volume(df)["level"] == 0
    setup("震荡下跌", l_idx=n - 5, h_idx=n - 15)
    r = vd.check_base_volume(df)
    assert (
        r["level"] == 2 and r["start"] == n - 6 and r["location"] == "下跌后企稳·L 附近"
    )
    setup(
        "下跌转横盘", l_idx=n - 15, h_idx=n - 5
    )  # 横盘：最显著那段在 H 上 ⇒ 不算（不回落到较弱的一段）
    assert vd.check_base_volume(df)["level"] == 0
    setup("横盘震荡", l_idx=n - 3, h_idx=n - 15)  # 横盘：最显著那段离 L 近 ⇒ 算
    r = vd.check_base_volume(df)
    assert r["level"] == 2 and r["location"] == "横盘·L 附近"
    setup("下跌转上涨", l_idx=n - 3, h_idx=n - 15)  # 上涨 ⇒ 不算
    assert vd.check_base_volume(df)["level"] == 0


def test_base_volume_requires_low_held_and_prior_decline_v0639(monkeypatch):
    """owner 2026-12-01「没有企稳还在创新低的不行」：放量后收盘跌破底部低点 ⇒ 不算；
    「下跌后」的横盘才算：走势里没有下跌段时，底部低点须比前 250 根最高收盘低 ≥20%。"""
    import numpy as np
    import pandas as pd

    from custos.core.factors import b1_structure as bs
    from custos.core.factors import volume_detectors as vd

    n = 300

    def frame(tail: list[float], head_top: float = 20.0) -> pd.DataFrame:
        close = np.r_[np.linspace(head_top, 10, n - len(tail)), tail]
        vol = np.full(n, 1000.0)
        vol[n - 8 : n - 5] = 1900  # 一段 ⭐⭐
        return pd.DataFrame(
            {
                "open": close * 0.99,
                "high": close * 1.01,
                "low": close * 0.98,
                "close": close,
                "volume": vol,
            }
        )

    monkeypatch.setattr(
        bs,
        "macd_platform_segments",
        lambda d: [
            {"kind": "L", "idx": n - 7, "price": 10.0},
            {"kind": "H", "idx": n - 30, "price": 11.0},
        ],
    )
    held = [10.0, 10.2, 10.4, 10.6, 10.8, 10.9, 10.7, 10.5, 10.4, 10.3]
    broke = [
        10.0,
        10.2,
        10.4,
        10.6,
        10.8,
        10.9,
        10.4,
        10.0,
        9.8,
        9.6,
    ]  # 放量后跌破底部低点 10.0
    monkeypatch.setattr(
        bs, "check_swing_state", lambda d: {"available": True, "state": "震荡下跌"}
    )
    assert vd.check_base_volume(frame(held))["location"] == "下跌后企稳·L 附近"
    assert vd.check_base_volume(frame(broke))["level"] == 0
    monkeypatch.setattr(
        bs, "check_swing_state", lambda d: {"available": True, "state": "横盘震荡"}
    )
    assert (
        vd.check_base_volume(frame(held))["location"] == "横盘·L 附近"
    )  # 从 20 跌到 10：下跌在先
    assert (
        vd.check_base_volume(frame(held, head_top=11.0))["level"] == 0
    )  # 只比高点低 9%：不是下跌后的横盘


def test_base_volume_needs_clear_volume_and_low_position_v0643(monkeypatch):
    """owner 2026-12-02（mining_v6）：放量须相对近期量明显放大；放量起点须在近 250 根收盘区间下半部。"""
    import numpy as np
    import pandas as pd

    from custos.core.factors import b1_structure as bs
    from custos.core.factors import volume_detectors as vd

    monkeypatch.setattr(
        bs, "check_swing_state", lambda d: {"available": True, "state": "震荡下跌"}
    )
    monkeypatch.setattr(
        bs,
        "macd_platform_segments",
        lambda d: [{"kind": "L", "idx": len(d) - 7, "price": 10.0}],
    )
    n = 300

    def frame(close: np.ndarray, vol: np.ndarray) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "open": close * 0.99,
                "high": close * 1.01,
                "low": close * 0.98,
                "close": close,
                "volume": vol,
            }
        )

    close = np.r_[np.linspace(20, 10, n - 15), np.linspace(10, 10.8, 15)]
    base = np.full(n, 1000.0)
    base[n - 80 :] = 1600.0  # 近期量已放大
    base[n - 15 : n - 12] = 500.0  # 几根地量：「≥ 20 根地量 1.7 倍」很容易满足
    weak = base.copy()
    weak[n - 8 : n - 5] = 1900.0  # ≥ 地量 1.7 倍，但只有前 20 日均量 1.3 倍
    assert vd.check_base_volume(frame(close, weak))["level"] == 0
    clear = base.copy()
    clear[n - 8 : n - 5] = (
        2800.0  # 前 20 日均量 1.9 倍；不到前 60 日均量 2 倍，不算巨量
    )
    assert vd.check_base_volume(frame(close, clear))["level"] == 2
    # 一年内先大涨再回调：放量起点在年度区间上半部 ⇒ 高位，不算
    high = np.r_[
        np.linspace(5, 20, n - 40), np.linspace(20, 15, 25), np.linspace(15, 15.5, 15)
    ]
    assert vd.check_base_volume(frame(high, clear))["level"] == 0


def test_base_volume_two_star_must_hug_l_v0646(monkeypatch):
    """owner 2026-12-02（mining_v8 #7）：「还是找 L 当根和附近两根有放量的情况」——⭐⭐ 那段放量与平台底 L 相隔 ≤1 根才算。"""
    import numpy as np
    import pandas as pd

    from custos.core.factors import b1_structure as bs
    from custos.core.factors import volume_detectors as vd

    n = 300
    close = np.r_[np.linspace(20, 10, n - 15), np.linspace(10, 10.8, 15)]
    vol = np.full(n, 1000.0)
    vol[n - 8 : n - 5] = 1900.0  # ⭐⭐：n-8 ~ n-6
    df = pd.DataFrame(
        {
            "open": close * 0.99,
            "high": close * 1.01,
            "low": close * 0.98,
            "close": close,
            "volume": vol,
        }
    )
    monkeypatch.setattr(
        bs, "check_swing_state", lambda d: {"available": True, "state": "震荡下跌"}
    )

    def with_l(idx: int) -> int:
        monkeypatch.setattr(
            bs,
            "macd_platform_segments",
            lambda d: [{"kind": "L", "idx": idx, "price": 10.0}],
        )
        return vd.check_base_volume(df)["level"]

    assert vd.BV_L_GAP_MAX == 1
    assert with_l(n - 9) == 2  # 紧挨放量段前一根
    assert with_l(n - 7) == 2  # 放量段内
    assert with_l(n - 10) == 0  # 相隔 2 根
