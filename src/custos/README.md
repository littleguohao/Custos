# src 工具层

策略团队确定性脚本目录：数据采集、指标计算、报告渲染全部由本目录脚本完成；LLM 只在研究侧参与因子研究（`research/evolution/`，口径见根 README 核心原则），live 链路零 LLM。

原则:

- 所有路径统一从 `core/paths.py` 导入,不硬编码。
- 运行时数据统一写入仓库根 `data/`，临时 / 中间产物进 `artifacts/cache/`，日志进 `artifacts/logs/`，正式报告进 `artifacts/reports/`（路径常量都在 `core/paths.py`）。
- 四个现行时点 runner(`pipeline/run_0850/0905/1700/1800`)是唯一调度入口,共享行为收敛到 `core/pipeline_kit.py`；14:45 历史代码已于 v0.616 删除，历史报告保留。

## Kimi Work 数据源运行配置

内置数据源由 `KIMI_WORK_PYTHON` 指向的、已安装 `agent-gw` 的托管 Python 执行；项目 `.venv`
不新增依赖。默认路径仅适用于生产机：`E:\KimiData\daimon-share\daimon\runtime\python\.venv\Scripts\python.exe`。
其他机器必须设置 `KIMI_WORK_PYTHON`，否则不会使用系统 Python 猜测路径。插件输出统一指定到
`artifacts/cache/kimiwork/`，是否实际落盘由插件决定；解析直接消费 `files[].content`。
自然语言妙想接口只用于影子对账，live 个股资金流使用 push2，A50/CNH 使用 Wind 固定指标。

## 目录结构（2026-08-11 归堆）

```
src/
├── core/                  # L0 基建 + L2 因子/台账
│   ├── paths.py           # 全仓路径常量（唯一来源）
│   ├── pipeline_kit.py    # runner 共享件:run_stage、交易日历门、md 摘要
│   ├── indicators.py      # 有公认定义的技术指标的唯一实现（J 值/BBI/MACD/振幅…）
│   ├── code_utils.py / fmt.py / net_retry.py
│   ├── contracts.py       # 产物 schema 唯一来源（零内部依赖）
│   ├── runtime_guards.py / runtime_gate.py   # P0 运行时守卫 + 门控 CLI
│   ├── b1_thresholds.py / report_audit.py / exit_rules.py / factor_versions.py
│   ├── code_freeze.py     # 研究长跑代码冻结（stdlib-only）
│   ├── positions_history.py  # 持仓快照历史归档（#49；写方在 trades/，读方在 news/rss_filter）
│   ├── factors/           # L2 可复用因子（选股/研究共用,见 governance/strategy/_factors/）
│   └── trades/            # L2 交易台账同步与标准化、增量台账、持仓对账
├── datasource/            # L1 数据采集与刷新（只许依赖 L0/L1）
│   ├── trading_calendar.py  # A 股交易日历刷新与查询（TDX JSON-RPC）
│   ├── collect/           # 采集:持仓/指数报价、增量行情、资金流、在线行情
│   ├── local_tdx/         # 本地通达信数据封装（见 local_tdx/README.md）
│   ├── kimiwork_data.py / kimiwork_agent_gw.py  # 内置 Yahoo/东财/Wind/CLS 适配
│   ├── news/              # RSS 新闻采集与过滤、盘前情报 schema、盘后摘要
│   ├── breadth_basis.py   # 涨跌家数口径真值来源
│   ├── refresh_eod_klines.py / refresh_market_indices.py  # EOD/指数刷新
│   ├── sync_compass_amv.py / tdx_ext_quotes.py / overseas_market_collector.py
│   ├── tzzb_trades.py / tzzb_account.py   # 投资账本成交 / 权益快照（MCP 直连）
│   ├── eastmoney_pagination.py           # 东财分页完整性（唯一实现）
├── pipeline/              # L3 生产 + L4 编排
│   ├── run_0850.py ~ run_1800.py   # 现行四时点入口（不含 1445）
│   ├── daily_pipeline.py  # 日终完整管线（0905/1700 的部分阶段复用）
│   ├── daily_report.py    # 从 ChiefDecision 渲染统一日报
│   ├── generate_risk_and_sectors.py / feishu_report_publisher.py
│   ├── screening/         # 每日选股链（公式初筛→充实→打分→表格,
│   │                      #  见 governance/contracts/SCREENING_WORKFLOW.md）
│   ├── market_timing/     # 市场择时评分、0AMV 状态机、板块映射、技术监控、主题跟踪
│   ├── holdings/          # 持仓侧:持仓状态机、持仓技术分析、组合复盘
│   └── close_review/      # 盘后终审、执行对账、周复盘、MFE/MAE
└── research/              # L4 研究回测与分析（只读管线数据,不触碰 live 链）
```

## 分层与依赖方向

数字越小越底层；同层互相依赖允许，**下层不得依赖上层**（`tests/test_architecture_layers.py`
强制，AST 依赖图 + 无环 + 同名唯一性）。

- **L0** `core/` 顶层：`paths` `code_utils` `indicators` `contracts` `pipeline_kit`
  `runtime_guards` `runtime_gate` `b1_thresholds` `report_audit` `positions_history` `factor_versions`
  `fmt` `net_retry` `exit_rules` `code_freeze`
- **L1** `datasource/`：采集与数据刷新。L2/L3 不得被它 import
- **L2** `core/factors/` `core/trades/`：因子实现全项目唯一一份（因子 + 注册表）
- **L3** `pipeline/` 四个 stage 包：`screening/` `market_timing/` `holdings/` `close_review/`
- **L4** `pipeline/` 顶层 runner 与 `research/`：研究依赖生产（回测跑生产的因子与打分），反向为 0

四条硬约束，都有测试守着：

- **路径只在 `core/paths.py` 定义一次** —— 不要自己拼 `BASE / "governance" / ...`
- **有公认定义的指标只在 `core/indicators.py`**（RSI / MACD / 振幅 / KDJ …）——
  因子自己的打分逻辑留在因子里，判据是「是否存在口径选择」
- **产物 schema 在 `core/contracts.py`**，生产者落盘前 `require(...)`；
  治理层 `.md` 不参与执行、会漂移，**字段级真相以代码为准**
- **同名模块全仓唯一** —— import 一律包式（`from custos.xxx import ...`），由可编辑安装解析；sys.path 注入机制已删除（阶段 4b），同名仍会让读者与工具歧义

## 子包职责

- `datasource/collect/` — `collect_holding_quotes`(持仓+指数报价)、`collect_incremental_market`(A50/CNH/涨跌停梯队等)、`collect_fund_flow`(个股 push2 主源；妙想仅影子对账，行业/概念仍走东财 push2)、`online_quotes`(域B独立在线行情,不依赖TDX)。
- `datasource/`（顶层）— 数据刷新类：`refresh_eod_klines`/`refresh_market_indices`（EOD 与指数）、`sync_compass_amv`（指南针 0AMV 历史研究/回填，不进 1700 live）、`tdx_ext_quotes`/`overseas_market_collector`（海外市场）、`breadth_basis`（涨跌家数真值）、`trading_calendar`（交易日历）、`tzzb_trades` / `tzzb_account`（投资账本成交、权益快照与日净值）、`eastmoney_pagination`（东财分页完整性）。2026-08-11 从 market_timing 迁入：它们只依赖 L0/L1，是数据层不是择时。`kimiwork_data`/`kimiwork_agent_gw` 统一封装内置 Yahoo、东财、Wind、CLS，托管 Python 调用，项目环境不新增依赖。
- `datasource/local_tdx/` — 本地通达信数据封装(tq_http 快照、指南针 AMV、板块)，另含 `wdz_history`：微盛 WDZ 历史五分钟线只读按需加载与 60 分钟合成，`minute_bars`：60 分钟时段划分与通达信 `.lc5` 读取；详见 `local_tdx/README.md`。
- `datasource/news/` — `rss_collector`/`rss_filter`/盘前情报 schema/盘后新闻摘要。财联社 code=26 限流按 20s / 40s 退避，每次采集全页共享 2 次重试；0905 / 1700 报告读取采集日志，失败时明示窗口不完整，不把缺数写成无新增。`us_market_news` 复用 normalized 新闻，为两份报告提供「美股重要动态」：聚焦 AI 产业（芯片 / 算力 / 存储 / 云与大模型）与 AI+（机器人 / 自动驾驶 / AI 软件，以及 AI 赋能的医疗医药、生物、科研、能源制造、金融、消费传媒），排除期货、概念股、A 股港股台股与券商目标价；同公司同类消息 30 分钟内跨源合并；不新增网络或 LLM 调用，生成异常只在本节写明。
- `pipeline/close_review/us_ai_event_window`（v0.676，TODO #139）— 1700「美股 AI 事件 × A 股异动」节与 append-only 台账 `data/news/us_ai_event_windows.jsonl`：读 `us_market_news` 的 AI 产业 / AI+ 候选（最多 50 条）、板块日榜、板块成分与本地日线；`--backfill --start --end [--fetch-cls]` 回填（同一套 run_day，读数只用截至当日的 K 线）。
- 生产调研究 CLI 的登记例外（v0.678，TODO #135）：`close_review/trade_cf_section`（`trade_counterfactual`）与 `close_review/holdout_tracking`（`pick_practice report`、`plan_shadow_review`）以子进程调用，只服务周 / 月报附录、fail-soft；清单由架构测试钉死，见 AGENTS §2。
- `pipeline/market_timing/` — 择时评分、AMV/0AMV 状态机、技术监控、主题跟踪等。
- `pipeline/screening/` — 每日选股链:`formula_screen`(TQ 公式初筛)、`enrich_candidates`(模式识别)、`score_candidates`(共振打分分层)、`candidate_table`(备选表格);18:00 独立链(run_1800.py)运行,与两份日报（0905 / 1700）分离,TdxW 未运行时干净降级。
- `pipeline/holdings/` — `b1_holding_state`(持仓状态机)、持仓技术分析、组合复盘报告。
- `pipeline/close_review/` — 盘后执行对账与终审、周 / 月复盘、持仓 BBI 分析、`calc_mfe_mae`(持仓 MFE/MAE)；14:45 代码已删除，历史报告与台账行保留。仓位优先读取 `data/trades/account_snapshots/<date>.json`（16:50 投资账本权益快照），并核对代码/数量/市值；缺失或不一致时待确认，旧比例不得冒充有效权益。v0.704：非空快照与更早快照的总资产、总市值和持仓完全重复时判陈旧缓存，写入与 1700 读取均拒绝；周 / 月报历史核对改报出入金无法判读；v0.709 起日收益优先读 `data/trades/account_pnl/<date>.json`，缺文件才按持仓盈亏本地回放。
- `research/` — `backtest_factors`(研究回测器)、`analyze_trades`(交易复盘,手动运行)等;统一入口 `research/__main__.py`。
- `core/factors/` — 可复用因子(S 形/反转K质量/板块相位/RSI 状态/主升浪等),选股链与研究回测共用。
- `core/trades/` — 交易台账同步与标准化、增量台账、持仓对账。

## 新脚本放哪

- 定时链路的新阶段:写进 `pipeline/` 对应 stage 包,由 runner 调用;不要新增顶层 `run_*` 入口。
- 数据采集/刷新类脚本:放 `datasource/`;因子放 `core/factors/`;研究/回测类放 `research/`。
- 被 2 处以上复用的辅助函数:收敛到 `core/` 顶层共享基建(`paths` / `pipeline_kit` / `code_utils` / `net_retry`)。
- 一次性探针/草稿脚本:用完即删,不要留在本目录(历史教训:2026-07-20 清理 `test_tq_idx.py` / `test_tq_http_idx.py`)。真正的测试写进仓库根目录 `tests/`。
