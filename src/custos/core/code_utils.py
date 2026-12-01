# -*- coding: utf-8 -*-
r"""Unified stock-code normalization helpers for strategy_team.

Consolidates the four divergent code-normalization implementations found in
src/custos/core/trades/incremental_ledger.py, src/custos/core/trades/standardize_trades.py,
src/custos/pipeline/market_timing/technical_monitor.py and
src/custos/pipeline/holdings/holding_sector_mapper.py.

Semantics are locked by tests/test_pipeline_kit.py.
"""

from __future__ import annotations

import math


def clean_code(v) -> str:
    """Ledger semantics: normalize a trade code to a 6-digit zero-padded string.

    Baseline: incremental_ledger.clean_code (verbatim). Known behavior
    differences vs the standardize_trades.clean_code variant:

    - ".0" handling: this version strips every ".0" occurrence globally
      (``str.replace('.0','')``), so e.g. "10.05" -> "105" -> "000105";
      standardize_trades only strips a single trailing ".0"
      ("10.05" stays "10.05").
    - zfill condition: this version applies zfill(6) unconditionally when the
      head segment is all digits; standardize_trades only pads when
      ``len(s) < 6`` (identical result for len >= 6, since zfill is a no-op).
    - empty input: ``None``/falsy values become "" here; standardize_trades
      would stringify None to "None".
    """
    s = str(v or "").strip().replace(".0", "")
    return s.split(".")[0].zfill(6) if s.split(".")[0].isdigit() else s.split(".")[0]


def price_limit_pct(code) -> float:
    """按代码前缀推断**日涨跌幅限制**（百分数）。全项目唯一来源。

    | 板块 | 前缀 | 限制 |
    |---|---|---|
    | 科创板（含 CDR） | 688 / **689** | 20% |
    | 创业板 | 300 / 301 | 20% |
    | 北交所 | 920 / 83 / 87 / 43 | **30%** |
    | 沪深主板 | 其余 | 10% |

    ⚠️ 2026-08-07 收敛 4 份实现时发现它们**对同一输入给出不一致的答案**：

        backtest_factors._limit_pct        北交所 → 30 ✅
        reconcile_qfq._limit_pct           北交所 → 30 ✅
        technical_monitor._infer_price_limit  北交所 → **20** ⛔（且只认 920，漏 83/87/43）
        s_shape 的 fallback                   北交所 → **20** ⛔

    北交所竞价交易的涨跌幅比例是 **30%**（上市首日不设限）。写 20 的那两份是
    **live 路径**：`technical_monitor` 的结果经 `price_limit / 2` 变成
    「中大阳/中大阴门槛」，BJ 股按 20% 算出 10% 门槛（应为 15%），于是

        10~15% 的涨/跌被误判成中大阳/中大阴
          → b1_holding_state 的 `two_bull_profit_take`（P2 分批止盈）
            与 `heavy_large_bear`（P1 减仓）**在不该触发时触发**

    而 `technical_monitor` 的数据自纠只能把 10 升到 20、**永远到不了 30**，
    所以这个偏差不会被历史波动纠正回来。

    ⚠️ **为什么不含 `88` 前缀**：北交所老代码里有 88xxxx，但通达信的板块指数是
    **880xxx 系列**（本项目用它算市场宽度）。把 `88` 算进北交所会让 880863
    这类指数被判 30% 限制。`launch_point_study.BOARDS` 含 `88` 是因为它只用于
    板块归类、不参与涨跌幅判定。需要区分指数时用 `is_index()`。
    """
    raw = str(code or "").strip().upper().split(".")[0]
    if raw.startswith(("688", "689", "300", "301")):
        return 20.0
    if raw.startswith(("920", "83", "87", "43")):
        return 30.0
    return 10.0


LIMIT_UP_BAND = 0.2  # 涨停：涨幅在 限幅 ± 0.2% 之内（owner 通达信公式 ZT：ZF>9.8 AND ZF<10.2 / 19.8~20.2）


def is_limit_up(code, chg_pct: float, *, close=None, prev_close=None) -> bool:
    """涨停判定，**全项目唯一口径**（v0.590，owner 2026-11-25 通达信公式 ZT）：
    收盘 = 涨停价 ZTPRICE(前收, 限幅)，或涨幅落在 限幅 ± ``LIMIT_UP_BAND`` 之内；限幅按代码前缀（``price_limit_pct``：
    主板 10%、创业板 / 科创板 20%、北交所 30%）。🔄 停用：wave_type 写死 ≥9.8%（20cm 涨 10% 也算涨停）、QN 的 ≥ 限幅 − 0.5。"""
    lim = price_limit_pct(code)
    if close is not None and prev_close:
        zt = round(float(prev_close) * (1 + lim / 100) + 1e-9, 2)
        if abs(float(close) - zt) < 0.005:
            return True
    return bool(lim - LIMIT_UP_BAND < float(chg_pct) < lim + LIMIT_UP_BAND)


def bare_code(code) -> str:
    """去掉交易所后缀，返回裸代码：`"600000.SH"` → `"600000"`。

    ⚠️ **与 `clean_code()` 不是一回事，两个都要留**：

        bare_code("1")   → "1"        只切后缀，不补位
        clean_code("1")  → "000001"   台账语义：补足 6 位

    `bare_code` 的用途是**跨数据源对齐同一只票**（技术面表用裸码、
    chief_decision 用带后缀码，要能互相查到）。这里不能顺手改用 `clean_code`：
    补位是台账口径，对指数代码（`880863`）和潜在的非 6 位标识会改变结果，
    而这些调用点从没验证过补位是否安全。

    2026-08-07 从 6 份逐字相同的私有 `bare()` 收敛而来
    （close_review 三份 + generate_risk_and_sectors + chief_decision_report + rss_filter）。
    v0.622（owner 2026-11-30「代码规范化写法统一」）：并入 v0.621 的 ``strip_suffix``，统一为先去空白、转大写再切后缀
    （``" 880431.sh"`` → ``"880431"``；数字代码结果不变）。
    """
    return str(code or "").strip().upper().split(".")[0]


def code6_of(code) -> str:
    """6 位 A 股代码（**全项目唯一写法**，v0.622）：去后缀（``bare_code``）、去 ``SH`` / ``SZ`` / ``BJ`` 前缀，纯数字且 ≤6 位才左补 0。

    ``"600000.SH"`` / ``"SH600000"`` / ``600000`` / ``"1.0"`` → ``"600000"`` / ``"600000"`` / ``"600000"`` / ``"000001"``；
    None / NaN / 空串 ⇒ ``""``；非数字原样返回（不再补成 ``"000ABC"``）。
    🔄 取代各处手写的 ``str(x).split(".")[0].zfill(6)``、``[-6:].zfill(6)``、``pandas .str.split(".").str[0].str.zfill(6)``。
    台账语义（去 ``.0``）仍用 ``clean_code``。"""
    if code is None or (isinstance(code, float) and code != code):
        return ""
    s = bare_code(code)
    if s[:2] in ("SH", "SZ", "BJ") and s[2:].isdigit():
        s = s[2:]
    return s.zfill(6) if s.isdigit() and len(s) <= 6 else s


def is_index(code: str) -> bool:
    """代码是否为指数（而非可交易个股）。复权与 ST 判定都要靠它。

    指数**没有除权除息**，对它取权息数据是白费网络请求（880/881 系列光细分行业就有
    467 个），且拿不到数据后还要走一遍失败回退。所以复权前必须先排除指数。

    识别的代码段：
      · ``999999``          通达信上证指数
      · ``880xxx``/``881xxx``  通达信板块/细分行业统计指数
      · ``399xxx``          深证指数系列（399001 成指 / 399006 创业板指 …）
      · ``000680``/``000688``/``000300``/``000905``/``000852``/``000016``/``000010``
                            沪市指数（科创综指/科创50等；与深市个股同形，故用白名单）
      · ``899xxx``          北证指数（899050）
      · ``H`` / ``B`` 开头   通达信自定义指数

    ⚠️ 沪市指数与深市个股都是 ``000xxx``（000001 既是上证指数也是平安银行），
    无法靠前缀区分，所以这里只认常用沪指白名单 + ``.SH`` 后缀。带后缀时以后缀为准。
    """
    s = str(code).strip().upper()
    if not s:
        return False
    bare, suf = (s.rsplit(".", 1) + [""])[:2] if "." in s else (s, "")
    if bare[:1] in {"H", "B"} and not bare.isdigit():
        return True
    if not bare.isdigit():
        return False
    b = bare.zfill(6)
    if b == "999999" or b.startswith(("880", "881", "399", "899")):
        return True
    # 沪市指数白名单：与深市 000xxx 个股同形，必须靠后缀或白名单区分
    SH_INDEX = {
        "000001",
        "000010",
        "000016",
        "000300",
        "000680",
        "000688",
        "000852",
        "000903",
        "000905",
        "000906",
    }
    if b in SH_INDEX and suf == "SH":
        return True
    return False


# 沪市指数裸码白名单（单一定义处，local_tdx_data 的 SH 指数直读共用）。
# 沪市指数与深市 000xxx 个股同形（000001 既是上证指数也是平安银行）。上证指数在通达信
# 用 999999 表示，000001 按深市个股处理（与历史测试一致）；下列无歧义的常用沪市指数
# 强制 SH，否则会被 "0" 前缀误判成 SZ（2026-08-25：000688 科创50 被误读成深市个股
# sz000688，收盘 30.97/-8.64% 实际是国城矿业，不是科创50）。
# ⚠️ 碰撞（2026-08-25 排查）：白名单中多个代码同时存在深市个股
# （000010/000016/000688/000852/000903/000905/000906，sz*.day 均在 vipdoc 实测存在，
# 如 000688=国城矿业、000016=深康佳）——白名单让**裸码**永远=沪市指数，
# 个股必须显式带 .SZ 后缀（显式后缀优先级最高，不受影响）。全仓无裸码引用这些
# 个股（宇宙/持仓路径均带显式后缀），默认指指数是安全口径；新增裸码个股引用前
# 必须先改成显式后缀。
SH_INDEX_BARE = {
    "000010",
    "000016",
    "000300",
    "000680",  # 科创综指：避免 .SH 显式指数被 Reader 误路由到深市同名个股
    "000688",
    "000852",
    "000903",
    "000905",
    "000906",
}


def market_of(code: str) -> str:
    """Single source of truth for exchange classification: "SH" | "SZ" | "BJ" | "".

    Rules (applied in order):

    - Explicit suffix wins: "xxx.BJ" -> "BJ", "xxx.SH"/"xxx.SZ" likewise, even
      when the bare code's prefix heuristic would disagree (e.g. 880005.SH is an
      SH statistics index, not a BJ stock).
    - Suffix-less digit codes are zero-padded to 6 digits, then:
      - "880" -> "SH" (通达信沪市统计指数系列，必须排在 "8" 前缀之前)
      - "920" / "8" / "4" -> "BJ" (北交所)
      - "6" / "5" / "9" -> "SH"
      - "0" / "1" / "2" / "3" -> "SZ"
    - Anything else -> "".
    """
    s = str(code).strip().upper()
    if "." in s:
        suf = s.rsplit(".", 1)[1]
        return suf if suf in {"SH", "SZ", "BJ"} else ""
    if not s.isdigit():
        return ""
    s = s.zfill(6)
    # 880/881 均为通达信板块指数,同属沪市。881xxx 是 tdxzs3.cfg 里的 467 个细分行业,
    # 若漏掉会落进下面的 "8" 前缀被判成北交所,读 bj881xxx.day 得到空数据且无告警(审计 B11)。
    if s.startswith(("880", "881")):
        return "SH"
    # 沪市指数白名单（定义见本模块 SH_INDEX_BARE，2026-08-25 科创50 误读国城矿业事故）。
    if s in SH_INDEX_BARE:
        return "SH"
    if s.startswith(("920", "8", "4")):
        return "BJ"
    if s.startswith(("6", "5", "9")):
        return "SH"
    if s.startswith(("0", "1", "2", "3")):
        return "SZ"
    return ""


#: 沪深京 A 股**个股**前缀集（单一来源）——与 live 同源：口径取自
#: local_tdx_data 的 vipdoc 目录判定（sh/sz/bj 三目录文件名前缀），
#: 排除指数（000/880/399 等）/ETF（5xx/15xx）/债券/B 股（900/200）/CDR（689）。
#: 689 CDR 的涨跌幅仍由 price_limit_pct 支持；这里只界定选股与研究宇宙，保持原口径。
ASHARE_STOCK_PREFIXES = {
    "sh": ("600", "601", "603", "605", "688"),
    "sz": ("000", "001", "002", "003", "300", "301"),
    "bj": ("43", "83", "87", "88", "920"),
}


def is_ashare_stock(code: str) -> bool:
    """沪深京 A 股**个股**判定（排除指数/ETF/债券/B 股）——live 同源单源。

    显式后缀（.SH/.SZ/.BJ）按对应市场前缀集判（目录等价物）；裸码先排
    880/881（market_of 同源=沪市统计指数，不个股——北交所 88 段个股必须
    带 .BJ 后缀或 vipdoc bj 目录语境，否则按指数处理）。非 6 位数字 ⇒ False。
    """
    s = str(code).strip().upper()
    mkt = ""
    if "." in s:
        s, suf = s.rsplit(".", 1)
        mkt = suf.lower() if suf in {"SH", "SZ", "BJ"} else ""
    if not (s.isdigit() and len(s) == 6):
        return False
    if mkt:
        ps = ASHARE_STOCK_PREFIXES.get(mkt)
        return ps is not None and s.startswith(ps)
    if s.startswith(("880", "881")):
        return False
    return any(s.startswith(ps) for ps in ASHARE_STOCK_PREFIXES.values())


def _row_code_name(row: dict) -> tuple[str, str]:
    code = row.get("代码")
    if code in (None, ""):
        code = row.get("code")
    name = row.get("名称")
    if name in (None, ""):
        name = row.get("name")
    return str(code or "").strip(), str(name or "").strip()


def is_hk_position(row: dict | None) -> bool:
    """持仓 / 成交行是否港股（**全项目唯一判定**，v0.635，TODO #138）。

    依据按优先级：

    1. ``row["market"]`` 显式给定 ⇒ 等于 ``HK`` 才算港股；
    2. 原始代码带 ``.HK`` 后缀，或是 5 位纯数字（A 股都是 6 位）；
    3. 补零后的 6 位代码在 :data:`HK_LEDGER_CODES` 登记且名称一致；名称缺失时按登记判港股。
       名称与登记不同 ⇒ 是 A 股同号公司（如 002158 汉钟精机），不算港股。

    🔄 v0.635 前持仓只认显式 market 标记：清仓后再买入、Excel 灾备重建的新行没有标记，
    会被当成深市股票取到同号 A 股的价格。
    """
    if not isinstance(row, dict):
        return False
    mkt = row.get("market")
    if mkt not in (None, ""):
        return str(mkt).strip().upper() == "HK"
    raw, name = _row_code_name(row)
    head = raw.upper().split(".")[0]
    if raw.upper().endswith(".HK") or (head.isdigit() and len(head) == 5):
        return True
    code = clean_code(raw)
    if code in HK_LEDGER_CODES:
        return not name or name == HK_LEDGER_CODES[code]
    return False


def is_a_share_position(row: dict | None) -> bool:
    """持仓快照行是否属于 A 股（沪深北）标的。**A 股采集/分析链的统一过滤点。**

    背景（2026-08-28）：台账 ``current_positions.json`` 开始混入港股持仓
    （02158 医渡科技）。台账/持仓快照是**全账户事实源**，必须保留港股；
    但 A 股链路（取价、板块映射、技术监控、MFE/MAE、门禁）全部按 A 股
    代码规则取数——补零后的 ``002158`` 会被 ``market_of`` 判成深市个股
    （实际深市 002158 是汉钟精机），取到**张冠李戴的价格/K 线**且不报错。
    这些点必须在遍历持仓时跳过非 A 股行，而不是让它们带着错价混入结果。

    判定：显式 ``market`` 优先（仅 ``SH/SZ/BJ`` 算 A 股）；否则先排除港股（:func:`is_hk_position`），
    再按代码前缀 ``market_of`` 判沪深北。
    """
    if not isinstance(row, dict):
        return False
    mkt = row.get("market")
    if mkt not in (None, ""):
        return str(mkt).strip().upper() in {"SH", "SZ", "BJ"}
    if is_hk_position(row):
        return False
    raw, _name = _row_code_name(row)
    return market_of(clean_code(raw)) in {"SH", "SZ", "BJ"}


# 台账中出现过的**港股**代码（clean_code 补零为 6 位后，裸码前缀会被 market_of
# 误判为深市，见 is_a_share_position 背景）。补零后会撞 A 股同号：
#   00981 中芯国际(HK) -> 000981（A 股 000981 为山子国际/山子股份）
#   02158 医渡科技(HK) -> 002158（A 股 002158 为汉钟精机）
#   02331 李宁(HK)     -> 002331（A 股 002331 为榕基软件/卫士通系）
# 台账成交行没有 market 字段，只能按名称+代码显式登记。新增港股时在此补登记
# （1700 复盘发现投资账本快照里有未登记的 5 位港股代码时会 WARN 提示）。
HK_LEDGER_CODES = {"000981": "中芯国际", "002158": "医渡科技", "002331": "李宁"}


def is_a_share_trade_row(row: dict | None) -> bool:
    """台账**成交行**（master_trade_ledger 行，含 代码/名称）是否 A 股。

    v0.635 起与持仓行同一判定（委托 :func:`is_a_share_position`；成交行没有 ``market`` 字段，
    走港股登记表 + 代码前缀）。A 股链路（台账对账回放等）用它过滤非 A 股成交。
    """
    return is_a_share_position(row)


def hk_display_code(code) -> str:
    """港股展示代码：补零后的 6 位 → 5 位 + ``.HK``（``002158`` → ``02158.HK``）。"""
    c = clean_code(code)
    head = c[1:] if len(c) == 6 and c.startswith("0") else c
    return f"{head}.HK"


def norm_code(code: str) -> str:
    """Market-data semantics: ensure a .SH/.SZ/.BJ suffix (technical_monitor version).

    Note: holding_sector_mapper.norm_code has different semantics (6-digit
    zero-padding, no exchange suffix) and intentionally stays in its original
    file; it is NOT merged here.
    """
    s = str(code).strip().upper()
    if s.endswith((".SH", ".SZ", ".BJ")):
        return s
    market = market_of(s)
    return f"{s}.{market}" if market else s


def split_code(tdx_code: str) -> tuple[str, str]:
    """Split a tdx code into (lowercase exchange prefix, bare code).

    Verbatim from technical_monitor.split_code; relies on norm_code.
    """
    s = norm_code(tdx_code)
    code, suf = s.split(".")
    prefix = {"SH": "sh", "SZ": "sz", "BJ": "bj"}.get(suf, "")
    return prefix, code


def suffix(code: str) -> str:
    """Exchange suffix for a bare 6-digit code; delegates to market_of."""
    market = market_of(code)
    return f".{market}" if market else ""


def finite(v, d: float = 0.0) -> float:
    """转 float 并**保证结果有限**；失败 / NaN / ±inf 一律返回默认值 d。

    用于**参与计算**的场景。要区分「缺数」与「读数是 0」时用 `fnum()`。

    ⚠️ 2026-08-07 补上 `isinf`：此前只判 `isnan`，`float("inf")` 会原样返回。
    后果有两层 ——
      ① `json.dumps` 默认把它写成 `Infinity`，**这不是合法 JSON**（RFC 7159 不允许），
         严格解析器（JS `JSON.parse`、`allow_nan=False`）会拒收或崩；
      ② 它会污染一切下游算术，且不像 NaN 那样在比较中恒为 False——
         `inf > 阈值` 恒真，能把任意阈值判定骗过去。
    """
    try:
        x = float(v)
    except (TypeError, ValueError):
        return d
    return d if not math.isfinite(x) else x


def fnum(v) -> float | None:
    """转 float，失败返回 **None**。

    ⚠️ **与上面的 `finite()` 语义不同，两个都必须留**：

        finite(v, d=0.0)  失败/NaN → 返回默认值 d   —— 用于**参与计算**的场景
        fnum(v)           失败     → 返回 None      —— 用于**区分「缺数」与「读数是 0」**

    后者的必要性来自 `collect_incremental_market` 的一条教训：
    **`0.0` 是合法读数**（成交额为 0、涨跌幅为 0 都真实存在），
    所以判定必须用 `is not None` 而不能用真值判定 —— 用 `finite` 的 0.0 默认值
    会让「没取到数」和「取到 0」变得无法区分。

    2026-08-06 从 `collect_holding_quotes`（10 处调用）与
    `collect_incremental_market`（4 处）收敛而来。

    ⚠️ 2026-08-07 补上有限性判定：此前 NaN / ±inf **原样穿过**，而名字与
    `finite()` 这个兄弟都暗示它会拦。这不是理论风险，两个常见守卫都拦不住 NaN：

        _fnum(x) or 0.0          # bool(nan) 是 **True** ⇒ 得到 nan 而不是 0.0
        if v is None or v <= 0   # nan <= 0 是 **False** ⇒ NaN 当合法价格穿过

    pandas 的缺失值就是 NaN，采集层大量用它。NaN 落进 JSON 后，
    `allow_nan=False` 的写入方会直接崩，不带该参数的会写出非法 JSON。
    """
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None
