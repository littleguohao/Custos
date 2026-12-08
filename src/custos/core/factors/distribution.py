# -*- coding: utf-8 -*-
"""主力出货五方式（顶部派发形态），用于清仓与选股规避

2026-08-06 从 `screening/enrich_candidates.py` 抽出（**零行为变化**，逐字搬）。
抽出的动因：因子实现必须**全项目唯一一份**，其他模块通过调用访问 ——
内联在 1723 行的选股链主流程里，既无法单独回测，也无法防止别处再写一份。

2026-08-13（25chuhuo 讲义覆盖度缺口，owner 批准）补全三项：
①/② 次日确认豁免层（`confirm_distribution`：pending/confirmed/revoked，
不换庄假出货不计真派发；不改既有命中语义）、③ 阶梯跌破补全（平量阴计数 +
DKS 黄线跌破；🔄 v0.652 起 ③ 改为 ``check_stairstep_top``）、顶部大风车（`detect_top_windmill`，高位+长上影/宽幅+次日
不反包确认，自带 T+1 状态机）。
"""

from __future__ import annotations

from typing import Any, Optional
from custos.core.factors._util import ohlcv_arrays as _ohlcv_arrays


from custos.core.indicators import (
    vol_ratio,
    _infer_price_limit,
    candle_body,
    candle_side,
    upper_shadow,
    qsx_series,
    dks_series,
)  # noqa: E402

FACTOR: dict[str, Any] = {
    "id": "distribution",
    "name": "主力出货五方式（顶部派发形态），用于清仓与选股规避",
    "kind": "pattern",
    "status": "active",
    "evidence": "governance/research/R2_selection_price_volume.md",
    "research_ref": ["R2"],  # TODO #73 谱系回填（与 evidence 同源）
    "free_params": 25,  # TODO #74：DIST_* 阈值/窗口（v0.652 ③ v2 +6；v0.658 ⑤⑥ v2 +5、删大风车旧 3 个）
    # ——active 多参数 ⇒ 须 research_ref（上方 #73 回填的 R2 满足规则）
    "note": "主力出货五方式（顶部派发形态），用于清仓与选股规避；2026-08-13 补全：次日确认豁免层（confirm_distribution）+ ③平量阴/DKS 跌破 + 顶部大风车（25chuhuo 覆盖度缺口）",
    "min_bars": 1,
    "live_use": "gate",
    "stage": "release",
}

DIST_RECENT = 5  # 待回测：顶部大风车观察最近N根（🔄 v0.652 起 ③ 不再用）
DIST_HUGE_VOL_WIN = 20  # 可用性检查的近 20 日均量窗口（🔄 v0.658 起大风车不再用）
DIST_STAIR_MIN_BARS = 3  # 待回测：阶梯放量阴线最少连续根数
DIST_STAIR_BREAK_VR = 1.2  # 待回测：放量跌破QSX的量比下限
# ③ v2（owner 2026-12-03「120 根 K 线都看，找到顶部附近有特征的才行」；两份图集 30 张有对错全对，v0.652 上 live）
DIST_STAIR_LOOKBACK = 120  # 在近 120 根（= 图集根数）里找顶部（最高收盘）
DIST_STAIR_TOP_NEAR = 5  # 连阴段第一根距顶部 ≤5 根（顶部那根本身是阴线也算）
DIST_STAIR_BREAK_AFTER = 2  # 跌破趋势线那根在连阴段内或其后 ≤2 根
DIST_STAIR_BULL_N = 3  # 「跟阳线比」——取连阴段之前最近 3 根阳线（往回最多 40 根找）
DIST_STAIR_VS_BULL = 0.9  # 连阴段均量 ≥ 那 3 根阳线均量 × 0.9（owner 2026-12-03 #14「量放的不大，跟阳线比」、#5「没有明显放量」；已标对的最低 0.98、错的 0.77 / 0.85）
DIST_STAIR_PEAK_WIN = 20  # 顶部须高于它前面 20 根的收盘（含图左边界之外）——图一开始就在跌的，左边界那根不是顶部
DIST_TOP_WINDOW = 10  # ⑤ 顶部区间根数
DIST_DOUBLE_TOP_WIN = 60  # 待回测：双头只看近 60 根内的 MACD 平台顶（v0.594 起替代 DIST_TOP_WINDOW×2 的 20 根分型窗）
DIST_DOUBLE_TOP_TOL = 3.0  # 待回测：双头两顶相近容差%
DIST_MIN_VOL_MA20_FRAC = 0.05  # 待回测：vol_ma20 低于全序列均量×此比例时视为近零（派发检测器 available=False）

# ---- 25chuhuo 讲义覆盖度缺口补全（2026-08-13，owner 批准）----
# 依据：中国中铁 14.12.22（无加速段的放量=试盘非顶）、15.6.8（天量长阴后次日
# 反包涨停=换庄）；01_swing_rules §七.2 的 T+1 收盘后判定条款（文档早有、
# 代码未实现，顺势落进代码）。①/② 的既有命中语义**不动**——豁免在
# confirm_distribution 一层表达（状态机：pending/confirmed/revoked），
# ③ 的口径补全（平量阴计数 + DKS 跌破）是直接放宽命中条件。
DIST_WINDMILL_TOP_FRAC = (
    0.93  # v0.62（owner 定向，2026-08-15）：0.98 -> 0.93。高位=近60根最高×此值
)
# --北方铜业 000737@2026-08-10 的天量双长影大风车出现在**次高位**（信号 K 最高
#   15.54 顶后反弹到 94.07%），0.98 只认「贴着最高点」，把次高位大风车全部漏掉。
# v0.62（owner 定向，2026-08-15）新增天量腿：大风车=高位+长影/宽幅+**天量**
# （owner：「长上影和长下影的历史天量大风车」--讲义口径里量能是形态组成部分，
# 主力对倒出货的量能证据）。北方铜业 08-10 实测 1.565×MA20。

# ⑤ / ⑥ v2（owner 2026-12-07，`dist_more__mining_v2` / `dist_more_v2__mining_v1~v2` 标注；v0.658 上 live）。
# 🔄 删 DIST_WINDMILL_SHADOW_BODY（长上影 ≥ 实体）/ DIST_WINDMILL_RANGE_PCT（振幅 ≥7%）/ DIST_WINDMILL_VOL_RATIO（20 根中位量 ×1.5）
DIST5_PREV_WIN = 10  # ⑤：「跟前面的阳量比」——顶部 10 根之前的 10 根里的阳线
DIST5_VS_PREV_BULL = 1.0  # ⑤：顶部 10 根阴线均量 ≥ 之前 10 根阳线均量 × 1.0（#9「前面的阳量远大于阴」0.54；判对的 1.08 / 5.42）
DIST6_VOL_MAX60 = 0.9  # ⑥：大风车 K 量 ≥ 前 60 根最大量 × 0.9（owner「天量跟近 60 根最大量比」；v0.657 由 0.8 改：#16「量也不够」0.81，判对的 0.95~1.18）
DIST6_SHADOW_MIN_PCT = 2.0  # ⑥（v0.657）：上影、下影各 ≥ 前收 2%（#15「没有下影线」下影 1.5%、#16「上影线不够」0.5%；判对的最短 2.1%）
DIST6_SHADOW_BODY = 0.5  # ⑥（v0.657）：上影、下影各 ≥ 实体 × 0.5（防大实体 K；#14 1-21「像是」上影 0.92 倍实体）


# ============================================================================
# 逐腿检测器（2026-08-18 从 detect_distribution 内联体抽纯函数，零行为变化；
# hit/detail 的键与取值逐字保留原逻辑，主函数只剩「逐腿检测 → 汇总 → 组装」）
# ============================================================================


def _vol_ratio5(vol, t: int) -> float | None:
    """量比 = t 日量 / 前 5 日均量（v0.595 起委托 indicators.vol_ratio 唯一实现）。"""
    return vol_ratio(vol, t)


def _stair_vol_bear(close, open_, vol, k: int) -> bool:
    """③ 的「放量阴」：顶部口径阴线，且量比前一根大（阶梯放大）或 ≥ 前 5 日均量（平量放量）。"""
    if k < 1 or candle_side(open_[k], close[k], close[k - 1], "top") >= 0:
        return False
    vrk = _vol_ratio5(vol, k)
    return bool(vol[k] >= vol[k - 1] or (vrk is not None and vrk >= 1.0))


def check_stairstep_top(df) -> dict[str, Any]:
    """出货 ③ 阶梯放量 v2（v0.652 起 live 唯一实现，``detect_distribution`` 的 ③ 调它；owner 2026-12-03「120 根 K 线都看，找到顶部附近有特征的」）。

    1. **顶部**：近 DIST_STAIR_LOOKBACK 根里的最高收盘，且高于它前面 DIST_STAIR_PEAK_WIN 根的收盘（图左边界上的下跌途中不算）；
       顶部之后不足 DIST_STAIR_MIN_BARS 根 ⇒ 还没走出连阴，不算；
    2. **连续放量阴**：从顶部到其后 DIST_STAIR_TOP_NEAR 根内开始，连续 ≥ DIST_STAIR_MIN_BARS 根放量阴（讲义「新高后连续阶梯 / 平量放量阴线」）；
    3. **跟阳线比**：连阴段均量 ≥ 段前最近 DIST_STAIR_BULL_N 根阳线均量 × DIST_STAIR_VS_BULL（v0.651，owner「跟阳线比」）；
    4. **跌破趋势线**：连阴段内或其后 DIST_STAIR_BREAK_AFTER 根内，收盘跌破 QSX 且量比 ≥ DIST_STAIR_BREAK_VR，或收盘跌破 DKS（平量也算）。
    多段都满足时取离顶部最近的一段。
    🔄 v0.652 删旧 ③ ``_leg_stairstep_vol_decline``（最近 5 根跌破 + 往前连阴、不找顶部、连阴不要求放量；J<13 抽样命中 53.6%，owner「识别都有问题」）。"""
    close, _high, _low, vol = _ohlcv_arrays(df)
    open_ = df["open"].astype(float).to_numpy()
    n = len(df)
    off: dict[str, Any] = {"hit": False, "available": n >= 30}
    if n < 30:
        return off
    a0 = max(1, n - DIST_STAIR_LOOKBACK)
    top_i = a0 + int(close[a0:].argmax())
    pre = close[max(0, top_i - int(DIST_STAIR_PEAK_WIN)) : top_i]
    if n - 1 - top_i < DIST_STAIR_MIN_BARS or (len(pre) and pre.max() >= close[top_i]):
        return {**off, "top_i": top_i}
    qsx = qsx_series(df["close"]).to_numpy()
    dks = dks_series(df["close"]).to_numpy()
    for s in range(top_i, min(n, top_i + int(DIST_STAIR_TOP_NEAR) + 1)):
        e = s
        while e < n and _stair_vol_bear(close, open_, vol, e):
            e += 1
        cnt = e - s
        if cnt < DIST_STAIR_MIN_BARS:
            continue
        bulls = [
            k
            for k in range(s - 1, max(0, s - 40), -1)
            if candle_side(open_[k], close[k], close[k - 1], "top") > 0
        ][: int(DIST_STAIR_BULL_N)]
        bull_vol = float(vol[bulls].mean()) if bulls else 0.0
        vs_bull = float(vol[s:e].mean()) / bull_vol if bull_vol else None
        if vs_bull is None or vs_bull < DIST_STAIR_VS_BULL:
            continue
        for t in range(s, min(n, e - 1 + int(DIST_STAIR_BREAK_AFTER) + 1)):
            vrt = _vol_ratio5(vol, t)
            below_q = (
                close[t] < qsx[t] and vrt is not None and vrt >= DIST_STAIR_BREAK_VR
            )
            below_d = bool(dks[t] == dks[t] and close[t] < dks[t])
            if below_q or below_d:
                return {
                    "hit": True,
                    "available": True,
                    "top_i": top_i,
                    "start": s,
                    "end": e - 1,
                    "break_i": t,
                    "consecutive_bears": cnt,
                    "vol_vs_bull": round(vs_bull, 3),
                    "below": "qsx" if below_q else "dks",
                    "vol_ratio5": round(vrt, 3) if vrt is not None else None,
                    "bars_ago": n - 1 - t,
                }
    return {**off, "top_i": top_i}


def _stair_signal(st: dict[str, Any], n: int) -> dict[str, Any]:
    """③ 落盘形状（键 ``hit`` / ``detail``，同其他各项）；位置一律换成距今根数。"""
    if not st.get("hit"):
        return {"hit": False, "detail": None}
    return {
        "hit": True,
        "detail": {
            "bars_ago": st["bars_ago"],
            "top_bars_ago": n - 1 - st["top_i"],
            "start_bars_ago": n - 1 - st["start"],
            "consecutive_bears": st["consecutive_bears"],
            "vol_vs_bull": st["vol_vs_bull"],
            "vol_ratio5": st["vol_ratio5"],
            "below": st["below"],
        },
    }


def _leg_double_top_vol_bear(
    close, high, open_, vol, n: int, df=None
) -> dict[str, Any]:
    """④ 双头双巨阴：近 DIST_DOUBLE_TOP_WIN 根内最近一个 MACD 平台顶与其前最高的平台顶相近，且各自所在红柱段到其后 2 根内
    出现放量阴（v0.594：顶点改用平台顶，owner 2026-11-25「价格高低点改用平台点」；🔄 原最高价 2 根分型停用）。"""
    from custos.core.factors.b1_structure import macd_platform_segments  # noqa: PLC0415

    hit = None
    if df is None:
        return {"hit": False, "detail": None}
    tops = [
        s
        for s in macd_platform_segments(df.reset_index(drop=True))
        if s["kind"] == "H" and s["idx"] >= n - DIST_DOUBLE_TOP_WIN
    ]
    if len(tops) >= 2:

        def peak(sg):  # 平台顶所在红柱段内的最高价根
            return sg["start_i"] + int(high[sg["start_i"] : sg["end_i"] + 1].argmax())

        s2 = tops[-1]
        s1 = max(tops[:-1], key=lambda sg: high[peak(sg)])
        p1, p2 = peak(s1), peak(s2)
        if p2 - p1 >= 3:
            close_tops = abs(high[p1] / high[p2] - 1) * 100 <= DIST_DOUBLE_TOP_TOL

            def bear_vol_after(sg) -> bool:
                for t in range(sg["start_i"], min(n, sg["end_i"] + 3)):
                    vrt = _vol_ratio5(vol, t)
                    if (
                        candle_side(open_[t], close[t], close[t - 1], "top") < 0
                        and vrt is not None
                        and vrt >= 1.5
                    ):
                        return True
                return False

            if close_tops and bear_vol_after(s1) and bear_vol_after(s2):
                hit = {
                    "peak1_bars_ago": n - 1 - p1,
                    "peak2_bars_ago": n - 1 - p2,
                    "tops_gap_pct": round(abs(high[p1] / high[p2] - 1) * 100, 2),
                }
    return {"hit": hit is not None, "detail": hit}


def check_top_green_heavy(df) -> dict[str, Any]:
    """出货 ⑤ 顶部绿肥红瘦（v0.658 起 live 唯一实现；owner 2026-12-07「主要看交易量，阴线长度不重要」，两轮图集有对错 12/12）。

    最近 DIST_TOP_WINDOW 根在顶部（区间最高价 ≥ 近 60 根最高 × 0.98，同现行），且
    ① 区间内阴线均量 > 阳线均量；② 区间内阴线均量 ≥ 之前 DIST5_PREV_WIN 根里阳线均量 × DIST5_VS_PREV_BULL
    （#9「前面的阳量远大于阴，这个形态的问题是放量滞涨」）。阴阳走顶部口径 ``candle_side``。
    🔄 v0.658 删旧 ⑤ ``_leg_top_green_heavy_red_light``：阴线实体均值 > 阳线实体均值 且 阴量 > 阳量（不跟前面的阳量比；
    owner 标注 #9「前面的阳量远大于阴」判错，阴阳量比几张都只 1.08~1.11）。"""
    close, high, _low, vol = _ohlcv_arrays(df)
    open_ = df["open"].astype(float).to_numpy()
    n = len(df)
    w = int(DIST_TOP_WINDOW)
    off: dict[str, Any] = {"hit": False, "available": n >= 60}
    if n < 60:
        return off
    near_top = bool(high[-w:].max() >= high[-60:].max() * 0.98)

    def side(t: int) -> int:
        return candle_side(open_[t], close[t], close[t - 1], "top")

    bear = [vol[t] for t in range(n - w, n) if side(t) < 0]
    bull = [vol[t] for t in range(n - w, n) if side(t) > 0]
    prev = [vol[t] for t in range(n - w - int(DIST5_PREV_WIN), n - w) if side(t) > 0]
    if not (near_top and bear and bull and prev):
        return {**off, "near_top": near_top}
    bear_m = sum(bear) / len(bear)
    vs_bull = bear_m / (sum(bull) / len(bull))
    vs_prev = bear_m / (sum(prev) / len(prev))
    return {
        "hit": bool(vs_bull > 1 and vs_prev >= DIST5_VS_PREV_BULL),
        "available": True,
        "near_top": True,
        "bear_vs_bull": round(vs_bull, 3),
        "bear_vs_prev_bull": round(vs_prev, 3),
    }


def _green_signal(r: dict[str, Any]) -> dict[str, Any]:
    """⑤ 落盘形状（键 ``hit`` / ``detail``，同其他各项）；不在顶部时 detail 为 None。"""
    if not r.get("near_top"):
        return {"hit": False, "detail": None}
    return {
        "hit": bool(r.get("hit")),
        "detail": {
            "bear_vs_bull": r.get("bear_vs_bull"),
            "bear_vs_prev_bull": r.get("bear_vs_prev_bull"),
        },
    }


# --- ①② v2 候选（owner 2026-11-24）：顶部 / 次高点放量阴线 = 最高优先级出货信号 ---
DIST2_LOOKBACK = (
    60  # 近 60 根内出现过即算（owner 指出的出货阴线距看图日 10~62 根；原 ①② 只看 5 根）
)
DIST2_PREV_YANG = 3  # 阴线量须大于前 3 根里最大的阳线量（owner：只跟前面的阳线比；v0.577 由 5 改 3：#11 600505 06-07 比 4 根前的阳线小、比紧挨着的阳线大，owner 看是大；一字板收 = 开也算阳线）
DIST2_VOL_MA = 1.5  # 且 ≥ 前 20 日均量 1.5 倍（过滤缩量区的小阴线）
DIST2_MAX60 = 0.6  # 且 ≥ 前 60 根最大量 × 0.6（owner 2026-11-24：温和放量不算；owner 认的放量都在 0.84~0.96，存疑的在 0.20~0.40）
DIST2_SEG_TAIL = 2  # 阴线在平台顶所在红柱段内，或该段结束后 ≤2 根（v0.594 替代「最高价分型左右 2 根 + 距高点 ≤2 根」；owner 58 张一致数不变 49）
DIST2_POS = 0.65  # 次高点 ≥ 近 60 根最高 × 0.65（v0.577 由 0.7 改：#18 300157 高点放量在 0.69；更低的反弹高点不算）
# 候选（owner 2026-12-08「加」，待图集复验后上 live）：阴线与高点之后任一根收盘 ≥ 高点 × 此值 ⇒ 顶部已被突破，该阴线作废。
# 来由：R36 完美 B1 10 例里 −15 扣了 5 例，其中 3 例（002074 / 600366 / 688321）扣的是更早的阶段顶，之后收盘已站上那个高点。
DIST2_BREAK_CLOSE = 1.0


def _top_or_second_high(h, low, q: int) -> Optional[str]:
    """``q``（最高价分型高点）在 q 之前 60 根里：是最高 ⇒ 顶部；≥ 最高 × DIST2_POS ⇒ 次高点；更低不算。
    ``low`` 暂未使用（v0.572 试过「本轮先见底再见顶」才算次高点，owner 15 张一致 13 → 11，未采用）。"""
    a = max(0, q - 60)
    hi = float(h[a : q + 1].max())
    if h[q] >= hi:
        return "顶部"
    return "次高点" if h[q] >= hi * DIST2_POS else None


def _break_close_i(c, h, q: int, t: int, n: int) -> Optional[int]:
    """阴线 t、高点 q 之后第一根收盘 ≥ h[q] × DIST2_BREAK_CLOSE 的位置（没有 ⇒ None）；只用截至末根的数据。"""
    lim = float(h[q]) * DIST2_BREAK_CLOSE
    for j in range(max(t, q) + 1, n):
        if c[j] >= lim:
            return j
    return None


def top_bear_bars(
    df,
    start: Optional[int] = None,
    *,
    void_on_break: bool = False,
    keep_void: bool = False,
) -> list[dict[str, Any]]:
    """顶部 / 次高点放量阴线（**全项目唯一判定**，v0.592；①② owner 2026-11-24 校准，v0.578 上 live）。
    ``start`` 起逐根判（缺省 = 近 DIST2_LOOKBACK 根），返回全部命中（时间顺序）；非一波流 v1/v2、一波流 v3 也调这里。

    近 DIST2_LOOKBACK 根内任一根 t：阴线（收 < 开），量 > 前 DIST2_PREV_YANG 根阳线（收 ≥ 开）的最大量、≥ 20 日均量 × DIST2_VOL_MA、≥ 前 60 根最大量 × DIST2_MAX60，
    t 在 MACD 平台顶所在红柱段内（或段后 ≤ DIST2_SEG_TAIL 根），该段最高价是本轮顶部或次高点（见 _top_or_second_high）。
    假阴真阳（收 < 开但收 > 前收）：顶部区间算阴量、底部区间算阳量（owner）。顶部区间 = 该高点是次高点（低于它之前 60 根最高），
    或走势三态（截至 t）最后一段是上涨（owner：走势三态与 N 型结构位置配合）。不要求跌幅、不要求阴线前加速（🔄 原 ①② 的大阴 / 加速 / 前日缩量）。
    ``void_on_break``（候选，owner 2026-12-08；缺省关 = live 不变）：之后收盘站上高点（见 DIST2_BREAK_CLOSE）的阴线作废；
    ``keep_void`` 时作废的也返回，带 ``void_i``（站上那根）——只给校准图集画标记用。"""
    from custos.core.factors.b1_structure import (  # noqa: PLC0415
        macd_platform_segments,
        price_zone,
    )

    c, h, _l, v = _ohlcv_arrays(df)
    o = df["open"].astype(float).to_numpy()
    n = len(c)
    if n < 61:
        return []
    bars: list[dict[str, Any]] = []
    tops = [
        sg
        for sg in macd_platform_segments(df.reset_index(drop=True))
        if sg["kind"] == "H"
    ]
    t0 = n - DIST2_LOOKBACK if start is None else int(start)
    for t in range(max(60, t0), n):
        if c[t] >= o[t] or v[t] < v[t - 20 : t].mean() * DIST2_VOL_MA:
            continue
        if v[t] < v[max(0, t - 60) : t].max() * DIST2_MAX60:
            continue
        yang = [
            v[j]
            for j in range(t - DIST2_PREV_YANG, t)
            if candle_side(o[j], c[j], c[j - 1], "top") > 0
        ]
        if yang and v[t] <= max(yang):
            continue
        hit_q = None
        for sg in tops:  # v0.594：高点 = 阴线所在（或刚结束 ≤ DIST2_SEG_TAIL 根）的红柱段内最高价（平台顶所在段）
            if not sg["start_i"] <= t <= sg["end_i"] + DIST2_SEG_TAIL:
                continue
            q = sg["start_i"] + int(h[sg["start_i"] : sg["end_i"] + 1].argmax())
            kind = _top_or_second_high(h, _l, q)
            if kind:
                hit_q = (q, kind)
                break
        if hit_q is None:
            continue
        q, kind = hit_q
        second = kind == "次高点"
        fake = bool(c[t] > c[t - 1])  # 假阴真阳
        if fake and not second:
            if price_zone(df.iloc[: t + 1]) != "top":
                continue  # 底部区间的假阴真阳算阳量
        extra: dict[str, Any] = {}
        if void_on_break:
            brk = _break_close_i(c, h, q, t, n)
            if brk is not None:
                if not keep_void:
                    continue
                extra = {"void_i": brk}
        bars.append(
            {
                **extra,
                "i": t,
                "bars_ago": n - 1 - t,
                "high_i": q,
                "high": float(h[q]),
                "kind": kind,
                "fake_yin": fake,
                "vol_ma20": round(float(v[t] / v[t - 20 : t].mean()), 2),
                "vs_prev_yang": round(float(v[t] / max(yang)), 2) if yang else None,
            }
        )
    return bars


def check_top_bear_volume(df, *, void_on_break: bool = False) -> dict[str, Any]:
    """顶部 / 次高点放量阴线（判法见 top_bear_bars）；owner 2026-11-24「找最近的就行」：多根命中只报最近一根。
    ``void_on_break`` 见 top_bear_bars（候选，缺省关）。"""
    if df is None or len(df) < 61:
        return {"available": False, "hit": False, "bars": []}
    bars = top_bear_bars(df, void_on_break=void_on_break)
    return {
        "available": True,
        "hit": bool(bars),
        "bars": bars[-1:],
        "n_found": len(bars),
    }


def detect_distribution(df, code: str = "") -> dict[str, Any]:
    """主力出货五方式（顶部派发，B1 §七.3）：负向因子，用于选股规避/降档。

    ① 顶部放量阴线、② 次高点放量阴线（v0.578 起 v2，见 check_top_bear_volume）、③ 阶梯放量（v0.652 起 check_stairstep_top）、④ 双头双巨阴、
    ⑤ 顶部绿肥红瘦。命中≥1→watch；命中①/②或≥2→high。阈值均为待回测参数。
    """
    close, high, _low, vol = _ohlcv_arrays(df)
    open_ = df["open"].astype(float).to_numpy()
    n = len(df)
    if n < 30:
        return {
            "available": False,
            "signals": {},
            "hits": [],
            "hit_count": 0,
            "severe": False,
            "risk_level": "none",
        }
    limit = _infer_price_limit(code, df)
    vol_ma20 = float(vol[max(0, n - DIST_HUGE_VOL_WIN - 1) : n - 1].mean())
    # vol_ma20 近零（长期停牌/零成交脏数据）时量比类判定全部失真 → 检测器不可用
    series_vol_mean = float(vol.mean()) if n else 0.0
    if not series_vol_mean or vol_ma20 < series_vol_mean * DIST_MIN_VOL_MA20_FRAC:
        return {
            "available": False,
            "signals": {},
            "hits": [],
            "hit_count": 0,
            "severe": False,
            "risk_level": "none",
            "reason": f"vol_ma20 近零（{vol_ma20:.1f} < 全序列均量 {series_vol_mean:.1f}×{DIST_MIN_VOL_MA20_FRAC}）",
        }

    # 逐腿检测（腿①-⑤为纯函数，同模块上方；⑥ 大风车走 detect_top_windmill 接线）。
    # 各腿 hit/detail 键值与原内联实现逐字一致。
    sig: dict[str, Any] = {}
    # v0.578（owner 2026-11-24）：①② 改用 v2「顶部 / 次高点放量阴线」（check_top_bear_volume，近 60 根、阴量 > 前 3 根阳线、
    # ≥20 日均量 1.5 倍且 ≥ 前 60 根最大量 0.6 倍、顶部或次高点）；顶部 ⇒ ①、次高点 ⇒ ②。🔄 原 ①②（近 5 根、大阴 / 加速 / 前日缩量）
    # owner 15 张一致 7，停用；v0.594 起旧 ①② 代码与 legacy_v1 字段删除（顶部放量阴线只留一份实现）。
    tb = check_top_bear_volume(df)
    last = (tb.get("bars") or [None])[-1]
    for key, kind in (("top_huge_vol_bear", "顶部"), ("subhigh_vol_bear", "次高点")):
        on = bool(tb.get("hit") and last and last["kind"] == kind)
        sig[key] = {"hit": on, "detail": dict(last) if on and last else None}
    # v0.652（owner 2026-12-04「可以换了」）：③ 改用 v2——先找近 120 根顶部，再看顶部附近连续放量阴（跟阳线比）与跌破 QSX / DKS
    sig["stairstep_vol_decline"] = _stair_signal(check_stairstep_top(df), n)
    sig["double_top_vol_bear"] = _leg_double_top_vol_bear(
        close, high, open_, vol, n, df
    )
    # v0.658（owner 2026-12-07「换上」）：⑤ 只看量——顶部 10 根阴量 > 阳量且 ≥ 之前 10 根阳线均量
    sig["top_green_heavy_red_light"] = _green_signal(check_top_green_heavy(df))

    # ⑥ 顶部大风车（v0.62 接线，owner 定向 2026-08-15；v0.658 起上下影都长 + 60 根天量，见 detect_top_windmill）：高位+长影+天量+T+1
    #    不反包确认。此前仅落 confirm_distribution 证据层（v0.54），不进出货信号--
    #    北方铜业 000737@2026-08-10 的天量双长影大风车（次高位 94.07%、量 1.565×MA20）
    #    在 QD 多头名单里无任何出货标志，owner 拍板接线。
    #    仅 **confirmed** 计 hit（pending 待确认/revoked 反包豁免不计--T+1 纪律）；
    #    单独命中 -> watch（与③④⑤同级），hits≥2 -> high 的既有规则自然覆盖。
    wm = detect_top_windmill(df, code)
    sig["top_windmill"] = {
        "hit": bool(
            wm.get("available") and wm.get("hit") and wm.get("status") == "confirmed"
        ),
        "detail": wm.get("detail"),
    }

    hits = [k for k, v in sig.items() if v["hit"]]
    severe = sig["top_huge_vol_bear"]["hit"] or sig["subhigh_vol_bear"]["hit"]
    # v0.578（owner 2026-11-24）：①② 顶部 / 次高点放量阴线只提醒、不进风险等级（J<13 样本点约 48% 命中，否决会砍掉半个池子），
    # 打分侧单独 −15（score_candidates.distribution_top_bear）。风险等级只看 ③~⑥：≥2 项 high、1 项 watch。
    others = [k for k in hits if k not in ("top_huge_vol_bear", "subhigh_vol_bear")]
    risk = "high" if len(others) >= 2 else ("watch" if others else "none")
    top_bear = {
        "hit": bool(severe),
        "kind": (tb.get("bars") or [{}])[-1].get("kind") if severe else None,
        "detail": last if severe else None,
    }
    return {
        "available": True,
        "signals": sig,
        "hits": hits,
        "hit_count": len(hits),
        "severe": bool(severe),  # = ①② 命中（v0.578 起不再抬风险等级）
        "top_bear": top_bear,
        "risk_level": risk,
        "price_limit": limit,
    }


# ============================================================================
# 25chuhuo 覆盖度缺口补全（2026-08-13，owner 批准）
# ============================================================================


def detect_top_windmill(df, code: str = "") -> dict[str, Any]:
    """出货 ⑥ 顶部大风车（v0.658 起新口径；owner 2026-12-07「上下影都长」「天量跟近 60 根最大量比」，三轮图集有对错 27 张一致 26）。

    最近 DIST_RECENT 根里（取最近一根）：
    - 高位：最高价 ≥ 近 60 根最高 × ``DIST_WINDMILL_TOP_FRAC``；
    - 上影、下影都长：各 ≥ 前收 × ``DIST6_SHADOW_MIN_PCT``%，且各 ≥ 实体 × ``DIST6_SHADOW_BODY``；
    - 天量：量 ≥ 前 60 根最大量 × ``DIST6_VOL_MAX60``；
    - T+1 状态机（01_swing_rules §七.2）：信号 K 是最后一根 → ``pending``；次日收盘 ≥ 信号 K 实体上沿（反包）→ ``revoked``；
      否则 → ``confirmed``（出货 ⑥ 只认 confirmed）。
    讲义口径「不确定是否见顶 → 卖一半；次日必须反包否则全卖」——代码只产信号与状态，仓位动作归文档 / 人。绝不 raise。
    🔄 v0.658 前：长上影 **或** 振幅 ≥7% 即算、量 ≥ 前 20 根中位量 × 1.5（owner 标注：#18 −7.9% 无影大阴、#17 只有上影都被判中，
    #20「量不够」中位量 7.8 倍；DIST_WINDMILL_SHADOW_BODY / RANGE_PCT / VOL_RATIO 删除）。"""
    try:
        close, high, low, vol = _ohlcv_arrays(df)
        open_ = df["open"].astype(float).to_numpy()
        n = len(df)
        if n < 61:
            return {
                "available": False,
                "hit": False,
                "status": None,
                "reason": f"少于61根K线（{n}）",
            }
        top60 = float(high[-60:].max())
        for t in range(n - 1, max(60, n - int(DIST_RECENT)) - 1, -1):  # 取最近一根
            body = candle_body(open_[t], close[t])
            up = upper_shadow(open_[t], high[t], close[t])
            lo = min(open_[t], close[t]) - low[t]
            floor = float(close[t - 1]) * DIST6_SHADOW_MIN_PCT / 100
            vmax = float(vol[t - 60 : t].max())
            if not (
                floor > 0
                and min(up, lo) >= floor
                and min(up, lo) >= body * DIST6_SHADOW_BODY
            ):
                continue
            if high[t] < top60 * DIST_WINDMILL_TOP_FRAC or not vmax:
                continue
            if vol[t] < vmax * DIST6_VOL_MAX60:
                continue
            if t + 1 >= n:
                status = "pending"
            elif close[t + 1] >= max(open_[t], close[t]):
                status = "revoked"  # 次日反包 ⇒ 豁免
            else:
                status = "confirmed"
            return {
                "available": True,
                "hit": True,
                "status": status,
                "detail": {
                    "bars_ago": n - 1 - t,
                    "upper_pct": round(up / float(close[t - 1]) * 100, 2),
                    "lower_pct": round(lo / float(close[t - 1]) * 100, 2),
                    "upper_vs_body": round(up / body, 2) if body else None,
                    "lower_vs_body": round(lo / body, 2) if body else None,
                    "vol_vs_max60": round(float(vol[t]) / vmax, 3),
                    "status": status,
                },
            }
        return {"available": True, "hit": False, "status": None, "detail": None}
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "hit": False,
            "status": None,
            "error": f"{type(exc).__name__}:{str(exc)[:80]}",
        }


def confirm_distribution(
    df, code: str = "", det: Optional[dict] = None
) -> dict[str, Any]:
    """次日确认豁免层（换庄/假出货，25chuhuo 讲义；T+1 收盘后判定）。

    对 ``detect_distribution`` 命中的 ① 顶部天量大阴 / ② 次高点巨量长阴：

        信号 K 的**次日**未破信号 K 低点，**或**反包（收盘收复信号 K 实体上沿）
        ⇒ ``revoked``（豁免：试盘/换庄，非真派发 —— 中国中铁 14.12.22/15.6.8）；
        信号 K 是最后一根（T+1 未收盘）⇒ ``pending``（待确认，次日再判）；
        否则 ⇒ ``confirmed``。

    ⚠️ **不改 detect_distribution 的既有命中语义**：hits/risk_level 照旧；
    豁免只在本层表达。``revoked`` 的 ①/② 不应再当「已派发」用——下游展示
    「待确认/已撤销」状态（同项目 degraded/best-effort 惯例：状态如实可见）。

    顺带聚合顶部大风车（``detect_top_windmill``，自带 T+1 状态机）。
    ``det`` 可传已算好的 detect_distribution 结果避免重算（enrich 如此）。
    """
    out_na = {
        "available": False,
        "confirmations": {},
        "revoked": [],
        "top_windmill": {"available": False, "hit": False, "status": None},
    }
    try:
        det = detect_distribution(df, code) if det is None else det
        if not det.get("available"):
            return out_na
        close, _high, low, _vol = _ohlcv_arrays(df)
        open_ = df["open"].astype(float).to_numpy()
        n = len(df)

        conf: dict[str, Any] = {}
        revoked: list[str] = []
        for key in ("top_huge_vol_bear", "subhigh_vol_bear"):
            s = (det.get("signals") or {}).get(key) or {}
            if not s.get("hit"):
                conf[key] = None
                continue
            t = n - 1 - int(s["detail"]["bars_ago"])
            if t + 1 >= n:
                st = "pending"
            else:
                held = low[t + 1] >= low[t]  # 次日未破信号 K 低点
                recovered = close[t + 1] >= max(open_[t], close[t])  # 反包
                st = "revoked" if (held or recovered) else "confirmed"
            conf[key] = st
            if st == "revoked":
                revoked.append(key)
        return {
            "available": True,
            "confirmations": conf,
            "revoked": revoked,
            "top_windmill": detect_top_windmill(df, code),
        }
    except Exception as exc:  # noqa: BLE001
        return {**out_na, "error": f"{type(exc).__name__}:{str(exc)[:80]}"}


# v0.226（TODO #76③ / TODO #67 裸槽取舍）：同上，detect_xxx 命名形态即规范名。
detect = detect_distribution
