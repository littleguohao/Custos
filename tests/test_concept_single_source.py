# -*- coding: utf-8 -*-
"""形态概念唯一实现（owner 2026-11-25「同一件事不要搞好几套实现」）。

登记表 ``REGISTRY`` = 概念 → 唯一实现（文件, 函数）；文档侧同表见 ``governance/strategy/_factors/README.md``
「概念唯一实现」节。本文件钉三件事：

1. 登记的唯一实现都存在；
2. 生产代码（core / pipeline / datasource）里，名字像这些概念的函数只能是登记的唯一实现或 ``ALLOWED`` 里
   写明理由的委托 / 消费方——新写一份同类实现即红（确属新概念：先登记再写）；
3. 不能写死涨停阈值、不能在 indicators.py 之外算 EMA / MACD；原始阴阳比较、原始量比分母**只减不增**。
"""

from __future__ import annotations

import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src" / "custos"
PROD = [ROOT / "core", ROOT / "pipeline", ROOT / "datasource"]

REGISTRY = {
    "走势三态（N 结构推出）": ("core/factors/b1_structure.py", "check_swing_state"),
    "MACD 平台点（平台顶 H / 平台底 L）": (
        "core/factors/b1_structure.py",
        "macd_platform_segments",
    ),
    "走势用的平台点窗口（近 120 根）": (
        "core/factors/b1_structure.py",
        "platform_window",
    ),
    "上涨段 / 回调段": ("core/factors/b1_structure.py", "rally_segment"),
    "价格区间（顶部 / 底部）": ("core/factors/b1_structure.py", "price_zone"),
    "顶部 / 次高点放量阴线": ("core/factors/distribution.py", "top_bear_bars"),
    "MACD 背离 / 三打白骨精": (
        "core/factors/macd_technics.py",
        "macd_divergence_v2_arrays",
    ),
    "涨停": ("core/code_utils.py", "is_limit_up"),
    "涨跌停幅度": ("core/code_utils.py", "price_limit_pct"),
    "K 线阴阳（假阴真阳按区间）": ("core/indicators.py", "candle_side"),
    "量比（量 / 前 N 日均量）": ("core/indicators.py", "vol_ratio"),
    "MACD 序列": ("core/indicators.py", "macd_series"),
    "EMA": ("core/indicators.py", "ema"),
    "大阴线（跌幅 ≥ 4%）": ("core/indicators.py", "is_big_bear"),
    # v0.621（owner 2026-11-30「合并」）
    "收盘均线 MA": ("core/indicators.py", "ma"),
    "涨跌幅（百分数）": ("core/indicators.py", "pct_change"),
    "K 线实体": ("core/indicators.py", "candle_body"),
    "上影线": ("core/indicators.py", "upper_shadow"),
    "上穿（金叉）": ("core/indicators.py", "cross_up"),
    "下穿（死叉）": ("core/indicators.py", "cross_down"),
    "去后缀裸码": ("core/code_utils.py", "bare_code"),
    "6 位代码": ("core/code_utils.py", "code6_of"),
    "读 JSON（缺失 / 损坏 ⇒ 默认值）": ("core/paths.py", "read_json_or"),
    "append-only 台账每日快照": ("core/paths.py", "backup_ledger_daily"),
    "JSONL 去重合并写": ("core/paths.py", "merge_write_jsonl"),
    "TDX 失败重建连接重试": ("core/net_retry.py", "call_with_reconnect"),
    "投资账本数值校验": ("datasource/tzzb_trades.py", "finite_number"),
    "交易日": ("core/runtime_guards.py", "trading_day_status"),
    # v0.624（owner 2026-11-30「再看看还有哪些重复逻辑」）
    "逐行读 JSONL": ("core/paths.py", "iter_jsonl"),
    # v0.625（owner 2026-11-30「读写 JSON 都按建议统一」）
    "读 JSON（缺失 / 损坏都抛）": ("core/paths.py", "read_json_strict"),
    "读 JSON（缺失 ⇒ 默认，损坏 ⇒ 抛）": ("core/paths.py", "read_json"),
    "写 JSON（allow_nan=False）": ("core/paths.py", "write_json"),
    "原子写 JSON": ("core/paths.py", "write_json_atomic"),
    "表格 NaN ⇒ null": ("core/paths.py", "json_nan_to_none"),
    # v0.627（owner 2026-11-30「可统一的全部统一」）
    "追加 JSONL": ("core/paths.py", "append_jsonl"),
    "整份重写 JSONL": ("core/paths.py", "write_jsonl_atomic"),
    "持仓快照路径": ("core/paths.py", "positions_file"),
    "0AMV 台账路径": ("core/paths.py", "amv_ledger_file"),
    "交易日历缓存路径": ("core/paths.py", "calendar_cache_file"),
    "0AMV 台账 confirmed 读取": (
        "pipeline/market_timing/amv_context.py",
        "ledger_confirmed",
    ),
    # v0.628
    "0AMV 当日分区": ("pipeline/market_timing/amv_state.py", "daily_zone"),
    # v0.634
    "财联社限流识别": ("datasource/kimiwork_data.py", "cls_rate_limited"),
    "RSS 采集日志路径": ("core/paths.py", "rss_collection_log_file"),
    "0AMV 粘滞状态转移": ("pipeline/market_timing/amv_state.py", "sticky_state"),
    "北京时间当前时刻": ("core/paths.py", "cn_now"),
    "stage 输出末行": ("core/pipeline_kit.py", "last_line"),
    "跑 stage 并记计时日志": ("core/pipeline_kit.py", "run_and_log"),
    "定点小数文本": ("core/fmt.py", "num_text"),
    "带符号定点小数文本": ("core/fmt.py", "signed_num_text"),
    "板块名称表（不可用 ⇒ 空）": (
        "datasource/local_tdx/tq_sector.py",
        "load_sector_names_or_empty",
    ),
    "OHLCV 数组": ("core/factors/_util.py", "ohlcv_arrays"),
    "A 股个股资格": ("core/code_utils.py", "is_ashare_stock"),
    # v0.635（TODO #138）
    "港股持仓识别": ("core/code_utils.py", "is_hk_position"),
    "港股展示代码": ("core/code_utils.py", "hk_display_code"),
    "交易所识别": ("core/code_utils.py", "market_of"),
    "可空有限数值解析": ("core/code_utils.py", "fnum"),
    "最新 TQ 板块映射读取": (
        "datasource/local_tdx/tq_sector.py",
        "latest_tq_sector_map",
    ),
    "数值权重覆盖": ("core/pipeline_kit.py", "resolve_numeric_weights"),
    "东财分页完整性": ("datasource/eastmoney_pagination.py", "page_done"),
}

NAME_PAT = re.compile(
    r"swing|pivot|fractal|rally_seg|limit_up|platform_seg|divergence|n_structure|price_zone"
    r"|candle_side|vol_ratio|vol_ma_prev|top_bear|price_limit|trend_state|big_bear|large_bear"
    r"|is_ashare_stock|is_bj|market_of|to_float|latest_tq_sector_map"
    r"|resolve_(numeric|capital|tech)_weights|page_done"
    r"|backup_ledger|merge_write|reconnect|client_call|client_retry|strip_suffix|code6|load_json"
    r"|cross_up|cross_down|golden|death_cross|candle_body|upper_shadow|trading_day"
    r"|jsonl|last_line|run_stage|sector_name|num_text|_number\b",
    re.I,
)

# 名字像、但不是另一份实现的函数（委托 / 包装 / 消费方 / 不同概念），逐个写理由
ALLOWED = {
    # v0.624 合并后留下的委托 / 不同概念
    (
        "core/factors/sector_mainstream.py",
        "sector_name",
    ): "板块代码 → 名称查表，不读名称文件",
    ("core/pipeline_kit.py", "run_stage"): "stage 子进程执行器（run_and_log 的下层）",
    ("core/pipeline_kit.py", "run_stage_quiet"): "stage 子进程执行器（静默版）",
    (
        "datasource/local_tdx/tq_sector.py",
        "load_sector_names",
    ): "名称文件解析本体（会抛错；load_sector_names_or_empty 包它）",
    (
        "pipeline/screening/enrich_candidates.py",
        "sector_name_matches",
    ): "板块名匹配，不读名称表",
    (
        "pipeline/close_review/holdout_tracking.py",
        "_load_jsonl",
    ): "调 iter_jsonl，只留 dict 行",
    (
        "pipeline/run_1700.py",
        "_run_stage",
    ): "委托 pipeline_kit.run_and_log（传本模块 _stage，测试 patch 点）",
    (
        "pipeline/run_1800.py",
        "_run_stage",
    ): "main 内闭包，委托 pipeline_kit.run_and_log（传本模块 _stage）",
    ("pipeline/close_review/holding_bbi.py", "_number"): "委托 fmt.num_text",
    (
        "pipeline/close_review/holding_bbi.py",
        "_signed_number",
    ): "委托 fmt.signed_num_text",
    (
        "pipeline/market_timing/sector_daily_rank.py",
        "_load_sector_name_map",
    ): "委托 tq_sector.load_sector_names_or_empty（带 WARN）",
    (
        "pipeline/close_review/final_close_review.py",
        "_sector_name_map",
    ): "委托 tq_sector.load_sector_names_or_empty（测试 patch 点）",
    ("datasource/tzzb_trades.py", "_number"): "账本字段取值，委托 finite_number",
    (
        "core/paths.py",
        "_jsonl_line",
    ): "append_jsonl / write_jsonl_atomic 共用的单行序列化（allow_nan=False）",
    ("datasource/tzzb_account.py", "_number"): "账本项目取值，委托 finite_number",
    (
        "pipeline/close_review/weekly_review.py",
        "_load_daily_review_json",
    ): "按新旧落点依次找单日复盘 JSON，不是 JSONL",
    (
        "core/factors/b2_surge_factor.py",
        "_b2_upper_shadow",
    ): "冲刺 B2 的无上影线腿，调 candle_body / upper_shadow",
    (
        "pipeline/close_review/holdout_tracking.py",
        "_load_jsonl",
    ): "JSONL 读松（坏行跳过），与读单个 JSON 不是一回事",
    (
        "pipeline/close_review/weekly_review.py",
        "next_trading_day",
    ): "周报内闭包：查 trading_days_of_week 的结果表往后找",
    # v0.621 合并后留下的委托（保留原名：模块内调用点 / 测试 patch 点 / 连接卫生钉测的标志名）
    (
        "pipeline/holdings/plan_shadow_ledger.py",
        "_backup_ledger_daily",
    ): "委托 paths.backup_ledger_daily（文案「plan 影子台账」）",
    (
        "pipeline/market_timing/amv_state.py",
        "_backup_ledger_daily",
    ): "委托 paths.backup_ledger_daily（调用时读 LEDGER）",
    (
        "datasource/local_tdx/fetch_pit_financials.py",
        "merge_write",
    ): "委托 paths.merge_write_jsonl（键 code/report_date/notice_date）",
    (
        "datasource/local_tdx/fetch_market_cap.py",
        "merge_write",
    ): "委托 paths.merge_write_jsonl（键 code/observed_on）",
    (
        "datasource/collect/collect_holding_quotes.py",
        "_client_call",
    ): "委托 net_retry.call_with_reconnect（本模块 _get_client）",
    (
        "datasource/local_tdx/local_tdx_data.py",
        "_with_client_retry",
    ): "委托 net_retry.call_with_reconnect（LocalTdxError from last）",
    (
        "datasource/local_tdx/local_tdx_data.py",
        "_strip_suffix",
    ): "委托 code6_of（保留模块内名）",
    (
        "pipeline/screening/formula_screen.py",
        "_strip_suffix",
    ): "委托 code6_of（保留模块内名）",
    (
        "core/factors/qn_kdj_neg_day.py",
        "_find_death_cross",
    ): "往回找最近一次死叉，逐根调 cross_down",
    ("core/factors/qn_kdj_neg_day.py", "_kd20_golden"): "KD20 金叉腿，调 cross_up",
    (
        "core/factors/ignition.py",
        "zx_recent_golden",
    ): "消费 zhixing_state.days_since_golden_cross，不重算",
    (
        "core/runtime_guards.py",
        "previous_confirmed_trading_day",
    ): "逐日调 trading_day_status 往回找",
    (
        "core/pipeline_kit.py",
        "check_trading_day",
    ): "runner 日历门，消费 trading_day_status",
    (
        "pipeline/close_review/weekly_review.py",
        "trading_days_of_week",
    ): "逐日调 trading_day_status（base 注入路径）",
    (
        "pipeline/close_review/weekly_review.py",
        "_trading_days_and_reviews",
    ): "消费 trading_days_of_week",
    (
        "pipeline/market_timing/sector_daily_rank.py",
        "_calendar_days",
    ): "自然日序列，不判交易日",
    ("datasource/trading_calendar.py", "calendar_days"): "自然日序列，不判交易日",
    ("core/indicators.py", "vol_ma_prev"): "量比分母（vol_ratio 的一半）",
    (
        "core/indicators.py",
        "price_limit_from",
    ): "涨跌停幅度：有代码委托 price_limit_pct，无代码才看行情",
    ("core/indicators.py", "_infer_price_limit"): "price_limit_from 的 df 包装",
    (
        "core/factors/wave_type.py",
        "_find_rally_segment",
    ): "委托 rally_segment（保留旧 tuple 返回形状）",
    (
        "core/factors/wave_type.py",
        "_limit_up_run",
    ): "冲刺波段内最长连板：逐根调 is_limit_up",
    (
        "core/factors/wave_type.py",
        "_top_vol_ratio",
    ): "冲刺波：高点前后最大量 / 段前均量（不分阴阳），不是顶部放量阴线",
    (
        "core/factors/wave_type.py",
        "_second_start_swing",
    ): "二次启动：段前摆动幅度（量比 / 涨幅读数），不找高低点",
    ("core/factors/distribution.py", "_vol_ratio5"): "委托 vol_ratio",
    (
        "core/factors/distribution.py",
        "check_top_bear_volume",
    ): "top_bear_bars 的「只报最近一根」包装",
    (
        "core/factors/b1_structure.py",
        "_top_bears_since",
    ): "委托 top_bear_bars（同层惰性导入）",
    (
        "core/factors/bottom_patterns.py",
        "_wbot_leg_macd_divergence",
    ): "委托 macd_divergence_v2_arrays",
    ("core/factors/qn_adx_extreme.py", "_divergence"): "委托 macd_divergence_v2_arrays",
    (
        "core/factors/macd_technics.py",
        "check_macd_divergence_v2",
    ): "macd_divergence_v2_arrays 的 df 包装",
    (
        "core/factors/rsi_state.py",
        "rsi_divergence",
    ): "RSI 背离（另一指标，价格新低对 RSI），不是 MACD 背离",
    (
        "core/factors/s_shape.py",
        "compute_pivot",
    ): "S 打分的枢轴 = 窗口最高价阻力位（evidence_only），不是平台点",
    ("core/factors/s_shape.py", "_pivot_at"): "compute_pivot 的预计算旁路",
    (
        "core/factors/s_shape.py",
        "check_pocket_pivot",
    ): "口袋支点（放量阳线量 > 近 10 日最大阴量），不是高低点",
    (
        "pipeline/market_timing/technical_monitor.py",
        "trend_state",
    ): "持仓趋势：取 check_swing_state 的当前态 + 均线展示",
    (
        "datasource/local_tdx/local_tdx_data.py",
        "_is_ashare_stock_file",
    ): "vipdoc 目录语境：委托 ASHARE_STOCK_PREFIXES",
    (
        "datasource/local_tdx/local_tdx_data.py",
        "_is_bj_code",
    ): "交易所识别：委托 market_of",
    ("pipeline/screening/formula_screen.py", "_is_bj"): "委托 market_of",
    ("pipeline/screening/manual_pools.py", "_is_bj"): "显式市场适配后委托 market_of",
    ("datasource/refresh_market_indices.py", "to_float"): "委托 fnum",
    (
        "pipeline/market_timing/market_timing_collector.py",
        "to_float",
    ): "委托 fnum",
    (
        "pipeline/screening/enrich_candidates.py",
        "latest_tq_sector_map",
    ): "容错门面：委托 tq_sector.latest_tq_sector_map(strict=False)",
    (
        "pipeline/market_timing/theme_tracker_report.py",
        "latest_tq_sector_map",
    ): "严格门面：委托 tq_sector.latest_tq_sector_map(strict=True)",
    (
        "core/factors/capital_intent.py",
        "resolve_capital_weights",
    ): "资金意图默认表门面：委托 resolve_numeric_weights",
    (
        "pipeline/screening/score_candidates.py",
        "resolve_tech_weights",
    ): "技术分默认表门面：委托 resolve_numeric_weights",
    (
        "datasource/local_tdx/fetch_market_cap.py",
        "_page_done",
    ): "原参数顺序门面：委托 eastmoney_pagination.page_done",
    (
        "datasource/local_tdx/fetch_pit_financials.py",
        "_page_done",
    ): "原参数顺序门面：委托 eastmoney_pagination.page_done",
}

# 只减不增（v0.596 基线）。新代码请调 indicators.candle_side / vol_ratio；数字变小时把这里改小。
RAW_YIN_MAX = 26  # (close|c)[..] <|>|<=|>= (open|o|opn)[..]：K 线形态类（阳包阴、线上阴线、平台公式 C<O）按实体，暂留
RAW_VOL_MA5_MAX = 3  # vol[..-5..].mean() / [-6:-1].mean()：enrich / technical_monitor 的 pandas 口径与 s_shape 一处
RAW_YIN = re.compile(r"(close|c)\[[^\]]+\]\s*[<>]=?\s*(open_?|o|opn)\[")
RAW_VR = re.compile(
    r"vol\w*\[[^\]\n]*-\s*5\s*:[^\]\n]*\]\.mean\(\)|\[-6:-1\]\.mean\(\)"
)


RAW_MA_MAX = 6  # .rolling(N).mean()（indicators.py 之外）：剩下的是量均线、典型价均线等非收盘 MA，只减不增（v0.621）
RAW_MA = re.compile(r"\.rolling\(\s*\w+\s*\)\.mean\(\)")
# 内联日涨跌幅 close[t] / close[t−1] − 1：剩下的没有「前收为 0」守卫（b1_dual_factor、b2 ×2、wave_type、hot_sectors），合并会改 0 前收时的行为；只减不增（v0.621）
RAW_CHG_MAX = 0  # v0.622 owner「涨跌幅统一」：日涨跌幅全部走 indicators.pct_change
RAW_CHG = re.compile(
    r"\b(close|c)\[(-1|\w+)\]\s*/\s*(close|c)\[(-2|\w+ - 1)\]\s*-\s*1\b"
)
RAW_BODY = re.compile(
    r"abs\(\s*close(\[[^\]]+\])?\s*/\s*open_?(\[[^\]]+\])?\s*-\s*1\s*\)"
)


def _files():
    return [p for r in PROD for p in r.rglob("*.py") if "__pycache__" not in p.parts]


def _rel(p):
    # 注册表 / 白名单统一用 POSIX 相对路径；Windows 的 str(Path) 会返回反斜杠。
    return p.relative_to(ROOT).as_posix()


def test_rel_uses_posix_separators_on_every_platform():
    """v0.597：Windows 也不得把反斜杠带进 REGISTRY / ALLOWED 比较。"""
    assert _rel(ROOT / "core" / "code_utils.py") == "core/code_utils.py"


def _defs():
    for p in _files():
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield _rel(p), n.name


def test_registry_targets_exist():
    have = set(_defs())
    missing = [
        f"{c}: {f}.{fn}" for c, (f, fn) in REGISTRY.items() if (f, fn) not in have
    ]
    assert not missing, "登记的唯一实现不存在：\n  " + "\n  ".join(missing)


def test_no_second_implementation():
    canon = set(REGISTRY.values())
    extra = sorted(
        f"{f}:{fn}"
        for f, fn in _defs()
        if NAME_PAT.search(fn) and (f, fn) not in canon and (f, fn) not in ALLOWED
    )
    assert not extra, (
        "同类概念已有唯一实现（见本文件 REGISTRY / _factors/README「概念唯一实现」），不要另写一份：\n  "
        + "\n  ".join(extra)
        + "\n确属新概念：先在 REGISTRY 登记；只是委托 / 消费方：加进 ALLOWED 并写理由。"
    )


def test_allowed_entries_still_exist():
    have = set(_defs())
    stale = sorted(f"{f}:{fn}" for f, fn in ALLOWED if (f, fn) not in have)
    assert not stale, "ALLOWED 里的函数已删除，请同步移除：\n  " + "\n  ".join(stale)


def test_no_hardcoded_limit_up_threshold():
    bad = []
    for p in _files():
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if (
                isinstance(n, ast.Constant)
                and isinstance(n.value, float)
                and n.value in (9.8, 9.9, 9.95, 19.8, 19.9, 29.8, 29.9)
            ):
                bad.append(f"{_rel(p)}:{n.lineno} {n.value}")
    assert not bad, (
        "涨停判定走 code_utils.is_limit_up，不要写死阈值：\n  " + "\n  ".join(bad)
    )


def test_ema_and_macd_only_in_indicators():
    bad = []
    for p in _files():
        if _rel(p) == "core/indicators.py":
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
            if line.strip().startswith("#"):
                continue
            if re.search(r"\.ewm\(|ema\([^)]*,\s*12\)\s*-\s*ema\(", line):
                bad.append(f"{_rel(p)}:{i} {line.strip()[:60]}")
    assert not bad, (
        "EMA / MACD 只在 indicators.py 算（ema / macd_series）：\n  " + "\n  ".join(bad)
    )


def _count(pat):
    n = 0
    for p in _files():
        for line in p.read_text(encoding="utf-8").split("\n"):
            if not line.strip().startswith("#") and pat.search(line):
                n += 1
    return n


def test_raw_candle_compare_only_decreases():
    n = _count(RAW_YIN)
    assert n <= RAW_YIN_MAX, (
        f"原始阴阳比较 {n} 处 > 基线 {RAW_YIN_MAX}：新代码请调 indicators.candle_side"
    )


def test_raw_vol_ma5_only_decreases():
    n = _count(RAW_VR)
    assert n <= RAW_VOL_MA5_MAX, (
        f"原始量比分母 {n} 处 > 基线 {RAW_VOL_MA5_MAX}：新代码请调 indicators.vol_ratio / vol_ma_prev"
    )


def test_big_bear_drop_4pct_all_boards_v0618():
    """owner 2026-11-30「大阴线用跌幅 ≥ 4%」：所有板块同一门槛；须为阴线；round-2 判定精度。"""
    from custos.core.indicators import BIG_BEAR_DROP_PCT, is_big_bear

    assert BIG_BEAR_DROP_PCT == 4.0
    assert is_big_bear(10.5, 9.6, 10.0)  # 跌 4%，阴线
    assert not is_big_bear(9.5, 9.61, 10.0)  # 跌 3.9%
    assert not is_big_bear(9.0, 9.5, 10.0)  # 跌 5% 但收 > 开（假阴真阳另论）
    assert is_big_bear(10.0, 9.6004, 10.0)  # −3.996% round-2 = −4.00
    assert not is_big_bear(10.0, 9.0, 0.0)


def _count_outside(pat, skip=("core/indicators.py",)):
    n = 0
    for p in _files():
        if _rel(p) in skip:
            continue
        for line in p.read_text(encoding="utf-8").split("\n"):
            if not line.strip().startswith("#") and pat.search(line):
                n += 1
    return n


def test_raw_ma_and_change_only_decrease_v0621():
    """owner 2026-11-30「合并」：收盘均线走 indicators.ma、日涨跌幅走 indicators.pct_change；内联写法只减不增。"""
    n = _count_outside(RAW_MA)
    assert n <= RAW_MA_MAX, (
        f"indicators.py 之外 .rolling(N).mean() {n} 处 > 基线 {RAW_MA_MAX}：收盘均线请调 indicators.ma"
    )
    m = _count_outside(RAW_CHG)
    assert m <= RAW_CHG_MAX, (
        f"内联涨跌幅 {m} 处 > 基线 {RAW_CHG_MAX}：请调 indicators.pct_change"
    )
    b = _count_outside(RAW_BODY)
    assert b == 0, f"内联实体幅度 {b} 处：请调 indicators.body_pct"


def test_shared_helpers_bitwise_semantics_v0621():
    import numpy as np

    from custos.core.indicators import (
        body_pct,
        candle_body,
        cross_down,
        cross_up,
        ma,
        pct_change,
        upper_shadow,
    )

    assert pct_change(10.5, 10.0, digits=None) == (10.5 / 10.0 - 1) * 100
    assert pct_change(1.0, 0.0, digits=None, default=0.0) == 0.0
    assert pct_change(1.0, 0.0, digits=None) is None and pct_change(10.5, 10.0) == 5.0
    assert candle_body(10.0, 9.0) == 1.0 and upper_shadow(10.0, 10.5, 9.0) == 0.5
    assert body_pct(10.0, 9.0) == abs(9.0 / 10.0 - 1) * 100
    assert cross_up(np.array([1, 2.0]), np.array([1.5, 1.5])) and not cross_up(
        np.array([2, 3.0]), np.array([1, 1.0])
    )
    assert cross_down(np.array([2, 1.0]), np.array([1.5, 1.5]))
    import pandas as pd

    c = pd.Series([1.0, 2, 3, 4])
    assert ma(c, 2).equals(c.rolling(2).mean())


RAW_CODE = re.compile(
    r"zfill\(\s*6\s*\)|\.split\(\s*[\"']\.[\"']\s*\)\s*\[\s*0\s*\]|\.str\.split\(\s*[\"']\.[\"']\s*\)\.str\[0\]"
)
RAW_CROSS = re.compile(
    r"\[\s*(-\s*2|i\s*-\s*1)\s*\]\s*[<>]=?\s*\w+\s*\[\s*(-\s*2|i\s*-\s*1)\s*\]\s*and\s*\w+\s*\[\s*(-\s*1|i)\s*\]\s*[<>]"
)


def test_code_and_cross_single_writing_v0622():
    """owner 2026-11-30「代码规范化写法统一」「上穿条件统一」：手写的 split(".")[0] / zfill(6) 与内联上穿 / 下穿在 code_utils / indicators 之外为 0。"""
    skip = ("core/code_utils.py", "core/indicators.py")
    assert _count_outside(RAW_CODE, skip) == 0, (
        "代码规范化请调 code_utils.bare_code / code6_of"
    )
    assert _count_outside(RAW_CROSS, skip) == 0, (
        "上穿 / 下穿请调 indicators.cross_up / cross_down"
    )


def test_code6_of_semantics_v0622():
    from custos.core.code_utils import bare_code, code6_of

    got = [
        code6_of(x)
        for x in (
            "600000.SH",
            "SH600000",
            600000,
            "1.0",
            " 2158 ",
            None,
            float("nan"),
            "",
            "abc",
        )
    ]
    assert got == ["600000", "600000", "600000", "000001", "002158", "", "", "", "ABC"]
    assert bare_code(" 880431.sh") == "880431" and bare_code(None) == ""


def test_cross_with_threshold_v0622():
    import numpy as np

    from custos.core.indicators import cross_down, cross_up

    fr = np.array([0.4, 0.6, 0.5])
    assert cross_up(fr, 0.5, 1) and not cross_up(fr, 0.5, 2) and cross_down(fr, 0.55, 2)
    wc, m = np.array([9.0, 10.0]), np.array([10.0, 10.0])
    assert not cross_up(
        wc, m
    )  # 前周 < 线、当周 = 线：v0.622 起不算上穿（🔄 原「当周 ≥ 线」算）


RAW_JSONL = re.compile(r"json\.loads\(\s*(line|ln)\s*\)")
RAW_TZ = re.compile(
    r"ZoneInfo\(\s*[\"']Asia/Shanghai|timezone\(\s*timedelta\(\s*hours\s*=\s*8|datetime\.now\(\s*(timezone\.utc)?\s*\)\.astimezone\("
)


def test_jsonl_and_clock_single_writing_v0624():
    """owner 2026-11-30「再看看还有哪些重复逻辑」：逐行 json.loads 只在 paths.iter_jsonl；北京时区 / 本机时钟只在 paths。"""
    skip = ("core/paths.py",)
    # amv_context.ledger_confirmed 解析调用方已读出的行（纯函数，坏行与坏字段在同一个 try 里跳过），不读文件
    jsonl_skip = skip + ("pipeline/market_timing/amv_context.py",)
    assert _count_outside(RAW_JSONL, jsonl_skip) == 0, (
        "逐行读 JSONL 请调 paths.iter_jsonl"
    )
    assert _count_outside(RAW_TZ, skip) == 0, (
        "北京时区请用 paths.CN_TZ，当前时刻请用 paths.cn_now"
    )


def test_iter_jsonl_semantics_v0624(tmp_path):
    import pytest

    from custos.core.paths import iter_jsonl

    p = tmp_path / "x.jsonl"
    p.write_text(
        '{"a": 1}\n\n  \n{bad\n[1, 2]\n{"b": "x\u2028y"}\r\n', encoding="utf-8"
    )
    bad = []
    assert list(iter_jsonl(p, on_bad=bad.append)) == [
        {"a": 1},
        [1, 2],
        {"b": "x\u2028y"},
    ]
    assert bad == ["{bad"]
    with pytest.raises(ValueError):
        list(iter_jsonl(p, strict=True))
    assert list(iter_jsonl(tmp_path / "missing.jsonl")) == []


def _json_rw_sites():
    """paths 之外手写的 json.loads(X.read_text()) / json.load / X.write_text(json.dumps()) / json.dump。"""

    def is_attr(n, name):
        return (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == name
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id in ("json", "_json")
        )

    out = []
    for p in _files():
        rel = _rel(p)
        if rel in ("core/paths.py", "core/code_freeze.py"):
            # code_freeze 是自举模块：在冻结生效前导入 paths 会让 paths 绕开代码冻结
            continue
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            a = n.args[0] if isinstance(n, ast.Call) and n.args else None
            if (
                is_attr(n, "loads")
                and isinstance(a, ast.Call)
                and getattr(a.func, "attr", "") == "read_text"
            ):
                out.append(f"{rel}:{n.lineno} 读")
            elif is_attr(n, "load") or is_attr(n, "dump"):
                out.append(f"{rel}:{n.lineno} {n.func.attr}")
            elif (
                isinstance(n, ast.Call)
                and getattr(n.func, "attr", "") == "write_text"
                and a is not None
                and is_attr(a, "dumps")
            ):
                out.append(f"{rel}:{n.lineno} 写")
    return out


def test_json_read_write_single_source_v0625():
    """读 JSON 只用 read_json_strict / read_json / read_json_or，写只用 write_json / write_json_atomic（allow_nan=False）。"""
    bad = _json_rw_sites()
    assert not bad, "读写 JSON 请走 core/paths 的统一函数：\n  " + "\n  ".join(bad)


def test_json_read_write_semantics_v0625(tmp_path):
    import pytest

    from custos.core.paths import (
        read_json,
        read_json_or,
        read_json_strict,
        write_json,
        write_json_atomic,
    )

    ok, bad, bom, miss = (
        tmp_path / n for n in ("ok.json", "bad.json", "bom.json", "miss.json")
    )
    ok.write_text('{"a": 1}', encoding="utf-8")
    bad.write_text("{bad", encoding="utf-8")
    bom.write_bytes(b"\xef\xbb\xbf[1]")
    assert (
        read_json_strict(ok)
        == read_json(ok, None)
        == read_json_or(ok, None)
        == {"a": 1}
    )
    assert read_json_strict(bom) == read_json(bom, 0) == read_json_or(bom, 0) == [1]
    with pytest.raises(OSError):
        read_json_strict(miss)
    with pytest.raises(ValueError):
        read_json_strict(bad)
    with pytest.raises(ValueError):
        read_json(bad, {})
    assert (
        read_json(miss, {}) == {}
        and read_json_or(miss, 7) == 7
        and read_json_or(bad, 7) == 7
    )
    with pytest.raises(ValueError):
        write_json(tmp_path / "n.json", {"x": float("nan")})
    write_json(
        tmp_path / "t.json",
        {"x": float("nan"), "y": [float("inf"), 1.5]},
        nan_as_null=True,
    )
    assert read_json_strict(tmp_path / "t.json") == {"x": None, "y": [None, 1.5]}
    write_json_atomic(tmp_path / "c.json", {"k": "中"}, indent=None)
    assert (tmp_path / "c.json").read_text(encoding="utf-8") == '{"k": "中"}'


_WRITE_ATTRS = {"write", "write_text", "write_bytes", "writelines"}


def _dumps_to_file_sites():
    """v0.627：v0.625 的钉测只认 ``write_text(json.dumps(...))``，漏了「dumps 结果拼 \\n」「交给自写 writer」
    「encode 后 write_bytes」「append 进行列表再写」等写法。这里按「dumps 的结果最终进了文件」判。"""
    out = []
    for p in _files():
        rel = _rel(p)
        if rel in ("core/paths.py", "core/code_freeze.py"):
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
        for n in ast.walk(tree):
            if not (
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr == "dumps"
                and isinstance(n.func.value, ast.Name)
                and n.func.value.id in ("json", "_json")
            ):
                continue
            up, stmt = parent.get(n), n
            while stmt in parent and not isinstance(stmt, ast.stmt):
                stmt = parent[stmt]
            func = stmt
            while func in parent and not isinstance(
                func, (ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                func = parent[func]
            calls = {
                getattr(c.func, "attr", getattr(c.func, "id", ""))
                for c in ast.walk(stmt)
                if isinstance(c, ast.Call)
            }
            reason = None
            if calls & (_WRITE_ATTRS | {"_write_atomic"}):
                reason = "同一语句写文件"
            elif isinstance(up, ast.BinOp) and isinstance(up.op, ast.Add):
                reason = "拼接换行（JSONL 行）"
            elif isinstance(up, ast.Call) and getattr(up.func, "attr", "") == "append":
                reason = "进行列表"
            elif (
                isinstance(up, ast.Attribute)
                and up.attr == "encode"
                and isinstance(stmt, ast.Assign)
            ):
                names = {t.id for t in stmt.targets if isinstance(t, ast.Name)}
                for c in ast.walk(func):
                    if (
                        isinstance(c, ast.Call)
                        and getattr(c.func, "attr", "") == "write_bytes"
                        and any(
                            isinstance(a, ast.Name) and a.id in names for a in c.args
                        )
                    ):
                        reason = "encode 后 write_bytes"
            if reason:
                out.append(f"{rel}:{n.lineno} {reason}")
    return out


def test_json_dumps_never_hand_written_to_file_v0627():
    """JSON / JSONL 落盘只走 write_json / write_json_atomic / append_jsonl / write_jsonl_atomic（都 allow_nan=False）。"""
    bad = _dumps_to_file_sites()
    assert not bad, "JSON 落盘请走 core/paths 的统一函数：\n  " + "\n  ".join(bad)


def test_no_hand_opened_append_v0627():
    """追加写只有 ``paths.append_jsonl`` 一处 ``open("a")``（行尾统一 \\n、整批序列化后再写）。"""
    bad = []
    for p in _files():
        rel = _rel(p)
        if rel == "core/paths.py":
            continue
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if (
                isinstance(n, ast.Call)
                and getattr(n.func, "attr", getattr(n.func, "id", "")) == "open"
                and any(
                    isinstance(a, ast.Constant) and a.value in ("a", "ab", "a+")
                    for a in n.args
                )
            ):
                bad.append(f"{rel}:{n.lineno}")
    assert not bad, "追加写请走 paths.append_jsonl：\n  " + "\n  ".join(bad)


_DATA_FILENAMES = {
    "current_positions.json",
    "0amv_observations.jsonl",
    "CN_TRADING_CALENDAR.json",
    "CN_TRADING_CALENDAR_CACHE.json",
    # v0.674（TODO #137）
    "master_trade_ledger.csv",
    "position_confirmations.json",
    "position_plans.json",
    "plan_shadow_observations.jsonl",
}


def test_data_filenames_defined_once_v0627():
    """持仓快照 / 0AMV 台账 / 交易日历这几个文件名只在 paths 里拼路径（研究侧也算）。"""
    roots = list(PROD) + [ROOT / "research"]
    bad = []
    for r in roots:
        for p in r.rglob("*.py"):
            if "__pycache__" in p.parts or _rel(p) == "core/paths.py":
                continue
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
                    for side in (n.left, n.right):
                        if (
                            isinstance(side, ast.Constant)
                            and side.value in _DATA_FILENAMES
                        ):
                            bad.append(f"{_rel(p)}:{n.lineno} {side.value}")
    assert not bad, (
        "请用 paths.positions_file / amv_ledger_file / calendar_cache_file / CALENDAR_FILE / master_ledger_file / "
        "position_confirmations_file / position_plans_file / plan_shadow_ledger_file：\n  "
        + "\n  ".join(bad)
    )


def test_jsonl_writers_semantics_v0627(tmp_path):
    import pytest

    from custos.core.paths import append_jsonl, iter_jsonl, write_jsonl_atomic

    f = tmp_path / "x.jsonl"
    append_jsonl(f, [{"a": 1}, {"b": "中\u2028"}])
    append_jsonl(f, [])
    assert f.read_bytes().count(b"\n") == 2 and b"\r" not in f.read_bytes()
    with pytest.raises(ValueError):
        append_jsonl(f, [{"ok": 1}, {"bad": float("nan")}])
    assert list(iter_jsonl(f)) == [
        {"a": 1},
        {"b": "中\u2028"},
    ]  # 有一条写不出 ⇒ 整批不写
    write_jsonl_atomic(f, [{"k": 1, "v": [1, 2]}], compact=True)
    assert f.read_text(encoding="utf-8") == '{"k":1,"v":[1,2]}\n'
    assert not (tmp_path / "x.jsonl.tmp").exists()


def test_amv_thresholds_compared_only_in_amv_state_v0628():
    """0AMV 阈值比较（> AMV_LONG_PCT / < AMV_SHORT_PCT）只在 amv_state 一处；研究侧也算。"""
    bad = []
    for r in list(PROD) + [ROOT / "research"]:
        for p in r.rglob("*.py"):
            if (
                "__pycache__" in p.parts
                or _rel(p) == "pipeline/market_timing/amv_state.py"
            ):
                continue
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Compare) and any(
                    isinstance(op, (ast.Gt, ast.Lt, ast.GtE, ast.LtE)) for op in n.ops
                ):
                    names = {
                        getattr(x, "id", getattr(x, "attr", None))
                        for x in [n.left, *n.comparators]
                    }
                    if names & {"AMV_LONG_PCT", "AMV_SHORT_PCT"}:
                        bad.append(f"{_rel(p)}:{n.lineno}")
                    # v0.632：写死的 -2.3（及与 amv 同句的 4）也算——v0.628 的钉测只认常量名，
                    # 漏了 merge_incremental_market 的字面量副本（coder v0.630 发现）
                    consts = []
                    for x in [n.left, *n.comparators]:
                        if isinstance(x, ast.Constant) and isinstance(
                            x.value, (int, float)
                        ):
                            consts.append(float(x.value))
                        elif (
                            isinstance(x, ast.UnaryOp)
                            and isinstance(x.op, ast.USub)
                            and isinstance(x.operand, ast.Constant)
                            and isinstance(x.operand.value, (int, float))
                        ):
                            consts.append(-float(x.operand.value))
                    text = ast.unparse(n).lower()
                    if -2.3 in consts or (4.0 in consts and "amv" in text):
                        bad.append(f"{_rel(p)}:{n.lineno} 字面量阈值")
    assert not bad, (
        "0AMV 分区请调 amv_state.daily_zone / sticky_state：\n  " + "\n  ".join(bad)
    )


def test_amv_zone_semantics_v0628():
    from custos.pipeline.market_timing.amv_state import daily_zone, sticky_state

    assert [daily_zone(v) for v in (4.0, 4.01, -2.3, -2.31, 0, None)] == [
        "中性",
        "做多",
        "中性",
        "空头",
        "中性",
        None,
    ]
    assert sticky_state("空头", 3.9) == "空头" and sticky_state("空头", 4.1) == "做多"
    assert sticky_state("做多", None) == "做多" and sticky_state("中性", -3) == "空头"


def test_amv_placeholder_delegates_daily_zone_v0630(monkeypatch):
    """临时占位不得再写一份数值阈值：替换唯一分区函数后，结果必须随之变化。"""
    from custos.pipeline.market_timing import amv_state
    from custos.pipeline.market_timing import merge_incremental_market as mim

    monkeypatch.setattr(amv_state, "daily_zone", lambda _value: "空头")
    assert mim._placeholder_effective_state(0.0, "做多") == "空头"

    monkeypatch.setattr(amv_state, "daily_zone", lambda _value: "中性")
    assert mim._placeholder_effective_state(0.0, "空头") == "空头"
    assert mim._placeholder_effective_state(0.0, "") == "未知"
