# -*- coding: utf-8 -*-
"""知行量价（good_b1）正向因子 + 主力出货五方式负向因子 + score 接线测试。

表驱动：注入合成 OHLCV，不依赖 TdxW/网络。
"""

import pandas as pd

from custos.core.factors import distribution as _f_distribution
from custos.pipeline.screening import enrich_candidates as ec
from custos.pipeline.screening import score_candidates as sc
from helpers_rally import fixed_rally  # noqa: F401  v0.591 合成序列无平台点，固定上涨段


def make_df(closes, vols=None, opens=None, highs=None, lows=None):
    n = len(closes)
    closes = [float(x) for x in closes]
    opens = [float(x) for x in (opens if opens is not None else closes)]
    highs = [
        float(x)
        for x in (
            highs
            if highs is not None
            else [max(o, c) * 1.005 for o, c in zip(opens, closes)]
        )
    ]
    lows = [
        float(x)
        for x in (
            lows
            if lows is not None
            else [min(o, c) * 0.995 for o, c in zip(opens, closes)]
        )
    ]
    return pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=n, freq="B"),
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": [float(v) for v in (vols or [1000.0] * n)],
            "amount": [0.0] * n,
        }
    )


# ---------- 知行趋势线 zhixing_state（QSX/DKS） ----------


def test_zhixing_bull_and_golden_cross():
    closes = [10.0] * 120 + [10 + i * 0.3 for i in range(1, 30)]
    r = ec.zhixing_state(make_df(closes))
    assert r["available"] and r["qsx_gt_dks"] and r["close_above_qsx"]
    assert r["days_since_golden_cross"] is not None


def test_zhixing_bear_and_unavailable():
    closes = [30.0 - i * 0.12 for i in range(150)]
    r = ec.zhixing_state(make_df(closes))
    assert r["available"] and r["qsx_gt_dks"] is False
    assert ec.zhixing_state(make_df([10.0] * 100))["available"] is False


# ---------- 放量点火 check_ignition ----------


def test_ignition_hit():
    closes = [10.0] * 30
    closes[-1] = closes[-2] * 1.04
    opens = list(closes)
    opens[-1] = closes[-2]  # 收阳
    vols = [1000.0] * 20 + [500.0] * 9 + [1300.0]  # 前段缩量后放量
    r = ec.check_ignition(make_df(closes, vols=vols, opens=opens))
    assert r["hit"] is True
    assert r["detail"]["vol_ratio5"] >= 1.5


def test_ignition_miss_on_flat():
    r = ec.check_ignition(make_df([10.0] * 30))
    assert r["available"] and r["hit"] is False


# ---------- 回调缩量企稳 check_pullback_shrink ----------


def test_pullback_shrink_hit(fixed_rally):
    closes = (
        [10.0] * 10
        + [10 + i * 0.33 for i in range(15)]
        + [14.2, 14.0, 13.9, 13.85, 13.8]
    )
    # v0.659 回调缩量 v2：回调段量一路缩（末 / 初 1/3 均量 ≤0.75），当根不放量
    vols = [1000.0] * 10 + [2000.0] * 15 + [900.0, 700.0, 550.0, 450.0, 400.0]
    r = ec.check_pullback_shrink(make_df(closes, vols=vols), dks_last=None)
    assert r["hit"] is True
    assert r["detail"]["drop_from_high_pct"] >= 3.0 and r["detail"]["vol_decay"] <= 0.75


def test_pullback_shrink_miss_when_volume_not_shrinking():
    closes = (
        [10.0] * 10
        + [10 + i * 0.33 for i in range(15)]
        + [14.2, 14.0, 13.9, 13.85, 13.8]
    )
    vols = [1000.0] * 30  # 回调不缩量
    r = ec.check_pullback_shrink(make_df(closes, vols=vols), dks_last=None)
    assert r["hit"] is False


# ---------- 出货五方式 detect_distribution ----------


def test_distribution_top_huge_vol_bear():
    # 20 平 + 10 快涨(~+35%) + 顶部天量大阴(-6%, 4x量)
    base = [10.0] * 50  # v0.578：v2 需 ≥61 根
    up = [10.0 * (1.031**i) for i in range(1, 11)]
    red_open = up[-1]
    red_close = up[-1] * 0.94
    closes = base + up + [red_close]
    opens = base + up + [red_open]
    vols = [1000.0] * 50 + [1500.0] * 10 + [4200.0]
    r = ec.detect_distribution(make_df(closes, vols=vols, opens=opens), code="600000")
    assert r["available"]
    assert r["signals"]["top_huge_vol_bear"]["hit"] is True
    assert r["severe"] is True and r["top_bear"]["hit"] is True  # v0.578：①② 只提醒
    _assert_level_from_3_to_6(r)  # ①② 不抬风险等级（owner 2026-11-24）


def _assert_level_from_3_to_6(r):
    """风险等级只按 ③~⑥ 计（①② 只提醒）。v0.658 起 ⑤ 只看量，顶部单根放量大阴本身也会让 ⑤ 命中。"""
    others = [
        k for k in r["hits"] if k not in ("top_huge_vol_bear", "subhigh_vol_bear")
    ]
    want = "high" if len(others) >= 2 else ("watch" if others else "none")
    assert r["risk_level"] == want


def test_distribution_green_heavy_red_light():
    """v0.658 ⑤ 只看量：顶部 10 根阴量 > 阳量，且 ≥ 之前 10 根阳线均量（夹具补足 60 根、前段为量 1000 的阳线）。"""
    closes = [10.0 * (1.006**i) for i in range(50)]
    opens = [c / 1.006 for c in closes]
    vols = [1000.0] * 50
    price = closes[-1]
    for _ in range(5):
        opens.append(price)
        closes.append(price * 0.97)
        vols.append(2200.0)
        price = price * 0.97
        opens.append(price)
        closes.append(price * 1.008)
        vols.append(700.0)
        price = price * 1.008
    r = ec.detect_distribution(make_df(closes, vols=vols, opens=opens), code="600000")
    assert r["signals"]["top_green_heavy_red_light"]["hit"] is True
    assert r["risk_level"] in ("watch", "high")


def test_distribution_none_on_healthy_uptrend():
    closes = [10.0 + i * 0.15 for i in range(60)]
    vols = [1000.0 + i * 5 for i in range(60)]
    r = ec.detect_distribution(make_df(closes, vols=vols), code="600000")
    assert r["available"] and r["hits"] == [] and r["risk_level"] == "none"


# ---------- compute_metrics 落盘新字段 ----------


def test_compute_metrics_has_new_fields():
    closes = [10.0] * 120 + [10 + i * 0.2 for i in range(1, 20)]
    m = ec.compute_metrics(make_df(closes), None, code="600000")
    for key in [
        "zhixing",
        "ignition",
        "pullback_shrink",
        "ride_above_fast",
        "b1_ignition",
        "distribution",
        "distribution_confirm",  # 2026-08-13：次日确认豁免层（25chuhuo 缺口）
    ]:
        assert key in m, f"缺字段 {key}"
    assert m["zhixing"]["available"] is True


# ---------- score_candidates 接线 ----------


def _scand(**extra):
    base = dict(
        code="600000",
        name="示例",
        sector="半导体",
        theme_id="t",
        formula_hits=[],
        patterns={
            "bbi_above": True,
            "j_low": True,
            "volume_contraction": True,
            "reversal_k_candidate": True,
            "relative_strength_strong": True,
        },
        daily_j=10.0,
        stop_loss_ref={"price": 10.0, "basis": "x"},
        is_holding=False,
        # 技术强(bbi+反转K+RS=65) + 资金意图强(b1点火+量能主线) → base 强×强 = A
        b1_ignition={"hit": True},
        volume_sustain={"status": "mainline_confirmed"},
    )
    base.update(extra)
    return base


SECTOR = {"state": "主升", "score": 80}


def test_score_positive_zhixing_and_ignition_add():
    s0 = sc.score_candidate(_scand(), SECTOR, "做多")
    s1 = sc.score_candidate(
        _scand(
            zhixing={"available": True, "qsx_gt_dks": True},
            ignition={"hit": True},
            pullback_shrink={"hit": True},
            b1_ignition={"hit": True},
        ),
        SECTOR,
        "做多",
    )
    c = s1["score_detail"]["factor_contrib"]
    # v0.61：知行多头 6->9；v0.636（owner 2026-12-01）B1 点火退役 8->0
    assert c.get("zhixing_bull") == 9 and c.get("b1_ignition") == 0
    assert (
        c.get("ignition") == 0 and c.get("pullback_shrink") == 5
    )  # v0.61：回调缩量 3->5；v0.648 放量点火并入底部放量 4->0
    assert (
        s1["score_detail"]["technical_score"] >= s0["score_detail"]["technical_score"]
    )


def test_distribution_cap_high_forces_d():
    s = sc.score_candidate(
        _scand(
            distribution={
                "available": True,
                "hits": ["top_huge_vol_bear"],
                "risk_level": "high",
            }
        ),
        SECTOR,
        "做多",
    )
    assert s["bucket"] == "D" and "distribution_high" in s["risk_flags"]


def test_distribution_watch_flag_only_v0530():
    """v0.530（owner 2026-11-16）：出货 watch 只标记、不封顶、不构成受限。"""
    s = sc.score_candidate(
        _scand(
            distribution={
                "available": True,
                "hits": ["top_green_heavy_red_light"],
                "risk_level": "watch",
            }
        ),
        SECTOR,
        "做多",
    )
    assert "distribution_watch" in s["risk_flags"] and s["bucket"] != "C"
    assert s["b1_status"] != "受限"


def test_distribution_cap_disabled_keeps_a():
    s = sc.score_candidate(
        _scand(
            distribution={
                "available": True,
                "hits": ["top_huge_vol_bear"],
                "risk_level": "high",
            }
        ),
        SECTOR,
        "做多",
        cap_rules={"distribution_cap": False},
    )
    # v0.58：cap_rules 只关**封顶**这条通道；分数层的出货减分（high −20）是
    # 独立通道、不受 cap_rules 影响。v0.63 权重下 base 71−20=51 落「中」，
    # 中×强 = B（v0.61 时 80−20=60 恰「强」为 A；v0.58 时 62−20=42 为 B）。
    assert (
        s["bucket"] == "B" and "distribution_detected_cap_disabled" in s["risk_flags"]
    )


# ---------- 25chuhuo 覆盖度缺口（2026-08-13，owner 批准）----------


def _sig1_bars(next_close=None, next_open=None, next_low=None):
    """① 顶部天量大阴的构造（沿用 test_distribution_top_huge_vol_bear），
    可选追加一根「次日」K（T+1 判定的对象）。

    返回 (df,) —— 信号 K 的开/收/低由调用方按常量自算：
    red_open = 10×1.031**10，red_close = red_open×0.94，sig_low = min×0.995。
    """
    base = [10.0] * 50  # v0.578：v2 需 ≥61 根
    up = [10.0 * (1.031**i) for i in range(1, 11)]
    red_open = up[-1]
    red_close = up[-1] * 0.94
    closes = base + up + [red_close]
    opens = base + up + [red_open]
    vols = [1000.0] * 50 + [1500.0] * 10 + [4200.0]
    if next_close is not None:
        closes.append(next_close)
        opens.append(next_open if next_open is not None else next_close)
        vols.append(1000.0)
    highs = [max(o, c) * 1.005 for o, c in zip(opens, closes)]
    lows = [min(o, c) * 0.995 for o, c in zip(opens, closes)]
    if next_low is not None:
        lows[-1] = next_low
    return make_df(closes, vols=vols, opens=opens, highs=highs, lows=lows)


_RED_OPEN = 10.0 * (1.031**10)
_RED_CLOSE = _RED_OPEN * 0.94
_SIG_LOW = min(_RED_OPEN, _RED_CLOSE) * 0.995


class TestNextDayConfirmExemption:
    """①/② 命中后的 T+1 豁免状态机（pending/confirmed/revoked）。

    讲义依据：中国中铁 14.12.22（无加速段放量=试盘非顶）、15.6.8（天量长阴后
    次日反包涨停=换庄）；01_swing_rules §七.2 的 T+1 收盘后判定条款。
    """

    def test_signal_on_last_bar_is_pending(self):
        df = _sig1_bars()
        r = ec.confirm_distribution(df, code="600000")
        assert r["available"]
        assert r["confirmations"]["top_huge_vol_bear"] == "pending", "次日未收盘"

    def test_next_day_recovers_is_revoked(self):
        """次日反包（收复信号 K 实体上沿）⇒ 豁免（换庄/假出货）。

        ⚠️ 反包根不能涨过 +10%：`_infer_price_limit` 会从实际行情自纠涨跌幅制度，
        一根 +12% 的 K 会把该票判成 20% 板 ⇒ ①的大阴阈值变 10%、信号 K 不再命中。
        """
        df = _sig1_bars(next_close=13.6, next_open=_RED_CLOSE)  # +6.6% 收复实体上沿
        r = ec.confirm_distribution(df, code="600000")
        assert r["confirmations"]["top_huge_vol_bear"] == "revoked"
        assert r["revoked"] == ["top_huge_vol_bear"]

    def test_next_day_breaks_low_is_confirmed(self):
        """次日破信号 K 低点且不收复 ⇒ 确认派发。"""
        df = _sig1_bars(
            next_close=_RED_CLOSE * 0.96,  # 继续大跌
            next_open=_RED_CLOSE * 0.97,
            next_low=_RED_CLOSE * 0.95,  # 破信号 K 低点
        )
        r = ec.confirm_distribution(df, code="600000")
        assert r["confirmations"]["top_huge_vol_bear"] == "confirmed"
        assert r["revoked"] == []

    def test_detect_semantics_untouched(self):
        """豁免层不改 detect_distribution 的命中语义（hits/risk_level 照旧）。"""
        df = _sig1_bars(next_close=13.6, next_open=_RED_CLOSE)  # 见上：不超过 +10%
        r = ec.detect_distribution(df, code="600000")
        assert r["signals"]["top_huge_vol_bear"]["hit"] is True  # 豁免不影响命中
        assert r["severe"] is True and r["top_bear"]["hit"] is True  # v0.578：①② 只提醒
        _assert_level_from_3_to_6(r)  # ①② 不抬风险等级（owner 2026-11-24）


class TestStairstepCompleted:
    """③ 阶梯放量（v0.652 起 v2，owner 2026-12-04「可以换了」）：先找近 120 根顶部，顶部附近连续 ≥3 根放量 / 平量阴
    （跟阳线比），并跌破 QSX（放量）或 DKS（平量也判）。🔄 v0.652 前：最近 5 根跌破 + 往前连阴，不找顶部。"""

    @staticmethod
    def _top_then_bears(bear_vols, drop=0.05):
        closes = [10 + 0.02 * i for i in range(200)]  # 200 根慢涨到顶部（DKS 有值）
        opens = [c - 0.01 for c in closes]
        vols = [1000.0] * 200
        for v in bear_vols:
            opens.append(closes[-1])
            closes.append(closes[-1] * (1 - drop))
            vols.append(v)
        closes += [closes[-1]] * 5
        opens += [closes[-1]] * 5
        vols += [600.0] * 5
        return make_df(closes, vols=vols, opens=opens)

    def test_flat_volume_bears_count_and_dks_break(self):
        """平量阴也算（讲师：平量阴线也算）；量比 < 1.2 时走 DKS 跌破路径。"""
        r = ec.detect_distribution(self._top_then_bears([1000.0] * 3), code="600000")
        d = r["signals"]["stairstep_vol_decline"]
        assert d["hit"] is True, d
        assert d["detail"]["consecutive_bears"] == 3 and d["detail"]["below"] == "dks"
        assert d["detail"]["start_bars_ago"] == d["detail"]["top_bars_ago"] - 1

    def test_volume_qsx_break(self):
        r = ec.detect_distribution(
            self._top_then_bears([1500.0, 1600.0, 1700.0]), code="600000"
        )
        d = r["signals"]["stairstep_vol_decline"]
        assert d["hit"] is True and d["detail"]["below"] == "qsx"
        assert d["detail"]["vol_ratio5"] >= 1.2

    def test_no_top_not_stairstep_v0652(self):
        """🔄 旧口径命中的「长期走平后连阴跌破」：120 根里没有顶部 ⇒ v2 不算 ③。"""
        closes = [12.0] * 120 + [11.9, 11.8, 11.7, 11.5]
        opens = [12.0] * 120 + [11.95, 11.9, 11.8, 11.7]
        r = ec.detect_distribution(
            make_df(closes, vols=[1000.0] * 124, opens=opens), code="600000"
        )
        assert r["signals"]["stairstep_vol_decline"]["hit"] is False


class TestTopWindmill:
    """顶部大风车：高位 + 上下影都长 + 天量 + 次日不反包确认。

    v0.62：高位阈值 0.98->0.93（次高位计入）+ 新增天量腿。
    v0.658（owner 2026-12-07）：上影、下影各 ≥ 前收 2% 且 ≥ 实体 0.5 倍；天量 = 量 ≥ 前 60 根最大量 0.9 倍。
    """

    def _windmill_df(self, next_close=None, vol_spike=3000.0):
        # 60 根上行到 16，最后一根大风车 K：开 16.3 收 16.2（实体 0.1）高 16.8（上影 0.5）低 15.7（下影 0.5）
        # 大风车 K 放量（默认 3000 vs 前 60 根最大 1000 = 3 倍）--天量腿
        closes = [10.0 + i * 0.1 for i in range(60)]
        opens = list(closes)
        highs = [c * 1.01 for c in closes]
        lows = [c * 0.99 for c in closes]
        vols = [1000.0] * 60
        closes.append(16.2)
        opens.append(16.3)
        highs.append(16.8)
        lows.append(15.7)  # v0.658：下影也要 ≥ 前收 2%
        vols.append(vol_spike)
        if next_close is not None:
            closes.append(next_close)
            opens.append(next_close)
            highs.append(next_close * 1.01)
            lows.append(next_close * 0.99)
            vols.append(1000.0)
        return make_df(closes, vols=vols, opens=opens, highs=highs, lows=lows)

    def test_last_bar_windmill_is_pending(self):
        r = _f_distribution.detect_top_windmill(self._windmill_df(), code="600000")
        assert r["hit"] is True and r["status"] == "pending"

    def test_next_day_no_recovery_confirms(self):
        r = _f_distribution.detect_top_windmill(
            self._windmill_df(next_close=15.8), code="600000"
        )
        assert r["hit"] is True and r["status"] == "confirmed"

    def test_next_day_recovery_revokes(self):
        r = _f_distribution.detect_top_windmill(
            self._windmill_df(next_close=16.5), code="600000"
        )
        assert r["hit"] is True and r["status"] == "revoked"

    def test_not_near_top_no_hit(self):
        # 同样的大风车 K（放量）但出现在下跌途中（非高位）⇒ 不命中
        closes = [20.0 - i * 0.1 for i in range(60)]
        opens = list(closes)
        highs = [c * 1.01 for c in closes]
        lows = [c * 0.99 for c in closes]
        vols = [1000.0] * 60
        closes.append(14.2)
        opens.append(14.3)
        highs.append(14.8)
        lows.append(13.7)
        vols.append(3000.0)
        r = _f_distribution.detect_top_windmill(
            make_df(closes, vols=vols, opens=opens, highs=highs, lows=lows),
            code="600000",
        )
        assert r["hit"] is False

    def test_subhigh_windmill_hits_v062(self):
        """v0.62（owner 定向）：次高位大风车计入--北方铜业 2026-08-10 复刻。

        60 根上行到 16.0 顶，回调 4 根到 ~15.1（94.4% 高位比），大风车 K
        上下影各约 2.5% + 天量 2.5×，次日不反包 -> confirmed。
        （v0.58 口径 0.98 会把 94.4% 的次高位全部漏掉。）
        """
        closes = [10.0 + i * 0.1 for i in range(60)]  # 到 15.9
        closes += [15.9, 15.5, 15.2, 15.05]  # 顶 16.0 附近冲高回落
        opens = list(closes)
        highs = [c * 1.01 for c in closes]
        lows = [c * 0.99 for c in closes]
        vols = [1000.0] * len(closes)
        # 大风车 K：开 15.10 收 15.08（实体 0.02）高 15.50（上影 0.40）低 14.70（下影 0.38）——v0.658 上下影各 ≥ 前收 2%
        closes.append(15.08)
        opens.append(15.10)
        highs.append(15.50)
        lows.append(14.70)
        vols.append(2500.0)
        # 次日不反包（收 < 15.10 实体上沿）
        closes.append(14.80)
        opens.append(14.90)
        highs.append(14.95)
        lows.append(14.70)
        vols.append(1000.0)
        r = _f_distribution.detect_top_windmill(
            make_df(closes, vols=vols, opens=opens, highs=highs, lows=lows),
            code="600000",
        )
        assert r["hit"] is True and r["status"] == "confirmed"

    def test_no_volume_spike_no_hit_v062(self):
        """天量腿：形态与位置都满足但量只有前 60 根最大量 0.85 倍（v0.658 门槛 0.9）⇒ 不命中。"""
        r = _f_distribution.detect_top_windmill(
            self._windmill_df(next_close=15.8, vol_spike=850.0), code="600000"
        )
        assert r["hit"] is False

    def test_detect_distribution_includes_confirmed_windmill_v062(self, monkeypatch):
        """v0.62 接线：confirmed 大风车进出货信号（watch 级）。"""
        from custos.core.factors import b1_structure as bs

        # 夹具 MACD 平台点不足；固定顶部区间（走势三态末段上涨），本测只钉大风车接线与 ①v2 同根命中
        monkeypatch.setattr(
            bs,
            "check_swing_state",
            lambda df: {"available": True, "state": "震荡上涨", "now": "震荡上涨"},
        )
        r = ec.detect_distribution(self._windmill_df(next_close=15.8), code="600000")
        assert r["signals"]["top_windmill"]["hit"] is True
        assert "top_windmill" in r["hits"]
        # v0.578：该大风车 K 同时是顶部放量阴线（①v2，阴量 > 前 3 根阳线且放量），①② 不抬等级；
        # v0.658 ⑤ 只看量，顶部这根 3 倍量阴线也让 ⑤ 命中 ⇒ ⑤ + ⑥ 两项 = high
        assert r["signals"]["top_huge_vol_bear"]["hit"] is True
        _assert_level_from_3_to_6(r)

    def test_detect_distribution_pending_windmill_not_counted_v062(self):
        """pending（信号 K 为最后一根，T+1 未收盘）不计 hit--T+1 纪律。"""
        r = ec.detect_distribution(self._windmill_df(), code="600000")
        assert r["signals"]["top_windmill"]["hit"] is False
        assert "top_windmill" not in r["hits"]

    def test_confirm_aggregates_windmill(self):
        r = ec.confirm_distribution(self._windmill_df(), code="600000")
        assert r["available"] and r["top_windmill"]["hit"] is True
        assert r["top_windmill"]["status"] == "pending"
