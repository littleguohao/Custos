# -*- coding: utf-8 -*-
"""共享技术指标：J 值与 BBI 的**唯一实现**。

## 为什么单独一个模块

2026-08-06 清点：`_j_series` 有 **3 份**（screening/enrich_candidates、b2_surge_factor、
main_rally_factor），BBI 公式在 **4 处**代码里各写一遍（backtest_factors ×2、
market_timing/technical_monitor ×2）。这两个指标恰好是 B1 最核心的两个：
（2026-08-08 更新：enrich 的那份包装已作死代码删除 —— 无调用方；它的 J 走
`kdj()`，内部 `fill_na=50`，行为与原来的本地包装一致。）

    J < 13      —— 入场触发（B1 候选的唯一硬条件）
    BBI         —— 移动止盈与持仓状态（`bbi_above` / 连破 N 日清仓）

⇒ 它们分散在 live 选股链、研究回测器、持仓状态机三处。**只要有一处被单独修改，
回测与 live 就会对同一根 K 线算出不同的 J/BBI，而两边的结论再也无法互相印证。**

实测（合成数据 60 根）当时**尚未发散**：
· BBI 四处公式完全一致
· `b2_surge_factor` 与 `main_rally_factor` 的 J **逐点相同**（max diff 0.0000）
· `enrich_candidates` 的 J 因多一步 `fillna(50)` 最大差 1.44、中位 0.0016，
  但 J<13 触发面 0 根不一致 —— 且它的用法是 `min()`（跳过 NaN），
  填 50 只在整段都是 NaN（序列短于 9 根）时改变结果 ⇒ 当前无实际影响。

**趁还没发散就合并**，而不是等某次改动之后再去比对。

## NaN 策略是显式参数，不是隐含默认

`fill_na` 保留原 `enrich_candidates` 本地实现的行为（填 50 = 中性），其余调用方传 None
（保持 NaN）。做成参数而不是统一取一种，是为了**那次合并零行为变化** ——
指标语义的改动应该单独立项、单独回测，不该搭在重构里。
（2026-08-08：enrich 的本地包装已删，它经 `kdj()` 仍走 fill 50；
`j_series(fill_na=50.0)` 的现存调用方是 `factors/b1_pullback_fit`。）

## 序列级 QSX / MACD 同样是唯一实现（2026-08-09 收敛）

QSX（`EMA(EMA(C,10),10)`）曾有三份逐位相同的实现（本文件 `zhixing_state` 内联、
`factors/b1_dual_factor._qsx_series`、`factors/distribution` 内联）；
MACD DIF/DEA 曾有四份（本文件 `macd()`、`research/backtest_factors._macd_hist`/
`_macd_dif_series`、`factors/sector_phase._macd`、`research/analyze_winner_features`
内联），实测 max diff = 0.0。⇒ 新增序列级唯一实现 `qsx_series` / `macd_series`，
上述各处一律改为调用，不再各自写 EMA。

⚠️ hist 口径：`macd_series` 与 `macd()` 同为**中式 ×2**（`(dif-dea)*2`）；
研究侧 `backtest_factors._macd_hist` 的语义是「柱 = dif − dea」（×1）——
它从 `macd_series` 取 dif/dea 后**自行相减、不乘 2**，两种口径共享同一份 EMA。
"""

# ════════════════════════════════════════════════════════════════════════
# 归属政策（owner 2026-08-10 定）：**有公认定义的指标放这里，因子的判定留因子里**
# ════════════════════════════════════════════════════════════════════════
#
# 判据是「**是否存在口径选择**」，不是「有没有复用」也不是「形状像不像」：
#
#   放 indicators.py —— 该量在**项目外有公认定义**，因而有人可能挑到不同变体：
#       RSI（Wilder 平滑 vs 简单均值）、AVEDEV（平均绝对偏差 vs 标准差）、
#       CCI（TP 定义 / 0.015 / 分母三处都有变体）、KDJ、MACD（柱 ×1 vs ×2）、
#       BBI、DKS、QSX、DMI/ADX、振幅（分母前收 vs 当日最低）、涨跌幅。
#       ⇒ 这些一旦分叉就是**同名不同义**，而且很难在报告里看出来。
#
#   留在因子/模块里 —— 该量的定义**就是这个因子本身**，换实现等于换因子：
#       s_shape 的 VCP 压缩度、b1_pullback_fit 的贴合打分、
#       main_rally 的 D1/D2 高低点累计移动、low_vol 的收益率标准差、
#       rsi_state 对 RSI 的解读（regime / divergence / multi / score）。
#       ⇒ 把它们搬上来只会让 indicators.py 变成杂物抽屉，
#         而读者在因子文件里看不到这个因子是怎么算的。
#
# ⚠️ **不采用「所有公式一律放这里」**：实测全仓有 255 个含 ≥3 个算术运算的函数、
#    共 14066 行（组合回测、报告评分、MFE/MAE 都在内），全搬会让本文件约 14500 行。
#    那条规则既无法执行（「什么算公式」没有边界），也会毁掉因子的内聚。
#
# ⚠️ pandas/numpy 原语（`rolling(n).mean()` 之类）**不算指标**：简单均线没有口径选择，
#    且全仓 `min_periods` 零使用 ⇒ 窗口不足一律 NaN，本就一致。包一层没有收益。
#
# 新增指标时：写在这里 + 加进 `tests/test_shared_helpers.py::TestNoRefork.CANON`
# + 若是有公认定义的新指标，加进
#   `tests/test_top_level_shared.py::TestNamedIndicatorsLiveInL0.NAMED`。
# 两个守卫分别防「同名两份」与「有名指标写在别处」。

from __future__ import annotations

import math

from typing import Any, Optional, cast

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pandas as pd

# `_infer_price_limit` 用它取前缀基准（涨跌幅上限的唯一来源）。
# code_utils 不导入 indicators，故无环。
from custos.core.code_utils import price_limit_pct

J_N, J_M1, J_M2 = 9, 3, 3
DKS_MA_WINDOWS = (
    14,
    28,
    57,
    114,
)  # 知行多空线的四均线（good_b1 图上参数）          # KDJ 标准参数；com = m - 1 ⇒ com=2


def amplitude_pct(high, low, prev_close) -> float | None:
    """当日振幅 % —— **全项目唯一实现**（owner 2026-08-10 定口径）。

        振幅 = (最高价 − 最低价) / 前收盘价 × 100

    这是 A 股标准口径，也是治理文档的明文规定
    （`governance/strategy/b1/01_swing_rules.md` §反转K：
    「当日振幅优先按 `(最高价 - 最低价) / 前收盘价` 计算」）。

    ## 为什么要有这个函数

    2026-08-10 清点时全仓有**三份**内联实现，且**分母不一致**：

        screening/enrich_candidates    (high−low)/prev_close   ✅ 合口径
        factors/s_shape               (high−low)/close[-2]     ✅ 合口径（08-09 才改对）
        market_timing/technical_monitor (high/low − 1)          ❌ 分母是**当日最低价**

    三份各自来自三个独立特性（选股链 18de9a0、持仓链 3c80fbc、因子抽取），
    当时没有共享出口可用，于是各写一遍。

    ⚠️ 分母之差不是小数点问题：合成 20 万根日 K 实测，**约 2% 在 7% 门槛上给出
    相反结论**，而方向是 `low < prev_close`（正是反转K 要找的缩量回踩形态）时
    `high/low` 口径**更严** ⇒ 持仓链比选股链更难判出反转K，同一支票两条链结论可能相反。

    ## 边界

    `prev_close` 为 0/None 时返回 `None`（**不返回 0.0**）——
    0.0 会被下游的 `<= 7` 判成「振幅很小」，把「算不出」显示成「符合条件」。
    这是本项目反复出现的那类失真（见 `code_utils.fnum` 的 docstring）。
    """
    try:
        h, lo, pc = float(high), float(low), float(prev_close)
    except (TypeError, ValueError):
        return None
    if not pc or not math.isfinite(pc) or not math.isfinite(h) or not math.isfinite(lo):
        return None
    return (h - lo) / pc * 100


def dmi_arrays(
    high, low, close, n: int = 14
) -> tuple[np.ndarray | None, np.ndarray | None, np.ndarray | None]:
    """Wilder DMI ⇒ `(pdi, mdi, adx)` 三个等长数组（**全项目唯一实现**）。

    2026-08-10 从两份**逐行相同**的实现收敛而来：

        research/backtest_factors._adx_last          只取 adx[-1]
        research/analyze_winner_features._adx_features  取 pdi/mdi/adx 与派生标志

    19 行计算体是复制粘贴的，返回形状不同而已 —— 所以这里出**数组**，
    两个调用方各自取自己要的那部分（同 `macd_series` 的做法：
    出序列级口径，别逼调用方各写一遍）。

    ⚠️ 长度不足 `2n + 2` 时返回 `(None, None, None)` —— 让调用方决定是
    NaN 还是空字典，本函数不替它选（`_adx_last` 要 NaN，`_adx_features` 要 {}）。

    口径是 Wilder 原始平滑（`out[i] = out[i-1] - out[i-1]/n + x[i]`），
    **不是** pandas 的 `ewm`。两者对 ADX 有差异，收敛时逐位比对过。
    """
    h = np.asarray(high, dtype=float)
    l = np.asarray(low, dtype=float)
    c = np.asarray(close, dtype=float)
    if len(c) < 2 * n + 2:
        return None, None, None
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    pdm = np.where(
        (h[1:] - h[:-1]) > (l[:-1] - l[1:]), np.maximum(h[1:] - h[:-1], 0), 0.0
    )
    mdm = np.where(
        (l[:-1] - l[1:]) > (h[1:] - h[:-1]), np.maximum(l[:-1] - l[1:], 0), 0.0
    )

    def _wilder(x: np.ndarray) -> np.ndarray:
        out = np.zeros(len(x))
        out[n - 1] = x[:n].sum()
        for i in range(n, len(x)):
            out[i] = out[i - 1] - out[i - 1] / n + x[i]
        return out / n

    atr, sp, sm = _wilder(tr), _wilder(pdm), _wilder(mdm)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = np.where(atr > 0, 100 * sp / atr, 0.0)
        mdi = np.where(atr > 0, 100 * sm / atr, 0.0)
        dx = np.where(pdi + mdi > 0, 100 * abs(pdi - mdi) / (pdi + mdi), 0.0)
    adx = np.zeros(len(dx))
    adx[2 * n - 2] = dx[n - 1 : 2 * n - 1].mean()
    for i in range(2 * n - 1, len(dx)):
        adx[i] = (adx[i - 1] * (n - 1) + dx[i]) / n
    return pdi, mdi, adx


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder RSI（**全项目唯一实现**）—— 与通达信
    `SMA(MAX(C-REF(C,1),0),N,1)/SMA(ABS(C-REF(C,1)),N,1)*100` 同口径
    （`SMA(X,N,1)` 即 α=1/N 的指数平滑）。

    ⚠️ RSI 有**两种流行口径**：Wilder 指数平滑（本实现）与简单算术均值。
    两者数值不同却同名 —— 正是「有公认定义 ⇒ 存在口径选择」的典型，
    所以归 `indicators.py` 而不是留在因子里。

    2026-08-10 从 `factors/rsi_state` 搬来；那边保留对 RSI 的**解读**
    （regime / divergence / multi / score）—— 解读是因子的身份，指标不是。
    搬迁前 `factors/main_rally_factor` 是靠 `from rsi_state import rsi`
    跨因子取用的，收敛后两者都从 L0 取。
    """
    c = close.astype(float)
    d = c.diff()
    up = d.clip(lower=0.0)
    dn = d.abs()
    au = up.ewm(alpha=1.0 / n, adjust=False).mean()
    ad = dn.ewm(alpha=1.0 / n, adjust=False).mean()
    with np.errstate(divide="ignore", invalid="ignore"):
        out = au / ad * 100.0
    return out.replace([np.inf, -np.inf], np.nan)


def avedev(x: pd.Series, n: int) -> pd.Series:
    """AVEDEV(x,n) = 窗口内 mean(|x − mean(x)|)（**平均绝对偏差，不是标准差**）。

    ⚠️ 「平均绝对偏差 vs 标准差」是个真实的踩坑点：两者都叫「偏差」、量级相近、
    代入 CCI 后结果不同。通达信的 AVEDEV 是前者。
    2026-08-10 从 `factors/main_rally_factor` 搬来。

    向量化实现：`rolling(n).apply()` 会退化成 Python 循环（每窗口一次函数调用），
    候选上千只时开销可观。改用 `sliding_window_view` 一次算完。
    """
    v = x.astype(float).to_numpy()
    n = int(n)
    out = np.full(len(v), np.nan)
    if len(v) >= n >= 1:
        w = sliding_window_view(v, n)  # (len-n+1, n) 视图，零拷贝
        out[n - 1 :] = np.abs(w - w.mean(axis=1, keepdims=True)).mean(axis=1)
    return pd.Series(out, index=x.index)


def cci(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """CCI(n) = (TP − MA(TP,n)) / (0.015 × AVEDEV(TP,n))，TP=(H+L+C)/3。

    ⚠️ 三处都有变体空间：TP 的定义（有用 (H+L+C)/3 也有用收盘）、`0.015` 这个
    Lambert 常数、以及分母用 AVEDEV 还是标准差。本实现取通达信口径。
    2026-08-10 从 `factors/main_rally_factor` 搬来。
    """
    tp = (
        df["high"].astype(float) + df["low"].astype(float) + df["close"].astype(float)
    ) / 3.0
    ma = tp.rolling(n).mean()
    ad = avedev(tp, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (tp - ma) / (0.015 * ad.replace(0, np.nan))
    return out.replace([np.inf, -np.inf], np.nan)


def pct_change(a, b, *, digits: int | None = 4, default: Any = None) -> Any:
    """从 b 到 a 的涨跌幅（百分数，默认保留 4 位）；b 为 None/0 或 a 为 None 时返回 ``default``（缺省 None）。

    v0.621：``digits=None`` = 不舍入（因子内联的 ``(c/前收 − 1) × 100`` 收到这里，逐位不变），
    ``default`` 给原来写 ``... if 前收 else 0.0`` 的调用方。

    2026-08-07 从 `market_timing_collector` 与 `refresh_market_indices` 两份
    逐字相同的私有 `pct(a, b)` 收敛而来。

    返回 None 而不是 0：**「涨跌幅是 0」与「算不出涨跌幅」必须可区分**
    （同 `code_utils.fnum` 的理由）。

    ⚠️ 精度口径（2026-08-11，TODO #56）：**参与判定（阈值比较/信号生成）的
    调用方一律传 `digits=2`** —— 2026-08-07 已定「判定精度 = 显示精度」
    （v0.36；`b1_thresholds.change_in_range` 内部也是 round-2），判定用
    round-4 或 raw 会让边界随价位漂（50.00→49.00 在 raw 下是 −2.0000000000000018）。
    默认 4 位只留给研究/显示场景。

    统一口径记录（2026-08-11，TODO #56 保留项整改收口，owner 拍板）：
    **判定路径 round-2 已全仓统一** —— `technical_monitor` 的小阴/大阴/反转K
    判定链、`enrich_candidates._close_ret_pct` 的 20 日相对强度、海外双生产者
    （`overseas_market_collector` / `tdx_ext_quotes`）、A50-CNH 显示
    （`collect_incremental_market`）全部收口到 round-2；研究侧
    `backtest_factors` 的判定路径（中大阳/大阴、成本区逃脱）对齐 live，
    **统计路径（收益率、回撤、特征落盘）保持 raw** —— 判定要可比、统计要
    保真，两者分离是有意原则。边界效应：判定边界在 ±0.005% 尾差带内移动
    （如 raw −2.0000000001 原在 [-2,0) 半开区间外，round-2 后 −2.0 在内），
    属口径变更，已记录于 CHANGELOG v0.43。
    """
    if b in (None, 0) or a is None:
        return default
    v = (a / b - 1) * 100
    return v if digits is None else round(v, digits)


def ma(close: pd.Series, n: int) -> pd.Series:
    """简单移动均线（**全项目唯一写法**，v0.621）：``close.rolling(n).mean()``，前 n−1 根 NaN。"""
    return close.rolling(n).mean()


def candle_body(open_, close):
    """K 线实体（价差，非百分比；v0.621 唯一写法）：``|收 − 开|``。"""
    return abs(close - open_)


def body_pct(open_, close):
    """实体幅度 %（相对开盘，v0.621 唯一写法）：``|收 / 开 − 1| × 100``；开盘为 0 的守卫由调用方按原样保留。"""
    return abs(close / open_ - 1) * 100


def upper_shadow(open_, high, close):
    """上影线（价差；v0.621 唯一写法）：``高 − max(收, 开)``（参数顺序同原内联，NaN 行为不变）。"""
    return high - max(close, open_)


def _cross_pair(b, i: int) -> tuple[Any, Any]:
    return (b, b) if np.isscalar(b) else (b[i - 1], b[i])


def cross_up(a, b, i: int = -1) -> bool:
    """第 i 根 a 上穿 b（金叉 / 突破，v0.621 唯一写法）：前一根 a ≤ b 且当根 a > b。a 为可位置索引的数组，b 为数组或阈值。
    v0.622（owner 2026-11-30「上穿条件统一」）：周线 180 均线突破、资金占比穿越阈值也走这里。"""
    bp, bc = _cross_pair(b, i)
    return bool(a[i - 1] <= bp and a[i] > bc)


def cross_down(a, b, i: int = -1) -> bool:
    """第 i 根 a 下穿 b（死叉 / 跌破，v0.621 唯一写法）：前一根 a ≥ b 且当根 a < b；b 为数组或阈值。"""
    bp, bc = _cross_pair(b, i)
    return bool(a[i - 1] >= bp and a[i] < bc)


BIG_BEAR_DROP_PCT = 4.0  # 大阴线：跌幅 ≥ 4%，所有板块一样（owner 2026-11-30）


def is_big_bear(open_, close, prev_close) -> bool:
    """大阴线（**全项目唯一判定**，v0.618，owner 2026-11-30「用跌幅 ≥ 4%」）：阴线（收 < 开）且跌幅 ≥ ``BIG_BEAR_DROP_PCT``，
    跌幅按判定精度 round-2（同 ``pct_change(digits=2)``）。前收为 0 / 缺失 ⇒ False。
    🔄 停用 s_shape 惩罚腿的「跌幅 ≥ 涨跌幅制度 × 0.5」（主板 5%、创业 / 科创 10%）。"""
    chg = pct_change(close, prev_close, digits=2)
    return bool(chg is not None and close < open_ and chg <= -BIG_BEAR_DROP_PCT)


def kdj_series(
    df: pd.DataFrame,
    *,
    n: int = J_N,
    m1: int = J_M1,
    m2: int = J_M2,
    fill_na: Optional[float] = None,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """返回 `(K, D, J)` 三条序列。

    需要 K/D 的调用方（如 `technical_monitor.kdj` 要输出 k/d 字段）用这个，
    只要 J 的用 `j_series`。**两者共用同一段计算**，不会因为「只暴露 J」
    而逼调用方自己再算一遍 K/D —— 那正是重复实现的起点。
    """
    c = df["close"].astype(float)
    low_n = df["low"].astype(float).rolling(n).min()
    high_n = df["high"].astype(float).rolling(n).max()
    rng = (high_n - low_n).replace(0, np.nan)
    rsv = (c - low_n) / rng * 100
    rsv = rsv.replace([np.inf, -np.inf], np.nan)
    if fill_na is not None:
        rsv = rsv.fillna(fill_na)
    k = rsv.ewm(com=m1 - 1, adjust=False).mean()
    d = k.ewm(com=m2 - 1, adjust=False).mean()
    return k, d, 3 * k - 2 * d


def j_series(
    df: pd.DataFrame,
    *,
    n: int = J_N,
    m1: int = J_M1,
    m2: int = J_M2,
    fill_na: Optional[float] = None,
) -> pd.Series:
    """KDJ 的 J 序列：`RSV → K(EWM) → D(EWM) → J = 3K − 2D`。

    ``fill_na``：``None``（默认）保持 NaN；给数值则在 RSV 层填充
    （`factors/b1_pullback_fit` 传 50.0，即"数据不足按中性处理"）。

    ⚠️ **零振幅要先变 NaN 再决定怎么填**。`high == low`（一字板/停牌）时
    `(close-low)/(high-low)` 是 0/0：不先 replace 会得到 inf/NaN 混杂，
    而 inf 进了 EWM 会把后续所有值污染成 NaN —— 那是"一根一字板毁掉整条 J 序列"。
    """
    return kdj_series(df, n=n, m1=m1, m2=m2, fill_na=fill_na)[2]


def bbi_series(close: pd.Series) -> pd.Series:
    """BBI = (MA3 + MA6 + MA12 + MA24) / 4。

    B1 的移动止盈与持仓状态都建立在它上面（`bbi_above`、连破 N 日清仓），
    所以它必须在 live 选股链、研究回测器、持仓状态机三处完全一致。
    """
    c = close.astype(float)
    return cast(pd.Series, sum(c.rolling(k).mean() for k in (3, 6, 12, 24))) / 4


def atr_series(df: pd.DataFrame, *, n: int = 14) -> pd.Series:
    """Wilder ATR（平均真实波幅）序列。

    TR = max(high−low, |high−prev_close|, |low−prev_close|)（首根无前收，TR=high−low）；
    首个 ATR 取**前 n 根 TR 的算术平均**（位于第 n−1 根，之前的为 NaN——历史不足
    不调小窗口硬算），之后按 Wilder 平滑 `ATR_t = (ATR_{t−1}×(n−1) + TR_t) / n`。

    2026-08-12 新增（TODO #20）：供 `backtest_factors` 的 ATR 止损余量用——
    tick 固定金额余量把「价格水平」混进风险量（5 元股 3 tick=0.6%、50 元股
    =0.06%，R10 §tick_buffer 设计问题），ATR 让余量在不同价位/波动率的票上
    是同一个风险单位。
    """
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    prev_close = df["close"].astype(float).shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    tr.iloc[0] = float(high.iloc[0] - low.iloc[0])  # 首根无前收
    values = tr.to_numpy()
    out = np.full(len(values), np.nan)
    if len(values) >= n:
        out[n - 1] = float(np.mean(values[:n]))  # Wilder 种子：前 n 根算术平均
        for i in range(n, len(values)):
            out[i] = (out[i - 1] * (n - 1) + values[i]) / n
    return pd.Series(out, index=df.index)


def dks_series(
    close: pd.Series, windows: tuple[int, ...] = DKS_MA_WINDOWS
) -> pd.Series:
    """DKS（知行多空线）= (MA14+MA28+MA57+MA114)/4。

        2026-08-06 收敛第 3 份重复指标（前两个是 J 与 BBI）。此前有两处：
        · `screening/enrich_candidates.dks_series` —— docstring 自称「**唯一实现**」，
          并记录了它当初就是为了收敛 `technical_monitor.zhixing_state` 才建的
        · `factors/b1_dual_factor._dks_series` —— **但这份它没收进去**

    ⇒ 「唯一实现」的声明与事实不符，而两份实测逐点相同（尚未发散）。
        移到这里后才真的唯一，并顺带**断开一处循环依赖**：
        `factors/perfect_b1_fit` 需要 DKS，若从 `enrich_candidates` 取就成了
        factors → screening → factors 的环。
    """
    c = close.astype(float)
    return cast(pd.Series, sum(c.rolling(w).mean() for w in windows)) / len(windows)


def qsx_series(close: pd.Series) -> pd.Series:
    """QSX 知行短期趋势线 = EMA(EMA(CLOSE,10),10)（序列级**唯一实现**）。

    2026-08-09 收敛：同一公式此前有三份（本文件 `zhixing_state` 内联、
    `factors/b1_dual_factor._qsx_series`、`factors/distribution` 内联），
    实测逐位相同（max diff = 0.0），趁未发散合并。
    """
    c = close.astype(float)
    return ema(ema(c, 10), 10)


def macd_series(
    close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """返回 `(dif, dea, hist)` 三条序列（序列级**唯一实现**）。

    hist 为**中式 ×2 口径** ``(dif - dea) * 2``，与 `macd()` 末根字典一致。
    ⚠️ 只要 `dif - dea`（×1）的调用方（如 `backtest_factors._macd_hist`）
    取本函数的 dif/dea 自行相减，**不得再写一份 EMA**。
    """
    c = close.astype(float)
    dif = ema(c, fast) - ema(c, slow)
    dea = ema(dif, signal)
    return dif, dea, (dif - dea) * 2


# ══════════════════════════════════════════════════════════════════════════
# 以下 7 个函数 2026-08-07 从 `market_timing/technical_monitor.py` 下移。
#
# 为什么必须下移（架构审查实测）：technical_monitor 在 market_timing/（**决策层**），
# 552 行、17 个顶层函数，但**只有这 7 个被模块外使用**，且全部被
# `factors/`（因子层，本该是底层）与 `screening/` 调用 —— 底层依赖决策层，
# 是分层反转。后果是 import 任一因子都会拖进整个持仓状态机及其依赖。
#
# 它们与上面的 `*_series` 函数的分工：
#   `*_series`（kdj_series / bbi_series / dks_series / qsx_series / macd_series / j_series）
#       → 返回**序列**，供需要逐 bar 计算的回测与因子用
#   下面这些（kdj / macd / bbi_state / zhixing_state）
#       → 返回**最新一根的字典 + 状态文本**，供报告与状态机用
# 两层都要留：前者是数据，后者是对数据的分类判断。
# ══════════════════════════════════════════════════════════════════════════


def ema(s: pd.Series, span: int) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    if df.empty:
        return df
    x = (
        df.set_index("date")
        .resample(rule)
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "amount": "sum",
                "volume": "sum",
            }
        )
        .dropna()
        .reset_index()
    )
    return x


def kdj(df: pd.DataFrame, n=9, m1=3, m2=3) -> dict[str, Any]:
    if len(df) < n + 3:
        return {"available": False}
    # J 用共享实现（2026-08-06 收敛第 4 份重复）。`fill_na=50` 保留本模块原行为。
    # ⚠️ 为什么要和 live 选股链共用：同一只票可能同时被 enrich_candidates（选股）
    # 与本模块（持仓状态机）评估 —— 两边算出不同的 J，就会出现
    # 「选股说 J<13 可进，持仓说 J 不低」这类无法解释的矛盾。
    k, d, j = kdj_series(df, n=n, m1=m1, m2=m2, fill_na=50.0)
    jv = float(j.iloc[-1])
    if jv < 13:
        state = "低位调整到位观察"
    elif jv > 90:
        state = "高位过热"
    elif j.iloc[-1] > j.iloc[-2] and jv < 30:
        state = "低位拐头"
    else:
        state = "中性"
    return {
        "available": True,
        "k": round(float(k.iloc[-1]), 4),
        "d": round(float(d.iloc[-1]), 4),
        "j": round(jv, 4),
        "j_prev": round(float(j.iloc[-2]), 4),
        "golden_cross": cross_up(k.to_numpy(), d.to_numpy()),
        "death_cross": cross_down(k.to_numpy(), d.to_numpy()),
        "state": state,
    }


def macd(df: pd.DataFrame) -> dict[str, Any]:
    if len(df) < 35:
        return {"available": False}
    dif, dea, hist = macd_series(df["close"])  # 序列级唯一实现（hist 为中式 ×2）
    return {
        "available": True,
        "dif": round(float(dif.iloc[-1]), 4),
        "dea": round(float(dea.iloc[-1]), 4),
        "hist": round(float(hist.iloc[-1]), 4),
        "hist_prev": round(float(hist.iloc[-2]), 4),
        "hist_direction": "扩张" if hist.iloc[-1] > hist.iloc[-2] else "收缩",
        "golden_cross": bool(
            dif.iloc[-2] <= dea.iloc[-2] and dif.iloc[-1] > dea.iloc[-1]
        ),
        "death_cross": bool(
            dif.iloc[-2] >= dea.iloc[-2] and dif.iloc[-1] < dea.iloc[-1]
        ),
    }


def bbi_state(df: pd.DataFrame) -> dict[str, Any]:
    """Return the standard TDX BBI state used by the B1 holding rules."""
    if len(df) < 24:
        return {"available": False, "reason": "少于24根K线"}
    close = df["close"]
    bbi = bbi_series(close)
    valid = bbi.notna()
    if not valid.any():
        return {"available": False, "reason": "BBI无法计算"}

    c = float(close.iloc[-1])
    value = float(bbi.iloc[-1])
    below = close < bbi
    consecutive_below = 0
    for is_below in reversed(below.tolist()):
        if not is_below:
            break
        consecutive_below += 1

    distance_pct = (c / value - 1) * 100 if value else None
    return {
        "available": True,
        "formula": "(MA3+MA6+MA12+MA24)/4",
        "value": round(value, 4),
        "close_above": bool(c >= value),
        "distance_pct": round(distance_pct, 4) if distance_pct is not None else None,
        "consecutive_closes_below": consecutive_below,
        "previous_close_above": bool(close.iloc[-2] >= bbi.iloc[-2])
        if len(df) >= 25
        else None,
    }


def zhixing_state(
    df: pd.DataFrame, m1: int = 14, m2: int = 28, m3: int = 57, m4: int = 114
) -> dict[str, Any]:
    """知行趋势线（通达信 ZSDKX）：快线 QSX 上穿慢线 DKS 为多头/金叉。

    - QSX = EMA(EMA(CLOSE,10),10)（短期趋势线，图上白线）。
    - DKS = (MA(CLOSE,m1)+MA(CLOSE,m2)+MA(CLOSE,m3)+MA(CLOSE,m4))/4（多空线，图上黄线）。
    - 多头状态 QSX>DKS；金叉=QSX 由下向上穿越 DKS 当日。
    - 辅助：MA1=MA(CLOSE,60)、MA2=EMA(CLOSE,13)。
    需 >= m4 根 K 线才能计算 DKS，否则 available=False。
    """
    if len(df) < m4:
        return {"available": False, "reason": f"少于{m4}根K线，DKS(MA{m4})无法计算"}
    close = df["close"].astype(float).reset_index(drop=True)
    qsx = qsx_series(close)  # 2026-08-09 起走序列级唯一实现
    dks = dks_series(close, (m1, m2, m3, m4))  # 同上（原内联四均线均值）
    valid = qsx.notna() & dks.notna()
    if not valid.any():
        return {"available": False, "reason": "QSX/DKS 无有效值"}
    gt = (qsx > dks) & valid
    prev_gt = gt.shift(1, fill_value=False)
    cross_up = gt & (~prev_gt) & valid.shift(1, fill_value=False)
    idxs = [i for i, v in enumerate(cross_up.tolist()) if v]
    days_since = (len(close) - 1 - idxs[-1]) if idxs else None
    qsx_last = float(qsx.iloc[-1])
    dks_last = float(dks.iloc[-1])
    c = float(close.iloc[-1])
    ma1 = float(ma(close, 60).iloc[-1]) if len(close) >= 60 else None
    ma2 = float(ema(close, 13).iloc[-1])
    return {
        "available": True,
        "qsx": round(qsx_last, 4),
        "dks": round(dks_last, 4),
        "qsx_gt_dks": bool(qsx_last > dks_last),
        "golden_cross_today": bool(cross_up.iloc[-1]),
        "days_since_golden_cross": days_since,
        "close_above_qsx": bool(c >= qsx_last),
        # 2026-08-14（v0.58）：补上「股价 vs DKS」——配合 qsx_gt_dks/close_above_qsx
        # 可区分知行三态：骑线（C≥QSX>DKS）/ 回踩区（QSX>C≥DKS）/ 破位（C<DKS）。
        "close_above_dks": bool(c >= dks_last),
        "ma1_ma60": round(ma1, 4) if ma1 is not None else None,
        "ma2_ema13": round(ma2, 4),
        "params": {"m1": m1, "m2": m2, "m3": m3, "m4": m4},
    }


def vol_ma_prev(vol, t: int, window: int = 5) -> float:
    """第 t 根之前 ``window`` 根的均量（不含 t；不足用已有的；没有 ⇒ 0.0）——「量比」分母的**全项目唯一实现**（v0.595）。"""
    import numpy as np  # noqa: PLC0415

    base = np.asarray(vol[max(0, t - window) : t], dtype=float)
    return float(base.mean()) if len(base) else 0.0


def vol_ratio(vol, t: int, window: int = 5) -> Optional[float]:
    """量比 = 第 t 根量 / 前 ``window`` 根均量（``vol_ma_prev``）；分母为 0 ⇒ None。"""
    base = vol_ma_prev(vol, t, window)
    return float(vol[t] / base) if base else None


def candle_side(
    o: float, c: float, prev_c: Optional[float] = None, zone: Optional[str] = None
) -> int:
    """K 线阴阳（**全项目唯一判定**，v0.593，owner 2026-11-24 / 11-25）：+1 阳、−1 阴、0 平。

    - 收 > 开 ⇒ 阳；收 < 开 ⇒ 阴；
    - **假阴真阳**（收 < 开 但 收 > 前收）：``zone="bottom"``（底部区间）算阳，``"top"`` 或未给区间算阴（owner：底部算阳量、顶部算阴量）；
    - 收 = 开（一字板 / 十字星）：按前收定（收 > 前收 ⇒ 阳，如一字涨停；收 < 前收 ⇒ 阴），没有前收 ⇒ 0。
    ``zone`` 由 ``b1_structure.price_zone`` 给（走势三态 + N 结构）。假阳真阴（收 > 开 但 收 < 前收）owner 未定，按阳。"""
    if c > o:
        return 1
    if c < o:
        if zone == "bottom" and prev_c is not None and c > prev_c:
            return 1
        return -1
    if prev_c is None or c == prev_c:
        return 0
    return 1 if c > prev_c else -1


def candle_sides(open_, close, zone: Optional[str] = None) -> list[int]:
    """``candle_side`` 的序列版（第 0 根没有前收）。"""
    return [
        candle_side(
            float(open_[i]), float(close[i]), float(close[i - 1]) if i else None, zone
        )
        for i in range(len(close))
    ]


def price_limit_from(code: str, max_abs_chg_20d: Optional[float]) -> int:
    """涨跌停幅度（v0.590，owner 2026-11-25 统一）：有代码 ⇒ 只看前缀（``code_utils.price_limit_pct``，唯一来源）；
    没有代码才看行情：近 20 日最大涨跌幅 > 11% ⇒ 20，否则 10。
    🔄 停用行情自纠：主板一个涨停（+10%）就 > 9.9 被升成 20%，近 20 日平静（≤5.2%）被降成 ST 5%——
    挖掘段 B J<13 样本点里主板票 24% 被判 20%、50% 被判 5%，持仓「中大阳 / 中大阴」门槛（限幅 / 2）因此在 2.5%~10% 之间乱跳。
    ST（5%）只能看名称，行情推不出，不再推断。"""
    if str(code or "").strip():
        return int(price_limit_pct(code))
    return 20 if (max_abs_chg_20d is not None and max_abs_chg_20d > 11.0) else 10


def _infer_price_limit(code: str, df: pd.DataFrame) -> int:
    """涨跌停幅度（见 ``price_limit_from``）。"""
    mx = None
    if not str(code or "").strip() and len(df) >= 20:
        changes = (df["close"] / df["close"].shift(1) - 1).abs() * 100
        mx = float(changes.tail(20).dropna().max())
    return price_limit_from(code, mx)
