# -*- coding: utf-8 -*-
"""底部识别形态（25chuhuo 讲义底部侧，2026-08-13 owner 指示）——W 底与红肥绿瘦。

出货五方式（`distribution.py`）是**顶部**侧；本模块是它的底部镜像。
两个检测器：

- **W 底**（`detect_w_bottom`）：双底结构 + 底部区域 + 底部放量 + MACD 底背离
  四腿合成确认。双底结构镜像 `distribution.double_top_vol_bear` 的双顶容差
  （分型窗口与容差同构反向）；底背离口径与 `enrich.check_macd_technics` 的
  bottom_divergence 一致（两个收盘摆低 L2<L1、DIF 低点抬高——本模块用 L0 的
  `indicators.macd_series` 自重算：分层上 factors 不得 import pipeline/screening，
  分型判定逻辑如两边漂移需收敛）。
- **红肥绿瘦**（`detect_red_fat_green_thin`）：底部区间阳线占优，两个维度都要
  （讲义原话「面积和数量」）——①数量（阳多阴少）②面积（阳实体/阳量大于
  阴实体/阴量）。镜像顶部「绿肥红瘦」。

**证据层**（阶段 A/B 定案口径）：只落盘/展示，不进技术分/分层/gate。
阈值全部标「待回测」。两个函数绝不 raise。
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from custos.core.factors._util import ohlcv_arrays as _ohlcv_arrays  # noqa: E402
from custos.core.indicators import body_pct, candle_side, macd_series  # noqa: E402  DIF/DEA、阴阳、实体幅度唯一实现

FACTOR: dict[str, Any] = {
    "id": "bottom_patterns",
    "name": "底部识别形态（W 底 / 红肥绿瘦）",
    "kind": "pattern",
    # v0.661：红肥绿瘦 v2 进技术分（+7）⇒ live_use=scorer；scorer 不能是 untested/needs_work，定义校准已过（两轮 27/29）、无回测证据 ⇒ candidate
    "status": "candidate",
    "evidence": "governance/research/R2_selection_price_volume.md",
    "research_ref": ["R2"],  # TODO #73 谱系回填（与 evidence 同源）
    "note": "W 底（双底+底部放量+MACD 底背离合成）与红肥绿瘦（数量+面积两维）——25chuhuo 讲义底部侧，distribution 的底部镜像；证据层。⚠️ 2026-08-20 审计补记：同模块 `bull_bear_volume` 的产出 volume_yy 是技术分打分腿（阳量>阴量 +7 / 阴量>阳量 −5，v0.58/v0.61 owner 定向），live_use=evidence_only 仅覆盖 W 底/红肥绿瘦两检测器——注册表粒度是模块级，打分腿的准确状态见 #62 因子化缺口",
    "min_bars": 60,
    # 🔄 v0.661 前 evidence_only（W 底 / 旧红肥绿瘦只展示，volume_yy 例外打分）；v0.661 起 detect_red_green 喂技术分 red_green +7
    "live_use": "scorer",
    "stage": "release",  # enrich 引用（red_green 打分腿 + W 底 / 旧红肥绿瘦证据字段 + volume_yy 落盘，权重 0）
}

# ---- W 底（待回测参数；镜像出货侧同义常量的取值口径）----
WBOT_TOL_PCT = 3.0  # 待回测：双底两低点相近容差%（镜像双顶 DIST_DOUBLE_TOP_TOL）
WBOT_MIN_GAP = 3  # 待回测：两底最少间隔根数（镜像双顶 p2-p1>=3）
WBOT_PLATFORM_WIN = 60  # 待回测：双底只看近 60 根内的 MACD 平台底（v0.594 起替代 WBOT_WINDOW×2 的 40 根分型窗；平台点比分型稀，放宽）
WBOT_DRAWDOWN_PCT = (
    40.0  # 待回测：底部区域=距 250 日高点回撤≥此值（同底部巨量 low_price 口径）
)
WBOT_VOL_RATIO = 2.0  # 待回测：底部放量=量 ≥ 250 日均量×此值（同 check_bottom_volume BOTTOM_VOL_RATIO）
WBOT_VOL_WIN = 5  # 待回测：第二底之后几根内出现放量（含当日）

# ---- 红肥绿瘦（待回测参数；镜像绿肥红瘦）----
RF_WINDOW = 10  # 待回测：底部区间窗口（镜像 DIST_TOP_WINDOW）
RF_BOTTOM_FRAC = 1.02  # 待回测：底部=窗口最低 ≤ 近60根最低×此值（镜像 near_top 0.98）


def _wbot_platform_lows(df, n: int) -> list[dict[str, Any]]:
    """近 WBOT_PLATFORM_WIN 根内的 MACD 平台底（v0.594 起价格低点唯一来源 = b1_structure.macd_platform_segments）。"""
    from custos.core.factors.b1_structure import macd_platform_segments  # noqa: PLC0415

    return [
        s
        for s in macd_platform_segments(df.reset_index(drop=True))
        if s["kind"] == "L" and s["idx"] >= n - WBOT_PLATFORM_WIN
    ]


def _wbot_leg_double_bottom(lows: list[dict[str, Any]], n: int) -> dict[str, Any]:
    """腿① 双底：最近两个 MACD 平台底（v0.594，owner 2026-11-25「价格高低点改用平台点」；🔄 原最低价 2 根分型停用），
    b1 取与最近底价位最接近的前一个平台底，容差 WBOT_TOL_PCT、间隔 ≥ WBOT_MIN_GAP。"""
    leg_double: dict[str, Any] = {"hit": False}
    if len(lows) >= 2:
        b2 = lows[-1]
        b1 = min(lows[:-1], key=lambda x: abs(x["price"] / b2["price"] - 1))
        if b2["idx"] - b1["idx"] >= WBOT_MIN_GAP and b2["price"]:
            gap_pct = abs(b1["price"] / b2["price"] - 1) * 100
            leg_double = {
                "hit": bool(gap_pct <= WBOT_TOL_PCT),
                "bottom1_bars_ago": n - 1 - b1["idx"],
                "bottom2_bars_ago": n - 1 - b2["idx"],
                "bottoms_gap_pct": round(gap_pct, 2),
            }
    return leg_double


def _wbot_leg_bottom_zone(close, high, n: int) -> dict[str, Any]:
    """腿② 底部区域：距 250 日高点回撤 ≥ WBOT_DRAWDOWN_PCT（同底部巨量 low_price 口径）

    ⚠️ 2026-08-16 review 修复（口径如实标注）：n<250 时 high[-250:]/vol[-250:]
    实际取的是**全部已加载根数**——detail 落 window_bars 供判读，不再让
    60 根均量冒充「250 日均量」而不留痕。
    """
    window_bars = min(n, 250)
    high_250 = float(high[-250:].max()) if n else 0.0
    dd = (1 - close[-1] / high_250) * 100 if high_250 else 0.0
    return {
        "hit": bool(dd >= WBOT_DRAWDOWN_PCT),
        "drawdown_from_250d_high_pct": round(dd, 2),
        "window_bars": window_bars,
    }


def _wbot_leg_bottom_volume(low, vol, n: int, window_bars: int) -> dict[str, Any]:
    """腿③ 底部放量：最近 WBOT_VOL_WIN 根内存在「量 ≥ 250日均量×WBOT_VOL_RATIO
    且不创新低（当日最低 ≥ 此前 20 日最低）」的 K（同 check_bottom_volume 阈值）"""
    vol_ma250 = float(vol[-250:].mean()) if n else 0.0
    vol_hits = []
    for t in range(max(21, n - WBOT_VOL_WIN), n):
        huge = bool(vol_ma250) and vol[t] >= vol_ma250 * WBOT_VOL_RATIO
        low20 = float(low[t - 20 : t].min())
        if huge and low[t] >= low20:
            vol_hits.append(
                {
                    "bars_ago": n - 1 - t,
                    "vol_ratio_vs_ma250": round(float(vol[t] / vol_ma250), 3),
                }
            )
    return {
        "hit": bool(vol_hits),
        "hits": vol_hits,
        "vol_ma250": round(vol_ma250, 1) if vol_ma250 else None,
        "window_bars": window_bars,  # <250 时该均量是全部已加载根数的近似
    }


def _wbot_leg_macd_divergence(df, close, lows: list[dict[str, Any]]) -> dict[str, Any]:
    """腿④ MACD 底背离：截至第二个平台底那根，走唯一判定 ``macd_technics.macd_divergence_v2_arrays``
    （绿柱和绿柱比，owner 2026-11-23 校准）；🔄 原收盘分型摆低 + DIF 比较停用（v0.594）。"""
    from custos.core.factors.macd_technics import macd_divergence_v2_arrays  # noqa: PLC0415

    if not lows:
        return {"hit": False}
    b2 = int(lows[-1]["idx"])
    _dif, _dea, h = macd_series(df["close"])
    r = macd_divergence_v2_arrays(close[: b2 + 1], h.to_numpy()[: b2 + 1])[
        "bottom_divergence"
    ]
    return {"hit": bool(r.get("hit")), "groups": r.get("groups") or []}


def detect_w_bottom(df, code: str = "") -> dict[str, Any]:
    """W 底：双底 + 底部区域 + 底部放量 + MACD 底背离 四腿合成。绝不 raise。

    四腿单独落 detail（供回测消融）；hit=四腿全中。
    ⚠️ 「250 日」窗口在 n<250 时按全部已加载根数近似，detail 落 window_bars
    如实标注（2026-08-16 review 修复）；需要严格 250 日口径的调用方请先保证
    输入 ≥250 根。
    """
    try:
        close, high, low, vol = _ohlcv_arrays(df)
        n = len(df)
        if n < 60:
            return {
                "available": False,
                "hit": False,
                "reason": f"少于60根K线（{n}）",
            }

        lows = _wbot_platform_lows(df, n)
        leg_double = _wbot_leg_double_bottom(lows, n)
        leg_zone = _wbot_leg_bottom_zone(close, high, n)
        leg_volume = _wbot_leg_bottom_volume(low, vol, n, leg_zone["window_bars"])
        leg_div = _wbot_leg_macd_divergence(df, close, lows)

        hit = bool(
            leg_double["hit"]
            and leg_zone["hit"]
            and leg_volume["hit"]
            and leg_div["hit"]
        )
        return {
            "available": True,
            "hit": hit,
            "legs": {
                "double_bottom": leg_double,
                "bottom_zone": leg_zone,
                "bottom_volume": leg_volume,
                "macd_bottom_divergence": leg_div,
            },
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "hit": False,
            "error": f"{type(exc).__name__}:{str(exc)[:80]}",
        }


def _rf_count_area(close, open_, vol, seg) -> dict[str, Any]:
    """红肥绿瘦窗口内的数量/面积两维统计：①数量（阳多阴少）②面积（阳实体/
    阳量均值 > 阴实体/阴量均值）。"""
    side = {
        t: candle_side(open_[t], close[t], close[t - 1] if t else None, "bottom")
        for t in seg
    }  # v0.593 底部区间
    bulls = [t for t in seg if side[t] > 0]
    bears = [t for t in seg if side[t] < 0]
    bull_bodies = [
        body_pct(open_[t], close[t]) for t in bulls if open_[t] and close[t] != open_[t]
    ]
    bear_bodies = [
        body_pct(open_[t], close[t]) for t in bears if open_[t] and close[t] != open_[t]
    ]
    count_hit = bool(bulls and bears and len(bulls) > len(bears))
    area_hit = bool(
        bull_bodies
        and bear_bodies
        and sum(bull_bodies) / len(bull_bodies) > sum(bear_bodies) / len(bear_bodies)
        and sum(vol[t] for t in bulls) / len(bulls)
        > sum(vol[t] for t in bears) / len(bears)
    )
    return {
        "bulls": bulls,
        "bears": bears,
        "bull_bodies": bull_bodies,
        "bear_bodies": bear_bodies,
        "count_hit": count_hit,
        "area_hit": area_hit,
    }


def detect_red_fat_green_thin(df, code: str = "") -> dict[str, Any]:
    """红肥绿瘦（底部镜像绿肥红瘦）：底部区间阳线占优——数量与面积**两维都要**。

    ①数量：窗口内阳线数 > 阴线数；②面积：阳实体均值 > 阴实体均值 且
    阳量均值 > 阴量均值。底部=窗口最低 ≤ 近 60 根最低 × ``RF_BOTTOM_FRAC``
    （镜像顶部的 near_top 0.98 口径）。绝不 raise。

    ⚠️ 短样本口径（2026-08-16 review 标注）：本函数 n≥30 即 available（FACTOR
    元数据的 min_bars=60 是 W 底的门槛）；n<60 时 near_bottom 恒 True（底部
    位置判据空转），detail 落 near_bottom_degenerated 如实标注。
    """
    try:
        close, high, low, vol = _ohlcv_arrays(df)
        open_ = df["open"].astype(float).to_numpy()
        n = len(df)
        if n < 30:
            return {"available": False, "hit": False, "reason": f"少于30根K线（{n}）"}
        seg = range(n - RF_WINDOW, n)
        near_bottom = (
            True
            if n < 60
            else low[-RF_WINDOW:].min() <= low[-60:].min() * RF_BOTTOM_FRAC
        )
        st = _rf_count_area(close, open_, vol, seg)
        bulls = st["bulls"]
        bears = st["bears"]
        bull_bodies = st["bull_bodies"]
        bear_bodies = st["bear_bodies"]
        count_hit = st["count_hit"]
        area_hit = st["area_hit"]
        return {
            "available": True,
            "hit": bool(near_bottom and count_hit and area_hit),
            "near_bottom": bool(near_bottom),
            "near_bottom_degenerated": bool(n < 60),  # 短样本时底部判据空转，如实标注
            "detail": {
                "bull_count": len(bulls),
                "bear_count": len(bears),
                "count_hit": count_hit,
                "bull_body_mean_pct": round(sum(bull_bodies) / len(bull_bodies), 3)
                if bull_bodies
                else None,
                "bear_body_mean_pct": round(sum(bear_bodies) / len(bear_bodies), 3)
                if bear_bodies
                else None,
                "area_hit": area_hit,
            },
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "hit": False,
            "error": f"{type(exc).__name__}:{str(exc)[:80]}",
        }


def bull_bear_volume(df, window: int = 10) -> dict[str, Any]:
    """近 ``window`` 根 K 线的阳量/阴量总量对比（2026-08-14，v0.58，owner）。

    与红肥绿瘦（``detect_red_fat_green_thin``）的区别：那里是**底部区间**语义
    （near_bottom 门槛 + 数量/面积两维合成），这里是**中性窗口**的纯量能对比——
    不看位置、不看实体，只回答「最近 10 根里买量还是卖量占上风」，供技术分
    加/减分用（阳量>阴量 +5 / 阴量>阳量 −5）。平盘（收=开）两边都不计。绝不 raise。
    """
    try:
        close, _, _, vol = _ohlcv_arrays(df)
        open_ = df["open"].astype(float).to_numpy()
        n = len(df)
        if n < window:
            return {
                "available": False,
                "reason": f"少于{window}根K线（{n}）",
            }
        # v0.593（owner 2026-11-24）：阴阳走 indicators.candle_side，假阴真阳按 b1_structure.price_zone 区间（底部算阳、顶部算阴）
        from custos.core.factors.b1_structure import price_zone  # noqa: PLC0415

        zone = price_zone(df)
        sides = {
            t: candle_side(open_[t], close[t], close[t - 1] if t else None, zone)
            for t in range(n - window, n)
        }
        bull_vol = sum(vol[t] for t, sd in sides.items() if sd > 0)
        bear_vol = sum(vol[t] for t, sd in sides.items() if sd < 0)
        if bull_vol == 0 and bear_vol == 0:
            return {"available": False, "reason": "窗口内全平盘/无量"}
        return {
            "available": True,
            "window": window,
            "bull_vol": round(float(bull_vol), 2),
            "bear_vol": round(float(bear_vol), 2),
            "bull_gt_bear": bool(bull_vol > bear_vol),
        }
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}:{str(exc)[:80]}"}


# ---- 红肥绿瘦 v2（阴阳量 + 红肥绿瘦合并；v0.661 上 live，技术分 red_green +7，取代阴阳量 +7 / −5）----
# v0.660（owner 2026-12-07，`red_green_v2__mining_v2` labels30.csv）：「你还是看 120 根吧，30 根不够」「有远超阳线的巨量阴线」
# 「阳线多于阴线、阳量大于阴量」。🔄 停用 v0.5xx 草案的近 30 根窗口、剔除爆量根（RG2_WINDOW / RG2_BURST）、比实体、顶部绿肥红瘦（RG2_TOP_NEAR_PCT）。
RG2_STAGE_LOOKBACK = 120  # 在近 120 根（= 图集根数）里找底部（最高收盘回撤、最低收盘）
RG2_BOTTOM_DD_PCT = 30.0  # 红肥绿瘦须在阶段底部：收盘距近 120 根最高价回撤 ≥ 此值（owner 2026-12-07 同意保留）
RG2_VOL_K = 1.0  # 底部之后：阳线总量 > 阴线总量 × k
RG2_GOOD_MAX_BEAR = 0.75  # 红肥绿瘦：底部之后最大阴量 ≤ 最大阳量 × 0.75（没有放量阴；判对的 0.27~0.74，判错的 0.76~1.25）
RG2_BAD_MAX_BEAR = 1.0  # 巨量阴（不扣分，只否掉红肥绿瘦）：底部之后最大阴量 ≥ 最大阳量 × 1.0（owner「远超阳线的巨量阴线」#9 1.55、#12 1.76；「阴线量大于阳线」1.00、「阴量很大」1.25）


def detect_red_green(df, code: str = "") -> dict[str, Any]:
    """红肥绿瘦 v2（v0.661 起 live，技术分 red_green +7；v0.660 重写）：先在近 RG2_STAGE_LOOKBACK 根里找最低收盘当底部，再看底部之后到当根这一段。

    - 阴阳按实体：收 < 开 即阴（含「假阴真阳」，owner 2026-12-07 把 #9 05-15、#12 06-20 这种收 < 开但涨的放量 K 叫「巨量阴线」）；
    - **红肥绿瘦**（好）：阳线根数 > 阴线根数 ∧ 阳线总量 > 阴线总量 × RG2_VOL_K ∧ 最大阴量 ≤ 最大阳量 × RG2_GOOD_MAX_BEAR
      ∧ 阶段底部（收盘距近 120 根最高回撤 ≥ RG2_BOTTOM_DD_PCT%）；
    - **巨量阴**（不看位置）：最大阴量 ≥ 最大阳量 × RG2_BAD_MAX_BEAR。owner 2026-12-07 定：**不扣分**，只说明为什么不是红肥绿瘦；
      卖压由顶部 / 次高点放量阴线（出货 ①②，−15）表达（J<13 抽样巨量阴里 66% 同时有①②、47% 是同一根，扣两次会重复）；
    - 其余 = 中性。底部之后不足 2 根 ⇒ 中性。绝不 raise。
    🔄 v0.660 前（owner 2026-11-16 草案）：近 30 根剔除爆量根后比总量 / 实体 / 根数，底部爆量阴线算好——owner 标注 13 张判成立的错 6 张，都是有放量阴。"""
    try:
        close, high, _low, vol = _ohlcv_arrays(df)
        open_ = df["open"].astype(float).to_numpy()
        n = len(df)
        W = int(RG2_STAGE_LOOKBACK)
        if n < W + 1:
            return {
                "available": False,
                "status": "neutral",
                "reason": f"少于{W + 1}根K线（{n}）",
            }
        a0 = n - W
        lo = a0 + int(close[a0:].argmin())
        hh = float(high[a0:].max())
        dd = (1 - close[-1] / hh) * 100 if hh > 0 else 0.0
        if n - lo < 2:
            return {
                "available": True,
                "status": "neutral",
                "detail": {
                    "bottom_i": lo,
                    "since_bottom": n - 1 - lo,
                    "drawdown_pct": round(dd, 1),
                },
            }
        side = {t: candle_side(open_[t], close[t], close[t - 1]) for t in range(lo, n)}
        bulls = [t for t in side if side[t] > 0]
        bears = [t for t in side if side[t] < 0]
        bv = float(sum(vol[t] for t in bulls))
        sv = float(sum(vol[t] for t in bears))
        mu = max(bulls, key=lambda t: vol[t]) if bulls else None
        mb = max(bears, key=lambda t: vol[t]) if bears else None
        vmu = float(vol[mu]) if mu is not None else 0.0
        vmb = float(vol[mb]) if mb is not None else 0.0
        ratio = (vmb / vmu) if vmu else (float("inf") if vmb else 0.0)
        if mb is not None and ratio >= RG2_BAD_MAX_BEAR:
            status = "big_bear"
        elif (
            len(bulls) > len(bears)
            and bv > sv * RG2_VOL_K
            and ratio <= RG2_GOOD_MAX_BEAR
            and dd >= RG2_BOTTOM_DD_PCT
        ):
            status = "red_fat"
        else:
            status = "neutral"
        return {
            "available": True,
            "status": status,
            "detail": {
                "bottom_i": lo,
                "since_bottom": n - 1 - lo,
                "bull_n": len(bulls),
                "bear_n": len(bears),
                "bull_vs_bear_vol": round(bv / sv, 3) if sv else None,
                "max_bear_i": mb,
                "max_bull_i": mu,
                "max_bear_vs_bull": round(ratio, 3) if ratio != float("inf") else None,
                "drawdown_pct": round(dd, 1),
            },
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "status": "neutral",
            "error": f"{type(exc).__name__}:{str(exc)[:80]}",
        }


def detect(df: pd.DataFrame, code: str = "") -> dict[str, Any]:
    """规范入口（v0.218…B2，TODO #67）：两项底部形态检测的打包门面。

    返回 {"w_bottom": …, "red_fat_green_thin": …, "red_green": …}。
    v0.661（owner 2026-12-07「换」）：加 ``red_green``（红肥绿瘦 v2，技术分 +7 的唯一输入）；
    ``red_fat_green_thin`` 是旧红肥绿瘦（近 10 根底部区，只落盘、不再展示）。
    """
    return {
        "w_bottom": detect_w_bottom(df, code),
        "red_fat_green_thin": detect_red_fat_green_thin(df, code),
        "red_green": detect_red_green(df, code),
    }
