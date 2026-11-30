# -*- coding: utf-8 -*-
"""「主升始发点」因子（来源：微信文章的通达信公式，2026-08-04）。

原文核心逻辑：资金流入占比 + 超卖金叉 + 乖离率极度偏离 = 主升始发点。逐条识别源码后
发现它其实是**四个标准指标的组合**，其中两个我们已有、两个是新增::

    D5  = SMA(MAX(C-REF(C,1),0),7,1)/SMA(ABS(C-REF(C,1)),7,1)*100   → 标准 RSI(7)
    D11 = 3*SMA(RSV9,3,1) - 2*SMA(SMA(RSV9,3,1),3,1)                → **就是 KDJ 的 J 值**
    偏差 = ((H+L+C)/3 - MA(TP,14)) / (0.015*AVEDEV(TP,14))           → **标准 CCI(14)**
    主升 = D1/(D1+D2)，D1=15日高点抬升累计、D2=15日低点下降累计       → 基于高低点的趋势强度

已有：J 值（同口径）、J 拐头（s_reversal 的 j_turn_up）、RSI（rsi_state 新加）。
新增：**CCI(14)** 与 **资金流入占比**（基于高低点，与基于收盘的 RSI 互补）。

⚠️ **原文有两处矛盾，实现时都保留两种口径由回测判定**：

1. `D3 := CROSS(0.8, 主升)` —— 通达信 `CROSS(A,B)` 是 A 上穿 B，所以这是"常数 0.8 上穿
   主升线"＝**主升线跌破 0.8**；而文字说"上涨占比突破 80%…主力资金大规模流入"，那该写
   `CROSS(主升, 0.8)`。两者语义相反。从整体逻辑看源码更可信：其余三条（RSI7<20、
   CCI<-100、J拐头）都是**极度超卖**，那种状态下"占比刚从 80% 上方跌破"合理，而"突破
   80%"（强势）与极度超卖并存几乎不可能。故 ``cross_mode`` 参数化，默认 "below"（源码口径）。
2. 文章称"4 大核心条件"，源码只有 3 个（`选股:=风控 AND D3 AND D6 AND T1`）——
   第 4 条"突破前期关键压力位且成交量放大"**在源码里不存在**。此处不擅自补，
   需要时可叠加已有的 `platform_pullback`。

阈值全部沿用原文并**待回测**：占比 0.8、RSI7<20、CCI<-100、去重窗 20 日。
"""

from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd
from custos.core.indicators import cci, cross_down, cross_up, rsi  # noqa: E402  指标唯一实现

# 原先的 screening/market_timing 两项已于 2026-08-08 删除：本模块只依赖
# src 根与同目录（`from rsi_state import rsi`，扁平 import 惯例见 factors/__init__.py）。

from custos.core.indicators import j_series as _j_series  # noqa: E402


FACTOR: dict[str, Any] = {
    "id": "main_rally_factor",
    "name": "主升始发点（H4）",
    "kind": "pattern",
    "status": "untested",
    "evidence": "governance/research/R8_hypothesis_H3_H4_pending.md",
    "research_ref": ["R8"],  # TODO #73 谱系回填（与 evidence 同源）
    "note": "R8 H4：s3000×2年 两 CROSS 口径 0 触发；R27：s300 双窗探测 0 成交复证。"
    "v0.185 从 1800 标注层撤除（0 触发因子不提供信息），研究侧 gate 保留留证",
    "min_bars": 60,
    "live_use": "none",  # v0.185 起 live 不再引用（原 signal_labels MR 标注已撤）
    "stage": "debug",
}


# ---- 原文参数（待回测）----
FLOW_WIN = 15  # D1/D2 的统计窗（原文 15；文章说想更灵敏可改 10）
FLOW_THRESHOLD = 0.8  # 主升占比阈值（原文 0.8；想过滤弱势反弹可上调 0.85）
RSI_N = 7  # 原文 D5 用 7 日
RSI_OVERSOLD = 20.0  # 原文 REF(D5,1)<20（震荡市可放宽到 30）
CCI_N = 14  # 原文 AVEDEV/MA 都用 14
CCI_EXTREME = -100.0  # 原文 偏差<-100（想提高安全边际可下调到 -120）
MAIN_RALLY_MIN_BARS = 60  # 原文 BARSCOUNT(C)>60


def flow_ratio(df: pd.DataFrame, win: int = FLOW_WIN) -> pd.Series:
    """资金流入占比 = D1/(D1+D2)。

    D1 = win 日内**高点抬高**的累计幅度；D2 = win 日内**低点降低**的累计幅度。
    与基于收盘的 RSI 互补——它衡量的是区间（高低点）在往哪边移动。
    """
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    up = (high - high.shift(1)).clip(lower=0.0)  # IF(H>REF(H,1), H-REF(H,1), 0)
    dn = (low.shift(1) - low).clip(lower=0.0)  # IF(L>REF(L,1), 0, REF(L,1)-L)
    d1 = up.rolling(win).sum()
    d2 = dn.rolling(win).sum()
    tot = d1 + d2
    return d1 / tot.replace(0, np.nan)


def _flow_cross_state(
    fr: Any, i: int, cross_mode: str, flow_threshold: float
) -> dict[str, Any] | None:
    """① 资金流入占比穿越状态（``fr`` = flow_ratio 序列，看第 i 根）；占比不可用返回 None。"""
    cur_f = fr[i]
    prev_f = fr[i - 1] if i >= 1 else np.nan
    if cur_f != cur_f or prev_f != prev_f:
        return None
    cur_f, prev_f = float(cur_f), float(prev_f)
    cross_below = cross_down(
        fr, flow_threshold, i
    )  # 主升跌破（源码口径）；v0.622 下穿唯一写法
    cross_above = cross_up(
        fr, flow_threshold, i
    )  # 主升突破（文字口径）；v0.622 上穿唯一写法
    flow_ok = {
        "below": cross_below,
        "above": cross_above,
        "either": cross_below or cross_above,
    }.get(cross_mode, cross_below)
    return {
        "cur": cur_f,
        "prev": prev_f,
        "cross_below": cross_below,
        "cross_above": cross_above,
        "ok": flow_ok,
    }


def _rsi_oversold_state(r: Any, i: int, rsi_oversold: float) -> dict[str, Any] | None:
    """② 超卖区金叉：前一日 RSI7 < rsi_oversold 且今日上行；RSI 不可用返回 None。"""
    cur_r, prev_r = r[i], r[i - 1]
    if cur_r != cur_r or prev_r != prev_r:
        return None
    cur_r, prev_r = float(cur_r), float(prev_r)
    return {
        "cur": cur_r,
        "prev": prev_r,
        "ok": bool(prev_r < rsi_oversold and cur_r > prev_r),
    }


def _t1_state(cc: Any, j: Any, i: int, cci_extreme: float) -> dict[str, Any] | None:
    """③ CCI 极度偏离 + 上行；J 拐头向上（原文 T1 的核心两项）；CCI 不可用返回 None。"""
    cur_c, prev_c = cc[i], cc[i - 1]
    if cur_c != cur_c or prev_c != prev_c:
        return None
    cur_c, prev_c = float(cur_c), float(prev_c)
    cci_ok = bool(cur_c < cci_extreme and cur_c > prev_c)
    j0, j1, j2 = j[i], j[i - 1], j[i - 2] if i + 1 >= 3 else np.nan
    j_turn = bool(j0 == j0 and j1 == j1 and j2 == j2 and j0 > j1 and j1 < j2)
    return {
        "cur": cur_c,
        "prev": prev_c,
        "cci_ok": cci_ok,
        "j0": j0,
        "j_turn": j_turn,
        "ok": bool(cci_ok and j_turn),
    }


def main_rally_series(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """三条件所需序列一次算（v0.505）：flow_ratio / RSI7 / CCI14 / J，全部第 0 根起算的
    rolling / EWM 递归 ⇒ 全序列第 i 点与 ``df.iloc[:i+1]`` 末点是同一串浮点运算（前缀不变）。"""
    return {
        "fr": flow_ratio(df, FLOW_WIN).to_numpy(),
        "rsi": rsi(df["close"], RSI_N).to_numpy(),
        "cci": cci(df, CCI_N).to_numpy(),
        "j": _j_series(df).to_numpy(),
    }


def _main_rally_report(
    cross_mode: str,
    flow: dict[str, Any],
    rsi_st: dict[str, Any],
    t1: dict[str, Any],
) -> dict[str, Any]:
    """汇总三条件为可用报告（字段与键序同原内联实现）。"""
    hit = bool(flow["ok"] and rsi_st["ok"] and t1["ok"])
    j0 = t1["j0"]
    return {
        "available": True,
        "hit": hit,
        "cross_mode": cross_mode,
        "flow_ratio": round(flow["cur"], 4),
        "flow_ratio_prev": round(flow["prev"], 4),
        "flow_cross_below": flow["cross_below"],
        "flow_cross_above": flow["cross_above"],
        "flow_ok": flow["ok"],
        "rsi7": round(rsi_st["cur"], 2),
        "rsi7_prev": round(rsi_st["prev"], 2),
        "rsi_ok": rsi_st["ok"],
        "cci": round(t1["cur"], 2),
        "cci_prev": round(t1["prev"], 2),
        "cci_ok": t1["cci_ok"],
        "j": round(float(j0), 2) if j0 == j0 else None,
        "j_turn_up": t1["j_turn"],
        "t1_ok": t1["ok"],
        "conditions_met": int(flow["ok"]) + int(rsi_st["ok"]) + int(t1["ok"]),
    }


def detect_main_rally_start(
    df: pd.DataFrame,
    code: str = "",
    cross_mode: str = "below",
    flow_threshold: float = FLOW_THRESHOLD,
    rsi_oversold: float = RSI_OVERSOLD,
    cci_extreme: float = CCI_EXTREME,
    _arr: dict[str, np.ndarray] | None = None,
) -> dict[str, Any]:
    """「主升始发点」三条件（原文源码口径）。绝不 raise。

    ``_arr``（v0.505 研究提速通道，同 QN 因子 ``_arr``）：``main_rally_series(全序列 df)`` 的预计算包；
    给出时只读 ``len(df)`` 定位 i = len(df)−1，判定逻辑与逐前缀重算逐位一致（同一组 ``_*_state`` 函数）。

    ``cross_mode``：
      - ``"below"``（默认，**源码口径**）：主升占比**跌破** flow_threshold（CROSS(0.8,主升)）
      - ``"above"``（**文字口径**）：主升占比**突破** flow_threshold（CROSS(主升,0.8)）
      - ``"either"``：任一方向穿越
    两种都实现是因为原文源码与文字描述相反（见模块 docstring），必须由回测判定。
    """
    try:
        n = len(df) if df is not None else 0
        if n < MAIN_RALLY_MIN_BARS:
            return {
                "available": False,
                "hit": False,
                "reason": f"少于{MAIN_RALLY_MIN_BARS}根K线（原文 BARSCOUNT>60）",
            }
        ser = _arr if _arr is not None else main_rally_series(df)
        return _main_rally_at(
            ser, n - 1, cross_mode, flow_threshold, rsi_oversold, cci_extreme
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "hit": False,
            "error": f"{type(exc).__name__}:{str(exc)[:80]}",
        }


def _main_rally_at(
    ser: dict[str, Any],
    i: int,
    cross_mode: str,
    flow_threshold: float,
    rsi_oversold: float,
    cci_extreme: float,
) -> dict[str, Any]:
    """第 i 根的三条件判定（单一逻辑：逐前缀与预计算两路共用）。"""
    # ① 资金流入占比穿越
    flow = _flow_cross_state(ser["fr"], i, cross_mode, flow_threshold)
    if flow is None:
        return {"available": False, "hit": False, "reason": "flow_ratio 不可用"}
    # ② 超卖区金叉：前一日 RSI7 < 20 且今日上行
    rsi_st = _rsi_oversold_state(ser["rsi"], i, rsi_oversold)
    if rsi_st is None:
        return {"available": False, "hit": False, "reason": "RSI 不可用"}
    # ③ CCI 极度偏离 + 上行；J 拐头向上（原文 T1 的核心两项）
    t1 = _t1_state(ser["cci"], ser["j"], i, cci_extreme)
    if t1 is None:
        return {"available": False, "hit": False, "reason": "CCI 不可用"}
    return _main_rally_report(cross_mode, flow, rsi_st, t1)


def main_rally_score(
    df: pd.DataFrame, code: str = "", cross_mode: str = "below"
) -> dict[str, Any]:
    """三条件命中数 ×33.3（0-100），仅用于回测排序。原文没给权重，故等权。"""
    r = detect_main_rally_start(df, code, cross_mode=cross_mode)
    if not r.get("available"):
        return {"available": False, "score": None, "reason": r.get("reason")}
    return {
        "available": True,
        "score": round(r["conditions_met"] * 100.0 / 3.0, 1),
        "hit": r["hit"],
        "detail": r,
    }


# v0.226（TODO #76③ / TODO #67 裸槽取舍）：同上，detect_xxx 命名形态即规范名
# （main_rally_score 是研究侧打分变体，保留原名直调，不做槽）。
detect = detect_main_rally_start
