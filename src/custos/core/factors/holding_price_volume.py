# -*- coding: utf-8 -*-
"""持仓量价判定（holding_price_volume）—— 持仓链 B1 信号的量价输入（v0.675，TODO #136）。

2026-12-09 从 ``pipeline/market_timing/technical_monitor.py``（L3 择时包）迁入：放量中大阴 / 缩量小阴 / 大阴线 /
BBI 上方两根中大阳 / 极致缩量 / 反转 K 候选（不含 J）。**判定逐位不变**（迁移前后 40 组合成 + 2910 个快照真实
as-of 点对拍，钉测 ``tests/test_holding_price_volume.py``）。technical_monitor 只留读数与拼装（趋势 / 箱体 / BBI /
知行 / KDJ / MACD 展示），``analyze`` 的 ``price_volume`` 段由本模块产出。

迁入理由（2026-11-30 架构 review）：判定驱动 ``holdings/b1_holding_state`` 的持仓信号（P1 放量中大阴、P2 两根中大阳、
P3 缩量小阴 / 反转 K 候选），却放在择时包里，版本靠 ``factor_versions.EXTRA_TRACKED`` 单独登记；迁到因子层后按
注册表因子统一跟踪版本（沿用 technical_monitor v7 的谱系）。

消费方：``technical_monitor.analyze`` → ``batch_holding_technical`` → ``b1_holding_state``（持仓状态机）。

## status 定档理由（candidate）

- ``live_use=gate`` / ``stage=release`` 是事实：输出驱动持仓状态机的减仓 / 止盈 / 观察信号（持仓侧门槛，不进选股技术分）。
- 阈值（小阴 −2%~0、实体 ≤2%、缩量 ≤0.8、放量 ≥1.5、中大阳 = 半个涨跌停）是规则文档的首版启发式，未回测 ⇒ 不能标 active。
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from custos.core.b1_thresholds import (  # noqa: E402
    REVERSAL_AMPLITUDE_PCT,
    REVERSAL_CHANGE_MAX_PCT,
    REVERSAL_CHANGE_MIN_PCT,
    REVERSAL_VOL_RATIO_MAX,
    VOL_PCTILE_MAX,
    VOL_RATIO_MAX,
    change_in_range,
)
from custos.core.indicators import (  # noqa: E402
    _infer_price_limit,
    amplitude_pct as amplitude_pct_of,
    bbi_series,
    body_pct as _body_pct,
    is_big_bear,
    pct_change,
)

FACTOR: dict[str, Any] = {
    "id": "holding_price_volume",
    "name": "持仓量价判定（放量中大阴 / 缩量小阴 / 两根中大阳 / 反转K候选）",
    "kind": "state",
    "status": "candidate",
    "evidence": "",
    "note": "v0.675 自 technical_monitor 迁入（判定逐位不变）；驱动 b1_holding_state 持仓信号，阈值为规则文档首版启发式",
    "min_bars": 20,
    "live_use": "gate",
    "stage": "release",
}


def _pv_snapshot(x: pd.DataFrame) -> dict[str, Any]:
    """最新两根 K 线的量价快照（price_volume_state 的输入段）。"""
    current = x.iloc[-1]
    previous = x.iloc[-2]
    close = float(current["close"])
    previous_close = float(previous["close"])
    open_ = float(current["open"])
    high = float(current["high"])
    low = float(current["low"])
    volume = float(current["volume"])
    volume_ma5 = float(x["volume"].iloc[-6:-1].mean())
    volume_ma20 = (
        float(x["volume"].iloc[-21:-1].mean())
        if len(x) >= 21
        else float(x["volume"].iloc[:-1].tail(20).mean())
    )
    # 2026-08-11（#56 保留项①，owner 拍板）：判定精度统一 round-2 ——
    # 下游小阴/大阴/反转K 判定的区间归属在 ±0.005 尾差带内有方向变化
    # （raw −2.0000000001 原在 [-2,0) 外，round-2 后 −2.0 在内），这是整改目的。
    change_pct = pct_change(close, previous_close, digits=2)
    # ⚠️ 口径 2026-08-10 由 `(high/low - 1)` 改为 **`(high-low)/前收`**（owner 拍板）。
    #    前者分母是**当日最低价**，与治理文档明文（01_swing_rules §反转K）及另两处
    #    live 实现都不一致 ⇒ 同一支票在选股链与持仓链可能得出相反的反转K 结论。
    #    实测约 2% 的日 K 在 7% 门槛上因此翻转，且方向是缩量回踩形态时本式更严。
    amplitude_pct = amplitude_pct_of(high, low, previous_close)
    body_pct = _body_pct(open_, close) if open_ else None  # v0.621 实体幅度唯一写法
    volume_ratio_5 = volume / volume_ma5 if volume_ma5 else None
    volume_ratio_20 = volume / volume_ma20 if volume_ma20 else None
    volume_rank20 = float((x["volume"].tail(20) <= volume).sum()) / 20
    return {
        "date": pd.Timestamp(current["date"]).strftime("%Y-%m-%d"),
        "close": close,
        "previous_close": previous_close,
        "open": open_,
        "change_pct": change_pct,
        "amplitude_pct": amplitude_pct,
        "body_pct": body_pct,
        "volume_ratio_5": volume_ratio_5,
        "volume_ratio_20": volume_ratio_20,
        "volume_rank20": volume_rank20,
    }


def _bull_metrics(x: pd.DataFrame, i: int) -> dict[str, Any]:
    row = x.iloc[i]
    prev_close = float(x.iloc[i - 1]["close"])
    day_change = pct_change(float(row["close"]), prev_close, digits=2) or 0
    body = (
        (float(row["close"]) / float(row["open"]) - 1) * 100
        if float(row["open"])
        else 0
    )
    return {
        "bull": float(row["close"]) > float(row["open"]),
        "change_pct": day_change,  # 已是 round-2（2026-08-11 口径统一）
        "body_pct": round(body, 4),
    }


def _pv_bear_flags(snap: dict[str, Any]) -> dict[str, Any]:
    """阴线类判定段：小阴/缩量小阴/大阴/放巨量阴。"""
    close = snap["close"]
    open_ = snap["open"]
    change_pct = snap["change_pct"]
    body_pct = snap["body_pct"]
    volume_ratio_5 = snap["volume_ratio_5"]
    small_bear = (
        close < open_
        and change_pct is not None
        and -2 <= change_pct < 0
        and body_pct is not None
        and body_pct <= 2
    )
    shrink_small_bear = bool(
        small_bear and volume_ratio_5 is not None and volume_ratio_5 <= 0.8
    )
    large_bear = is_big_bear(
        open_, close, snap["previous_close"]
    )  # v0.618 大阴线唯一判定
    heavy_large_bear = bool(
        large_bear and volume_ratio_5 is not None and volume_ratio_5 >= 1.5
    )
    return {
        "shrink_small_bear": shrink_small_bear,
        "large_bear": large_bear,
        "heavy_large_bear": heavy_large_bear,
    }


def _pv_shrink_reversal_flags(snap: dict[str, Any]) -> dict[str, Any]:
    """极端缩量与反转K候选判定段（阈值一律取 `b1_thresholds`，运行时读取）。"""
    volume_ratio_5 = snap["volume_ratio_5"]
    volume_rank20 = snap["volume_rank20"]
    change_pct = snap["change_pct"]
    amplitude_pct = snap["amplitude_pct"]
    # `volume_rank20` 是 0~1 的比例，`VOL_PCTILE_MAX` 的单位是 %（10.0）—— 故 /100。
    extreme_shrink = bool(
        volume_ratio_5 is not None
        and volume_ratio_5 <= VOL_RATIO_MAX
        and volume_rank20 <= VOL_PCTILE_MAX / 100
    )
    # ⚠️ 阈值来自 `b1_thresholds`（L0 单一来源）—— 原先硬编码 `-2 <= change_pct <= 2`
    #    与 `amplitude_pct <= 7`，于是 `B1_REVK_*` 只对选股链生效、持仓链无视配置。
    # v0.666：与选股链同口径——反转 K 的缩量门 = 通达信量比 ≤ REVERSAL_VOL_RATIO_MAX，不看 20 日量分位（🔄 原 extreme_shrink）
    reversal_k_candidate = bool(
        volume_ratio_5 is not None
        and volume_ratio_5 <= REVERSAL_VOL_RATIO_MAX
        and change_in_range(change_pct)
        and amplitude_pct is not None
        and amplitude_pct <= REVERSAL_AMPLITUDE_PCT
    )
    return {
        "extreme_shrink": extreme_shrink,
        "reversal_k_candidate": reversal_k_candidate,
    }


def _pv_two_medium_large_bull(
    df: pd.DataFrame,
    x: pd.DataFrame,
    code: str,
    close: float,
    latest_bulls: list[dict[str, Any]],
) -> dict[str, Any]:
    """BBI上方连续两根中大阳线判断 (B1第五层止盈)。"""
    price_limit = _infer_price_limit(code, df)
    medium_large_threshold = price_limit / 2  # 半个涨停幅度
    bbi_val = bbi_series(df["close"])
    bbi_latest = float(bbi_val.iloc[-1]) if bbi_val.notna().any() else None
    bbi_prev = (
        float(bbi_val.iloc[-2])
        if len(bbi_val) >= 2 and bbi_val.notna().iloc[-2]
        else None
    )
    close_prev = float(x["close"].iloc[-2])
    above_bbi_now = bbi_latest is not None and close >= bbi_latest
    above_bbi_prev = bbi_prev is not None and close_prev >= bbi_prev
    two_medium_large_bull = None
    two_medium_large_bull_reason = None
    if bbi_latest is not None and bbi_prev is not None:
        bull_today = latest_bulls[-1]
        bull_prev = latest_bulls[-2]
        today_qualifies = bull_today["bull"] and (
            bull_today["change_pct"] >= medium_large_threshold
            or bull_today["body_pct"] >= medium_large_threshold
        )
        prev_qualifies = bull_prev["bull"] and (
            bull_prev["change_pct"] >= medium_large_threshold
            or bull_prev["body_pct"] >= medium_large_threshold
        )
        two_medium_large_bull = bool(
            above_bbi_now and above_bbi_prev and today_qualifies and prev_qualifies
        )
        two_medium_large_bull_reason = (
            f"涨跌幅限制={price_limit}%，中大阳门槛={medium_large_threshold}%；"
            f"T-1阳={bull_prev['bull']}/涨幅{bull_prev['change_pct']}%/实体{bull_prev['body_pct']}%，"
            f"T阳={bull_today['bull']}/涨幅{bull_today['change_pct']}%/实体{bull_today['body_pct']}%；"
            f"BBI上方T-1={above_bbi_prev},T={above_bbi_now}"
        )
    else:
        two_medium_large_bull_reason = "BBI数据不足，无法判断连续中大阳"
    return {
        "two_medium_large_bull": two_medium_large_bull,
        "two_medium_large_bull_reason": two_medium_large_bull_reason,
        "price_limit": price_limit,
        "medium_large_threshold": medium_large_threshold,
    }


def _pv_thresholds_block() -> dict[str, Any]:
    return {
        "medium_large_bull_rule": "单日涨幅或阳线实体幅度达到当日涨跌幅限制的一半",
        "small_bear_change_pct": [-2.0, 0.0],
        "shrink_volume_ratio_5_max": 0.8,
        "heavy_volume_ratio_5_min": 1.5,
        # ⚠️ 上报**实际生效值**而非字面量 —— 原先写死 [-2.0, 2.0]，
        #    环境变量一改它就在谎报自己的阈值。
        "reversal_volume_ratio_5_max": REVERSAL_VOL_RATIO_MAX,  # v0.666 通达信量比；不再看 20 日量分位
        "extreme_shrink_volume_ratio_5_max": VOL_RATIO_MAX,
        "extreme_shrink_volume_rank20_pct_max": VOL_PCTILE_MAX,
        "reversal_close_change_pct": [
            REVERSAL_CHANGE_MIN_PCT,
            REVERSAL_CHANGE_MAX_PCT,
        ],
        "reversal_amplitude_pct_max": REVERSAL_AMPLITUDE_PCT,
    }


def price_volume_state(df: pd.DataFrame, code: str = "") -> dict[str, Any]:
    """Compute deterministic B1 holding signals from completed daily bars."""
    if len(df) < 20:
        return {"available": False, "reason": "少于20根K线"}
    x = df.reset_index(drop=True)
    snap = _pv_snapshot(x)
    latest_bulls = [_bull_metrics(x, -2), _bull_metrics(x, -1)]
    bears = _pv_bear_flags(snap)
    shrinks = _pv_shrink_reversal_flags(snap)
    bbi_part = _pv_two_medium_large_bull(df, x, code, snap["close"], latest_bulls)
    change_pct = snap["change_pct"]
    amplitude_pct = snap["amplitude_pct"]
    body_pct = snap["body_pct"]
    volume_ratio_5 = snap["volume_ratio_5"]
    volume_ratio_20 = snap["volume_ratio_20"]
    return {
        "available": True,
        "date": snap["date"],
        "change_pct": round(change_pct, 4) if change_pct is not None else None,
        "amplitude_pct": round(amplitude_pct, 4) if amplitude_pct is not None else None,
        "body_pct": round(body_pct, 4) if body_pct is not None else None,
        "volume_ratio_5": round(volume_ratio_5, 4)
        if volume_ratio_5 is not None
        else None,
        "volume_ratio_20": round(volume_ratio_20, 4)
        if volume_ratio_20 is not None
        else None,
        "volume_rank20_pct": round(snap["volume_rank20"] * 100, 4),
        "close_raised": bool(snap["close"] > snap["previous_close"]),
        "shrink_small_bear": bears["shrink_small_bear"],
        "large_bear": bears["large_bear"],
        "heavy_large_bear": bears["heavy_large_bear"],
        "last_two_bull_metrics": latest_bulls,
        "two_medium_large_bull": bbi_part["two_medium_large_bull"],
        "two_medium_large_bull_reason": bbi_part["two_medium_large_bull_reason"]
        or "未计算",
        "price_limit": bbi_part["price_limit"],
        "medium_large_bull_threshold": round(bbi_part["medium_large_threshold"], 2),
        "extreme_shrink": shrinks["extreme_shrink"],
        "reversal_k_candidate_without_j": shrinks["reversal_k_candidate"],
        "thresholds": _pv_thresholds_block(),
    }


def detect(df=None, code: str = "", *, ctx: dict | None = None) -> dict | None:
    """规范入口：``price_volume_state(df, code)``；df 缺省 ⇒ None。"""
    if df is None:
        return None
    return price_volume_state(df, code)
