# -*- coding: utf-8 -*-
"""前置拉升波分类（建仓/拉升/冲刺）；冲刺波后的 B1 提醒

v0.649（owner 2026-12-03）：冲刺波定义 v2 上 live（mining_v2 16 张 owner 标注，v2 16/16、旧定义 12/16），
1800 由「受限」改为「提醒」（``cap_rules.sprint_wave`` 关）。

2026-08-06 从 `screening/enrich_candidates.py` 抽出（**零行为变化**，逐字搬）。
抽出的动因：因子实现必须**全项目唯一一份**，其他模块通过调用访问 ——
内联在 1723 行的选股链主流程里，既无法单独回测，也无法防止别处再写一份。
"""

from __future__ import annotations

from typing import Any, Optional

from custos.core.factors import b1_structure as _bs  # v0.591 上涨段唯一定位
from custos.core.factors._util import ohlcv_arrays as _ohlcv_arrays
from custos.core.indicators import ma, pct_change, vol_ma_prev  # noqa: E402  收盘均线 / 量比 / 涨跌幅唯一实现


FACTOR: dict[str, Any] = {
    "id": "wave_type",
    "name": "前置拉升波分类（建仓/拉升/冲刺），冲刺波后的 B1 提醒",
    "kind": "pattern",
    "status": "active",
    "evidence": "governance/research/R2_selection_price_volume.md",
    "research_ref": ["R2"],  # TODO #73 谱系回填（与 evidence 同源）
    "free_params": 11,  # TODO #74：WAVE_LOOKBACK + 冲刺波 v2 七个（v0.649）+ 建仓 / 拉升三个
    # 阈值/窗口（涨停判定/冲刺窗/加速/放量/长阳/二次启动；B1 文档口径区间与
    # WAVE_MIN_BARS 数据要求是固定常量，不计）——active 多参数 ⇒ 须 research_ref
    "note": "前置拉升波分类（建仓/拉升/冲刺）；冲刺波 v0.649 起只提醒（cap_rules.sprint_wave 关，开关仍可恢复封顶）",
    "min_bars": 1,
    "live_use": "gate",
    "stage": "release",
}

WAVE_LOOKBACK = 60  # 拉升波分析窗口（日）
WAVE_MIN_BARS = 40  # 拉升波分类最少K线数
# 冲刺波 v2（v0.649，owner 2026-12-03 mining_v2 标注；讲义「连续涨停 + 高斜率加速 + 顶部放量 + 远离中长期成本区」）。
# 🔄 停用：WAVE_SPRINT_WINDOW（今天往前 20 根数涨停——高点在 19 根前时数漏，#10 300622）、
#    WAVE_SPRINT_MIN_LIMIT_UPS（涨停次数，不要求连续）、WAVE_TOP_VOL_RATIO（高点日量 / 前 5 日均量——前 5 日已放量时被摊薄，#9 000599 / #11 002167）
WAVE_SPRINT_MIN_LIMIT_RUN = 2  # 上涨段内最长连板根数下限（按代码前缀限幅）
WAVE_ACCEL_10D_GAIN = (
    25.0  # 待回测参数：高斜率加速（拉升段内最大10日涨幅%下限，i_low→i_high 段上计算）
)
WAVE_TOP_VOL_NEAR = 2  # 顶部放量：看高点前后各 2 根
WAVE_TOP_VOL_PRE_WIN = 20  # 顶部放量的基准：上涨段起点前 20 根均量
WAVE_TOP_VOL_PRE_RATIO = (
    2.0  # 顶部放量：高点前后最大量 ≥ 段前均量 × 2（1.5 同为 16/16，3 错 1 张）
)
WAVE_SPRINT_MA_WIN = 60  # 远离成本区：收盘均线根数
WAVE_SPRINT_MA_RATIO = 1.3  # 远离成本区：高点最高价 ≥ 60 日线 × 1.3（1.2 同为 16/16，1.4 错 2 张；排除 #16 000620、#7 002163）
WAVE_BUILDUP_GAIN = (25.0, 50.0)  # 建仓波段涨幅%（B1 §四.0 口径）
WAVE_RALLY_GAIN = (35.0, 50.0)  # 拉升波段涨幅%（B1 §四.0 口径）
WAVE_START_CANDLE_PCT = 5.0  # 待回测参数：启动段长阳单日涨幅%
WAVE_START_CANDLE_VOL = 1.5  # 待回测参数：启动段放量倍数
WAVE_SECOND_START_GAIN = 15.0  # 待回测参数：二次启动（前一段摆动幅度%下限）


def _find_rally_segment(
    df, lookback: int = WAVE_LOOKBACK
) -> Optional[tuple[int, int, int, int]]:
    """拉升段 → (seg_start, i_low, i_high, n)；找不到返回 None。
    v0.591 起委托唯一实现 ``b1_structure.rally_segment``（MACD 平台 N 结构，owner 2026-11-25）；
    ``seg_start`` = 近 lookback 根起点（供「二次启动」看段前摆动，v0.602 起不再用段左界）。🔄 原「窗口最低价 → 其后最高价」停用。"""
    seg = _bs.rally_segment(df)
    if seg is None or seg["i_low"] >= seg["n"] - 2:
        return None
    n = seg["n"]
    # v0.602（owner 2026-11-26）：二次启动窗口回到 v0.591 前的「近 lookback 根」，不随平台点段左界伸缩
    return max(0, n - lookback), seg["i_low"], seg["i_high"], n


def _limit_up_run(close, i_low: int, i_high: int, code: str = "") -> int:
    """上涨段（i_low→i_high）内最长连板根数（v0.649）。涨停走 ``code_utils.is_limit_up`` 唯一口径（按代码前缀分 10 / 20 / 30%）；
    prev close ≤0 的脏数据 bar 不计、并打断连板。🔄 原 ``_limit_up_days``：从今天往前 20 根数涨停次数、不要求连续。"""
    from custos.core.code_utils import is_limit_up  # noqa: PLC0415

    run = best = 0
    for t in range(i_low + 1, i_high + 1):
        hit = close[t - 1] > 0 and is_limit_up(
            code,
            pct_change(close[t], close[t - 1], digits=None),
            close=close[t],
            prev_close=close[t - 1],
        )
        run = run + 1 if hit else 0
        best = max(best, run)
    return best


def _accel_10d_gain(close, i_low: int, i_high: int) -> Optional[float]:
    """高斜率加速：拉升段（i_low→i_high）内最大 10 日涨幅。

    以今天为终点会在 B1 回调时点必然失效，必须在段上计算（code review 修复）。
    """
    if i_high - i_low < 10:
        return None
    return max(
        (float(close[t] / close[t - 10] - 1) * 100)
        for t in range(i_low + 10, i_high + 1)
        if close[t - 10] > 0
    )


def _top_vol_ratio(vol, i_low: int, i_high: int) -> Optional[float]:
    """顶部放量（v0.649）：高点前后各 WAVE_TOP_VOL_NEAR 根内最大量 / 上涨段起点前 WAVE_TOP_VOL_PRE_WIN 根均量。
    段前不足 1 根或均量为 0 → None。🔄 原口径：高点当日量 / 其前 5 日均量。"""
    pre = vol[max(0, i_low - WAVE_TOP_VOL_PRE_WIN) : i_low]
    base = float(pre.mean()) if len(pre) else 0.0
    if not base:
        return None
    near = vol[
        max(i_low, i_high - WAVE_TOP_VOL_NEAR) : min(
            len(vol), i_high + WAVE_TOP_VOL_NEAR + 1
        )
    ]
    return float(near.max()) / base


def _high_ma_ratio(df, high, i_high: int) -> Optional[float]:
    """远离成本区（v0.649）：高点最高价 / 当根 60 日收盘均线；均线不足 60 根 → None。"""
    m = float(ma(df["close"].astype(float), WAVE_SPRINT_MA_WIN).iloc[i_high])
    return float(high[i_high]) / m if m > 0 else None  # NaN > 0 为 False


def _start_bull_candle(close, vol, i_low: int, n: int) -> bool:
    """启动段放量长阳：启动低点后5日内存在涨幅>=5%且量>=前5日均量1.5倍"""
    for t in range(i_low + 1, min(i_low + 6, n)):
        base = vol_ma_prev(vol, t)  # v0.595 量比唯一实现
        # close[t-1] 守卫与上方 accel_10d（close[t-10] > 0）同款：prev close<=0 的脏数据
        # bar 直接跳过，不算启动长阳（此前缺这个守卫会 RuntimeWarning: divide by zero）。
        if (
            base
            and close[t - 1] > 0
            and pct_change(close[t], close[t - 1], digits=None) >= WAVE_START_CANDLE_PCT
            and vol[t] >= base * WAVE_START_CANDLE_VOL
        ):
            return True
    return False


def _second_start_swing(
    high, low, start: int, i_low: int
) -> tuple[bool, Optional[float]]:
    """二次启动：启动低点之前的窗口段已存在 >=15% 摆动（前一段拉升）。

    返回 (second_start, prior_swing)；窗口不足 5 根时 prior_swing 为 None。
    """
    if i_low - start >= 5:
        prior_swing = (
            float(high[start:i_low].max()) / float(low[start:i_low].min()) - 1
        ) * 100
        return prior_swing >= WAVE_SECOND_START_GAIN, prior_swing
    return False, None


def _classify_wave(
    seg_gain: float,
    limit_run: int,
    accel_10d: Optional[float],
    top_vol_ratio: Optional[float],
    high_ma_ratio: Optional[float],
    start_bull: bool,
    second_start: bool,
) -> str:
    """三分类判定：sprint > rally > buildup，冲突取保守（优先级短路）。
    冲刺波 v2（v0.649）= 段内连板 ≥2 ∧ 段内最大 10 日涨幅 ≥25% ∧ 顶部放量（段前均量 ×2）∧ 高点 ≥ 60 日线 ×1.3。"""
    accel_ok = accel_10d is not None and accel_10d >= WAVE_ACCEL_10D_GAIN
    top_vol_ok = top_vol_ratio is not None and top_vol_ratio >= WAVE_TOP_VOL_PRE_RATIO
    far_ok = high_ma_ratio is not None and high_ma_ratio >= WAVE_SPRINT_MA_RATIO
    if limit_run >= WAVE_SPRINT_MIN_LIMIT_RUN and accel_ok and top_vol_ok and far_ok:
        return "sprint"
    if second_start and WAVE_RALLY_GAIN[0] <= seg_gain <= WAVE_RALLY_GAIN[1]:
        return "rally"
    if WAVE_BUILDUP_GAIN[0] <= seg_gain <= WAVE_BUILDUP_GAIN[1] and start_bull:
        return "buildup"
    return "unknown"


def _wave_detail(
    seg_gain: float,
    limit_run: int,
    accel_10d: Optional[float],
    top_vol_ratio: Optional[float],
    high_ma_ratio: Optional[float],
    start_bull: bool,
    second_start: bool,
    prior_swing: Optional[float],
) -> dict[str, Any]:
    """detail 字段组装。v0.649：🔄 limit_up_count_20d → limit_up_run（段内最长连板）；
    top_vol_ratio 改为「高点前后最大量 / 段前均量」；新增 high_ma60_ratio。"""
    return {
        "seg_gain_pct": round(seg_gain, 2),
        "limit_up_run": limit_run,
        "accel_10d_gain_pct": round(accel_10d, 2) if accel_10d is not None else None,
        "top_vol_ratio": round(top_vol_ratio, 3) if top_vol_ratio is not None else None,
        "high_ma60_ratio": round(high_ma_ratio, 3)
        if high_ma_ratio is not None
        else None,
        "start_bull_candle": start_bull,
        "second_start": second_start,
        "prior_swing_pct": round(prior_swing, 2) if prior_swing is not None else None,
    }


def detect_wave_type(df, code: str = "") -> dict[str, Any]:
    """拉升波三分类（B1 §四.0）：sprint > rally > buildup，冲突取保守。

    detail.accel_10d_gain_pct 为拉升段（i_low→i_high）内最大 10 日涨幅，
    不以当日为终点（回调时点后置口径会失效）。
    """
    close, high, low, vol = _ohlcv_arrays(df)
    n = len(df)
    if n < WAVE_MIN_BARS:
        return {
            "wave_type": "unknown",
            "available": False,
            "detail": {"reason": f"K线不足{WAVE_MIN_BARS}根"},
        }
    seg = _find_rally_segment(df)
    if seg is None:
        return {
            "wave_type": "unknown",
            "available": True,
            "detail": {"reason": "无有效启动低点→阶段高点段"},
        }
    start, i_low, i_high, _ = seg

    seg_gain = (
        (float(high[i_high]) / float(close[i_low]) - 1) * 100 if close[i_low] else 0.0
    )
    limit_run = _limit_up_run(close, i_low, i_high, code)
    accel_10d = _accel_10d_gain(close, i_low, i_high)
    top_vol_ratio = _top_vol_ratio(vol, i_low, i_high)
    high_ma_ratio = _high_ma_ratio(df, high, i_high)
    start_bull = _start_bull_candle(close, vol, i_low, n)
    second_start, prior_swing = _second_start_swing(high, low, start, i_low)
    wave = _classify_wave(
        seg_gain,
        limit_run,
        accel_10d,
        top_vol_ratio,
        high_ma_ratio,
        start_bull,
        second_start,
    )
    detail = _wave_detail(
        seg_gain,
        limit_run,
        accel_10d,
        top_vol_ratio,
        high_ma_ratio,
        start_bull,
        second_start,
        prior_swing,
    )
    return {"wave_type": wave, "available": True, "detail": detail}


# v0.226（TODO #76③ / TODO #67 裸槽取舍）：detect_xxx 命名形态即规范名 ——
# 裸槽用别名填（registry() 按名字拾取 `detect`，同一函数对象，行为零变化）。
detect = detect_wave_type
