# -*- coding: utf-8 -*-
"""持仓 / 主题技术面（日线前复权，经 local_tdx_data.get_ohlcv_table）。

产出：
- price_volume：量价判定（放量中大阴、缩量小阴、两根中大阳、反转 K 候选），驱动 b1_holding_state 信号
- trend：走势三态（b1_structure.check_swing_state）+ 均线展示（v0.623 起只作展示）
- box_20d / box_60d：分位箱体（展示）
- KDJ / MACD 日周月
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd


# 2026-08-07 架构审查：以下 7 个纯指标函数已下移到 `indicators`（底层）——
# 它们此前定义在本模块，却被 factors/（底层）与 screening/ 跨层调用，
# 构成「底层依赖决策层」的分层反转。本模块自己也用它们，故导入回来。
from custos.core.indicators import (
    resample,
    kdj,
    macd,
    bbi_state,
    zhixing_state,
    ma as _ma,
    pct_change,
)
from custos.core.indicators import ema  # noqa: E402  包 API 面：market_timing/__init__ re-export

__all__ = [
    "ema",
    "split_code",
]  # re-export 声明（pylint 依此识别非残留），无 star-import 故不影响其他名字

from custos.core.paths import MARKET_DIR  # noqa: E402
from custos.core.factors.b1_structure import (  # noqa: E402  v0.589：走势 / N 结构唯一实现
    check_swing_state,
    macd_platform_points,  # noqa: F401  包 API re-export（研究 / 测试用）
    platform_window,  # noqa: F401  包 API re-export（研究 / 测试用）
)

_TREND_SHORT = {"震荡上涨": "上涨", "震荡下跌": "下跌", "横盘震荡": "横盘震荡"}
from custos.core.code_utils import norm_code, split_code  # noqa: E402  split_code: 包 API re-export
from custos.core.paths import write_json  # noqa: E402  v0.625 写 JSON 唯一写法
from custos.core.factors.holding_price_volume import (  # noqa: E402  v0.675 持仓量价判定迁入因子层（TODO #136）
    price_volume_state,
)

OUT_DIR = MARKET_DIR

# --- 大形态检测参数（v0.485 提为模块常量，行为逐位不变；TODO #121 定义校准 P0H 档：驱动 live 持仓 P0/P1） ---
# 🔄 v0.619 持仓 N 结构停用（owner 2026-11-30「持仓只看 BBI / 均线」），analyze 不再输出 n_structure / descending_n_structure；N_PIVOT_* v0.589 已停用
BOX_UPPER_Q = 0.85  # 箱体上沿 = 窗口最高价分位
BOX_LOWER_Q = 0.15  # 箱体下沿 = 窗口最低价分位
BOX_SHORT = 20  # 短箱体窗口（持仓「跌破 20 日箱体」）
BOX_LONG = 60  # 长箱体窗口
TREND_MA_FAST = 25  # 趋势快线
TREND_MA_SLOW = 60  # 趋势慢线
TREND_MA_LONG1 = 144  # 展示：长期均线 1
TREND_MA_LONG2 = 240  # 展示：长期均线 2
TREND_FAST_SLOPE_BARS = 5  # 快线斜率回看根数（展示）
TREND_SLOW_SLOPE_BARS = 10  # 慢线斜率回看根数（展示）
TREND_LONG_SLOPE_BARS = 20  # 长线斜率回看根数（展示）
TREND_MIN_BARS = 60  # 趋势判定最少 K 线数


#: v0.486（owner 2026-11-03「需要全部前复权」）：读全历史前复权日线
QFQ_LOAD_BARS = 100000


def read_vipdoc(tdx_code: str) -> pd.DataFrame:
    """持仓 / 主题技术面的日线入口：**前复权**（v0.486 起；此前直读 vipdoc 原始价）。

    走 ``local_tdx_data.get_ohlcv_table(adjust="qfq")``——与选股链、研究链同一复权口径。原始价下除权缺口
    会造出假的「跌破 N 结构低点 / 跌破箱体」（快照实测 N 结构判定 2.0%、趋势 / 20 日箱体 2.9% 与前复权不同），
    误触发持仓 P0。指数（880xxx / 999999）无权息，数据层原样返回。复权失败（``attrs["adjust"]=="none"``）
    时如实 WARN 并照常返回（与选股链同一降级口径，数据层另有失败计数）。
    """
    try:
        from custos.datasource.local_tdx.local_tdx_data import (  # noqa: PLC0415
            get_ohlcv_table,
        )

        df = get_ohlcv_table(tdx_code, count=QFQ_LOAD_BARS)
    except Exception as exc:  # noqa: BLE001 — 外部契约不变：失败返回空 DF（消费方按 no kline data 处理）
        print(
            f"[WARN] read_vipdoc({tdx_code}) 前复权读取失败，返回空表: {exc}",
            file=sys.stderr,
        )
        return pd.DataFrame()
    if df is None or df.empty:
        return pd.DataFrame()
    if df.attrs.get("adjust") == "none":
        print(
            f"[WARN] read_vipdoc({tdx_code}) 前复权失败，退回未复权价（结构 / 箱体判定可能被除权缺口误触发）",
            file=sys.stderr,
        )
    return df.sort_values("date").reset_index(drop=True)


def box(df: pd.DataFrame, n: int) -> dict[str, Any]:
    if len(df) < min(n, 10):
        return {"available": False}
    x = df.tail(n)
    upper = float(x["high"].quantile(BOX_UPPER_Q))
    lower = float(x["low"].quantile(BOX_LOWER_Q))
    mid = (upper + lower) / 2
    close = float(df["close"].iloc[-1])
    width = upper / lower - 1 if lower else None
    if close >= upper:
        pos = "上沿/突破区"
    elif close <= lower:
        pos = "下沿/破位区"
    elif close >= mid:
        pos = "箱体上半区"
    else:
        pos = "箱体下半区"
    return {
        "available": True,
        "period": n,
        "upper": round(upper, 4),
        "lower": round(lower, 4),
        "mid": round(mid, 4),
        "width_pct": round(width * 100, 4) if width is not None else None,
        "position": pos,
    }


def slope(vals: pd.Series, n: int) -> float | None:
    if len(vals) < n + 1:
        return None
    prev = float(vals.iloc[-n - 1])
    now = float(vals.iloc[-1])
    return pct_change(
        now, prev, digits=None
    )  # v0.621 涨跌幅唯一写法（prev == 0 ⇒ None）


def _trend_metrics(df: pd.DataFrame) -> dict[str, Any]:
    """均线值 / 斜率（展示用；v0.589 起趋势三态不再由均线判定）。"""
    close = df["close"]
    ma25 = _ma(close, TREND_MA_FAST)
    ma60 = _ma(close, TREND_MA_SLOW)
    ma144 = _ma(close, TREND_MA_LONG1)
    ma240 = _ma(close, TREND_MA_LONG2)
    return {
        "c": float(close.iloc[-1]),
        "ma25v": float(ma25.iloc[-1]),
        "ma60v": float(ma60.iloc[-1]),
        "ma144v": float(ma144.iloc[-1]) if pd.notna(ma144.iloc[-1]) else None,
        "ma240v": float(ma240.iloc[-1]) if pd.notna(ma240.iloc[-1]) else None,
        "ma25_slope": slope(ma25.dropna(), TREND_FAST_SLOPE_BARS),
        "ma60_slope": slope(ma60.dropna(), TREND_SLOW_SLOPE_BARS),
        "ma144_slope": slope(ma144.dropna(), TREND_LONG_SLOPE_BARS),
        "ma240_slope": slope(ma240.dropna(), TREND_LONG_SLOPE_BARS),
    }


def trend_state(df: pd.DataFrame) -> dict[str, Any]:
    """趋势三态（v0.589 起由 MACD 平台 N 结构推出；v0.604 起取近 120 根全部平台点、按最高顶 / 最低底切两段，唯一实现 = b1_structure.check_swing_state，owner 2026-11-25）：
    state ∈ 上涨 / 下跌 / 横盘震荡（当前态）/ 数据不足；swing_state = 含「X 转 Y」的全称。均线值只作展示。
    v0.609 短末段例外：切点后不足 4 点、但最后一个点是窗口最低 L / 最高 H ⇒ 后段算下跌 / 上涨。
    🔄 v0.585 前的「均线斜率 + 20 日高低点」三态判定停用。"""
    sw = check_swing_state(df)
    if len(df) < TREND_MIN_BARS or not sw.get("available"):
        return {
            "state": "数据不足",
            "reason": f"少于{TREND_MIN_BARS}根K线"
            if len(df) < TREND_MIN_BARS
            else "近 120 根 MACD 平台点不足 4 个",
            "swing_state": None,
        }
    m = _trend_metrics(df)
    c = m["c"]
    ma25v, ma60v = m["ma25v"], m["ma60v"]
    ma144v, ma240v = m["ma144v"], m["ma240v"]
    return {
        "state": _TREND_SHORT[sw["now"]],
        "swing_state": sw["state"],
        "turn_bars_ago": sw.get("turn_bars_ago"),
        "basis": "macd_platform",
        "close": round(c, 4),
        "ma25": round(ma25v, 4),
        "ma60": round(ma60v, 4),
        "ma144": round(ma144v, 4) if ma144v is not None else None,
        "ma240": round(ma240v, 4) if ma240v is not None else None,
        "above_ma25": c > ma25v,
        "above_ma60": c > ma60v,
        "above_ma144": c > ma144v if ma144v is not None else None,
        "above_ma240": c > ma240v if ma240v is not None else None,
        "ma25_slope_5d_pct": round(m["ma25_slope"], 4)
        if m["ma25_slope"] is not None
        else None,
        "ma60_slope_10d_pct": round(m["ma60_slope"], 4)
        if m["ma60_slope"] is not None
        else None,
        "ma144_slope_20d_pct": round(m["ma144_slope"], 4)
        if m["ma144_slope"] is not None
        else None,
        "ma240_slope_20d_pct": round(m["ma240_slope"], 4)
        if m["ma240_slope"] is not None
        else None,
    }


def analyze(df: pd.DataFrame, code: str = "") -> dict[str, Any]:
    """全套技术面分析。

    ``code`` 必须传：v0.590 起涨跌停幅度只看代码前缀；不传会让 300/301/688/920
    等宽幅品种按默认 10% 判定，可能使 two_medium_large_bull 误触发 B1 第五层止盈。
    无代码时不再按近 20 日波动推断 ST 5%。
    """
    if df.empty:
        return {"available": False, "error": "no kline data"}
    weekly = resample(df, "W-FRI")
    monthly = resample(df, "ME")
    daily_trend = trend_state(df)
    return {
        "available": True,
        "latest_date": df["date"].iloc[-1].strftime("%Y-%m-%d"),
        "trend": daily_trend,
        "bbi": bbi_state(df),
        "zhixing": zhixing_state(df),
        "price_volume": price_volume_state(df, code),
        "box_20d": box(df, BOX_SHORT),
        "box_60d": box(df, BOX_LONG),
        "daily": {"kdj": kdj(df), "macd": macd(df)},
        "weekly": {"kdj": kdj(weekly), "macd": macd(weekly)},
        "monthly": {"kdj": kdj(monthly), "macd": macd(monthly)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--code", required=True, help="证券/板块代码，如 600150 或 880xxx.SH"
    )
    ap.add_argument("--name", default="")
    ap.add_argument("--date", default=pd.Timestamp.now().strftime("%Y-%m-%d"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    tcode = norm_code(args.code)
    result = {
        "code": tcode,
        "name": args.name,
        "analysis": analyze(read_vipdoc(tcode), tcode),
    }
    out = (
        Path(args.out)
        if args.out
        else OUT_DIR / f"{args.date}_technical_{tcode.replace('.', '_')}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, result)
    print(out)
    print(json.dumps(result, ensure_ascii=False, indent=2)[:4000])


if __name__ == "__main__":
    main()
