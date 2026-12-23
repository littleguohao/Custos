# AGENTS.md — Custos 协作共享认知

> 给所有在本仓库工作的 agent（含多机并行）的**最小必读**。只记两类东西：
> ① 不读代码就不知道、且**靠测试强制**的隐形纪律；② 快速定位的地图。
> 细节一律指向各目录 README/治理文档，本文件不复述（防漂移）。
> **改了本文件描述的行为时，必须同步更新本文件。**

## 0. 项目定位与核心原则

确定性脚本驱动的 A 股交易策略系统（择时/选股/持仓研判/卖出风控/总控决策/复盘）。

**核心原则：数据采集和因子计算全部由 Python 脚本完成，LLM 参与数据和消息分析、
市场信息判断、因子研究。** LLM 不进 live 交易决策与执行链路（live 零 LLM）。

核心思想：不追求胜率，追求盈亏比；杠杆加在出场与仓位管理（`README.md`、
`governance/strategy/_shared/system_principles.md`）。

## 1. 目录地图

| 路径 | 是什么 |
|---|---|
| `src/custos/core/` | L0 基建（paths/contracts/indicators/exit_rules）+ L2 因子/交易台账 |
| `src/custos/datasource/` | L1 数据采集（含 `local_tdx/` 本地通达信封装；`kimiwork_data` 统一适配内置 Yahoo/东财/Wind/CLS，个股 push2 主源、妙想仅影子） |
| `src/custos/pipeline/` | L3 四个 stage 包 + L4 四时点 runner（run_0850/0905/1700/1800） |
| `src/custos/research/` | L4 研究回测（只读管线数据，**生产永不 import 研究**，测试强制） |
| `src/custos/research/evolution/` | LLM 因子进化引擎（研究侧） |
| `governance/contracts` | 代码真读的 JSON 配置（EXIT_RULES 等）+ 工作流文档 |
| `governance/strategy` | 策略规则文档（一策略一目录 + STRATEGY_REGISTRY.json 强制登记） |
| `governance/research` | 研究单元 R1–R46（判据预注册，编号只增不复用；索引/纪律/工具目录见其 README） |
| `TODO.md` / `CHANGELOG.md` | 待办 vs 已改策略规则，两者分工严格（见 §4） |
| `tests/` | ~6600 测试，架构/契约/注册表/研究纪律全靠它强制 |

## 2. 架构分层（AST 测试强制：`tests/test_architecture_layers.py`）

```mermaid
flowchart TB
    subgraph L4["L4 · 编排与研究（叶子层）"]
        RUN["run_0850/0905/1700/1800 四时点入口<br/>+ daily_pipeline / daily_report"]
        RES["research/ 研究回测<br/>backtest_factors · strategy_grid · evolution/ · 各 study"]
    end

    subgraph L3["L3 · pipeline/ 四 stage 包"]
        SCR["screening/ 选股链<br/>公式初筛→充实→打分→候选表"]
        MKT["market_timing/ 择时评分 · AMV 状态机"]
        HLD["holdings/ b1 持仓状态机 · 技术批处理"]
        REV["close_review/ 盘后终审 · 周/月复盘 · MFE/MAE"]
    end

    subgraph L2["L2 · 领域实现"]
        FAC["core/factors/ 因子注册表<br/>（status×live_use×stage + research_ref/trajectory_ref）"]
        TRD["core/trades/ 台账标准化 · 对账 · 持仓计划"]
    end

    subgraph L1["L1 · datasource/ 采集（厂商库只许此层）"]
        TDX["local_tdx/ 通达信封装 + WDZ 只读历史源<br/>vipdoc 日线 · 权息 · 板块文件 · wdz_history"]
        COL["collect/ 持仓/指数报价 · 资金流 · 增量行情"]
        NEWS["news/ RSS 采集过滤"]
        KMI["kimiwork_data + kimiwork_agent_gw<br/>内置 Yahoo / 东财 / Wind / CLS"]
        ADP["顶层适配：trading_calendar · breadth_basis<br/>refresh_eod_klines · sync_compass_amv（仅研究/回填）等"]
    end

    subgraph L0["L0 · core/ 基建（contracts 零内部依赖）"]
        INF["paths · contracts · indicators · exit_rules · b1_thresholds"]
        KIT["pipeline_kit · fmt · net_retry · code_utils · report_audit"]
        GRD["runtime_guards / runtime_gate<br/>⚠️ 读 L3 产物形状（刻意折中，不 import）"]
    end

    RUN --> SCR
    RUN --> MKT
    RUN --> HLD
    RUN --> REV
    RES -.->|"只读复用其产物/引擎；反向 import 被测试禁止"| SCR
    SCR --> FAC
    SCR --> TDX
    MKT --> FAC
    HLD --> FAC
    HLD --> TRD
    REV -.->|"同层交叉（合规）"| HLD
    REV -.->|"同层交叉（合规）"| MKT
    FAC --> INF
    FAC --> TDX
    TRD --> INF
    TDX --> INF
    COL --> INF
    NEWS --> INF
    KMI --> INF
    COL --> KMI
    NEWS --> KMI
    ADP --> KMI
    FAC --> KIT
    SCR --> KIT
    HLD --> KIT
    MKT --> KIT
    REV --> KIT
    RUN --> GRD
```

因子包内部互赖（同层合法，注册表测试核对）：`b1_dual_factor → s_shape /
platform_pullback`、`main_rally_factor → rsi_state`、`sector_phase →
sector_mainstream`。

L0→L4 单向依赖，下层不得依赖上层；contracts.py **零内部依赖**（只许 stdlib）。
厂商库（mootdx/akshare/qlib/tqcenter…）只许 `datasource/` import（白名单钉测，
豁免集保持为空）。新增按日期命名的 JSON 产物必须在 `core/contracts.py` 建
schema 并在生产者落盘前 `require()`（豁免要登记理由），否则测试红。

**登记例外（v0.678，TODO #135，owner 2026-12-10）**：生产代码经**子进程**跑研究 CLI 只许三处——周 / 月报「操作反事实」附录调 `trade_counterfactual`，月报「holdout 跟踪」附录调 `pick_practice report` 与 `plan_shadow_review`。三者依赖研究侧逐笔重放引擎，迁到生产层等于搬回测引擎；只在周 / 月报附录里用，只读台账，失败只写一行提示，不进交易判定。清单由 `tests/test_architecture_layers.py` 钉死，新增须 owner 拍板。

两个语义注记（测试管不到、图上已标）：① `runtime_guards.py`（L0）读 L3 产物
形状——"守卫知道被守卫对象的 schema"是刻意折中；② L3 四包不是互相隔离的，
同层互 import 合法且已发生（见图注）。


## 3. 命令与环境

```bash
uv run python scripts/dev/test_affected.py   # 本地迭代默认：受影响模块 + 守卫集，跳过 slow（--with-slow 带上校准，--full 转全量）
uv run pytest -q                             # 全量（~6 分钟 / ~6600 例）；GitHub CI 双平台每个 push/PR 必跑
bash scripts/audit.sh                        # 六件套；第 0 件 ruff format --check 是唯一硬门槛
uv run --with mypy==2.4.0 mypy --config-file scripts/mypy.linux.ini src/   # 0 错基线；CI 有同名 job（ubuntu），版本与 audit.sh/ps1 三处互锚
```

- **测试分工**：本地提交前 `test_affected.py` 必须绿；全量交给 CI（ubuntu + windows），
  **CI 红必须当天修**（含 mypy job——0 错基线，任何新增 type error 即红）。conftest /
  pyproject / uv.lock / .github / tests/helpers_* 改动
  自动转全量；治理文件（governance/**、TODO/CHANGELOG/README/AGENTS、非数据 JSON）改动
  追加治理守卫集，并按「文件名出现在哪个测试里」补选。
- Python ≥3.11，依赖只有 pandas/mootdx/openpyxl/requests——**不得新增第三方依赖**
  （向量化用 numpy 等 pandas 自带物；DSL 解析用 stdlib ast，**禁止 eval/exec**）。
- 本机（dev）**无网络、无通达信数据**：测试一律合成数据注入（loader= / monkeypatch），
  conftest 已 block 部分网络、并把各台账改道 tmp。真实数据跑数只在生产机。
- **Kimi Work 托管 Python 配置**：内置数据源子进程由 `KIMI_WORK_PYTHON` 指向的、已安装
  `agent-gw` 的 Python 执行。默认值是生产机 `E:\KimiData\daimon-share\daimon\runtime\python\.venv\Scripts\python.exe`；
  其他机器必须显式设置该环境变量，不能依赖默认 Windows 路径。插件输出路径统一在
  `artifacts/cache/kimiwork/`，解析直接消费 `files[].content`。
- **投资账本成交补数**（v0.521）：飞书「有交易」→ `datasource/tzzb_trades.py` 纯 Python
  直连 MCP，OAuth 访问令牌过期自动刷新，live 零 LLM；`data/trades/tzzb_oauth.local.json`
  含本地令牌且 gitignored，严禁提交。`lastSyncTime` 必须覆盖目标日 15:00 收盘；接口无
  成交时间保持空值，费用按原值；同日不得混用券商表格与投资账本，入库仍只走
  `incremental_ledger.py`（多重集合幂等），标准 CSV 落 `artifacts/cache/tzzb/`。
  有快照时 `CUSTOS_DATA_SNAPSHOT=<dir>` 进**快照模式**（v0.453，TODO #116）：paths 单点
  改道 TDX_ROOT/DATA 读挖掘段镜像；判定窗台账/批次门拒写、live 四入口拒跑（exit 2/6）、
  加载器读到禁带日期报错（判定段/holdout 物理不在快照内，详见
  `governance/data/MINING_SNAPSHOT_DESIGN.md`）。
- **17:00 飞书预补收**（v0.559）：主管线前独立超时子进程先查交易日再补收一次；补收异常只 WARN，
  主链仍受 confirmed 0AMV 硬门控。合并回复「无/有交易」外仅剩一个纯数字可按 0AMV；
  15:15 轮询阶段日志落 `artifacts/logs/feishu_postclose_reminder.log`，不得记凭据或聊天正文。
  飞书凭据、游标、inbox 与下载文件统一位于 gitignored 的 `data/feishu_bridge/`，不再依附旧轮询任务目录。
- **16:50 投资账本自动同步**（v0.579）：`automation_214f37e1-33f2-417f-8919-82a7f6b7c79e`
  交易日检查 lastSyncTime，覆盖 15:00 且有成交才走 `incremental_ledger`；零成交不写 no_trades，
  未覆盖仅 waiting_sync。不能触发 PC 同步；每个交易日调用插件消耗 credits，无聊天、无看板。
  v0.588 起当日 16:50 前飞书「有交易」只回执等待，不提前取数；跨日补录与 16:50 后即时补刷不变。
  v0.617 起 16:50 同时经 `tzzb_account.py` 保存 `data/trades/account_snapshots/<date>.json`（gitignored）；
  1700 只读该快照并核对代码/数量/市值，不再增加一次 17:00 插件调用；快照跨下一交易日开盘即拒绝贴回旧日期。
  v0.709 起同任务经 `write_daily_pnl` 保存 `data/trades/account_pnl/<date>.json`（queryPnlSummary）；
  周 / 月报日收益以它为第一主源，缺文件才走本地逐日回放，日净值失败不阻断成交与权益快照。
  v0.662 起三位及以上有效小数的平均成交价按显示精度校验成交金额；前一日继承的无交易确认不算当日确认。
  v0.667 起台账为空且当日未确认时 final_close_review 在写盘前硬失败、run_1700 非零退出并拒绝生成报告；
  execution_review 仍记 trade_confirmation，不得用降级报告冒充无交易或无复发。

## 4. 治理纪律（全部有测试钉着，违反必红）

**TODO.md**：两张表——待办（每行：事项 / 优先级 P0~P3 / 卡在 owner·生产机·coder·观察中·挂起
/ 下一步 / 出处，单行 ≤400 字，不在行内打 ✅）、已闭环索引（只记去处）。完成的项
从待办删除**并在索引加一行**（编号 1..max 必须连续；仓库里任何「TODO #n」都要追得到）；
禁止 `~~删除线~~`；编号只增——**改前先 pull**（多机并行撞过号）。

**CHANGELOG.md**：每行 ≤400 字符；版本号只增不复用（撞号时后手顺延，已发生过两次）；
只记「已改的规则/行为」，不记待办。

**产物落盘**（v0.451）：临时/中间数据文件落 `artifacts/cache/`（gitignored），日志落
`artifacts/logs/`，正式报告落 `artifacts/reports/`；**严禁直接落在 `artifacts/` 根目录**
（技能与脚本生成物同样约束；`tests/test_repo_hygiene.py` 钉死）。

**研究单元**（`governance/research/`）：判据跑数前写死、推翻标 🔄 不删、每条结论带
证据等级、判毕后头部/结论段同步、新单元带功效节与三栏结论模板、预注册修订留注记。
双窗 / pre2019 / **前向 holdout（≥2026-09-05 禁用）**/ 窗口使用台账的完整规则见
[`governance/research/README.md`](governance/research/README.md)「研究纪律」——
**写研究代码或研究单元前必读**。

**因子注册表**（`core/factors/`，`test_factor_registry.py`）：
- 元数据三维：status（证据）× live_use（允许怎么用）× stage（是否在跑）；
- 谱系字段 `research_ref`（R 文档须存在）/ `trajectory_ref`（`t_xxxxxxxxxx`）；
- `free_params≥4` 且 active ⇒ 必须有 research_ref；evidence_only 集合钉死；
- 规范入口 `detect(df, code, ctx=)` / `score()`，live 标注与研究 SCORERS 同源
  （改判定语义 = 语义变更，须立项 + 回测）。

**概念唯一实现**（v0.596，`tests/test_concept_single_source.py`）：走势三态、MACD 平台点、上涨段、价格区间、顶部放量阴线、
MACD 背离、涨停、涨跌停幅度、K 线阴阳、大阴线、量比、EMA / MACD、收盘均线、涨跌幅、实体 / 上影、上穿 / 下穿、裸码 / 6 位代码、交易日、台账每日快照、JSONL 逐行读写、JSON 读写、持仓快照 / 0AMV 台账 / 交易日历 / 成交主台账 / 交易日确认 / 持仓计划 / 影子台账路径、按 base 取 data / artifacts 根、0AMV 台账 confirmed 读取、0AMV 当日分区与粘滞转移、北京时间、A 股个股 / 交易所识别、港股持仓识别、可空有限数值、最新 TQ 板块映射、
数值权重覆盖、东财分页完整性各只有一份实现（登记表见 `governance/strategy/_factors/README.md`「概念唯一实现」）。
同类名字的新函数、写死涨停阈值、indicators.py 之外的 EMA 都会红；原始 `收<开` 比较与 `vol[-6:-1].mean()` 只减不增。

**因子版本表**（v0.481，`governance/contracts/FACTOR_VERSIONS.json`，`tests/test_factor_versions.py`）：每个因子模块 + `b1_thresholds`
一个整数版本（每升一次 = 判定语义变一次）+ 规范化 AST 源码摘要（剔注释/docstring/空 type_params，跨 Python 版本稳定）。改了因子代码不处理版本即红：语义变跑
`scripts/dev/factor_versions.py --bump <因子> --reason ...`，纯重构跑 `--refactor`；用 holdout 期 1800 结果做校准须 `--holdout-use` 登记。
stock_pool / 研究 provenance / holdout 月报都落当时的版本表。

**append-only 台账**（五本；写入只走各自唯一入口，每日首写前自动快照
`.bak_YYYYMMDD`，**严禁覆盖式写入**——2026-09-21 曾误用 write 工具覆写 0AMV 台账，
8215 行全历史灭失，靠备份救回）：

| 台账 | 唯一写入口 | 要点 |
|---|---|---|
| `data/market/0amv_observations.jsonl` | `amv_state.append_observation`（或 `>>` 追加） | 0AMV 全链方向主过滤器的历史 |
| `data/trades/plan_shadow_observations.jsonl` | `plan_shadow_ledger.append_shadow_safe` | 幂等 (date, code, stage)；现行写入点=final_close_review 重估流程（主批不传 plan）；1445 仅历史行；default 计划视同无计划；**旁路隔离**：任何异常只 WARN，绝不打死主报告 |
| `governance/research/window_usage.jsonl` | `window_usage.record_use` | **入库**，只由生产机写入提交；注入件非 None ⇒ `synthetic=True` 不写（入口快照判定，生产方向有钉测） |
| `data/trades/pick_practice.jsonl` | `pick_practice.append_picks` | 选股练习（TODO #101）；同 (date, code) 幂等；live 跟踪不作研究判据 |
| `data/news/us_ai_event_windows.jsonl` | `us_ai_event_window.append_rows` | 美股 AI 事件 × A 股异动窗口（TODO #139，v0.676）；event 行幂等 (消息日, 事件)、mover 行幂等 (消息日, pre/post, 板块/个股, 代码)；1700 写入，旁路隔离；只展示不进判定 |

## 5. 研究层约定

研究侧的判据件、窗口规则、工具目录统一在
[`governance/research/README.md`](governance/research/README.md)，本节只列**写代码时
必须遵守的合入清单**：

- **新工具**：`research/xxx.py`（`add_argument` **全留本文件**，`_modes()` 用 AST 抽取）
  + `research/__main__.py` TOOLS 登记；入口 stdout/stderr reconfigure utf-8。
- **空结果护栏**：0 数据 / 0 结果 ⇒ 非零退出且不写产物。
- 研究产物 JSON **允许 NaN**（区别于生产侧 `paths.write_json`），落 `artifacts/logs/`，
  不建 contracts schema。
- **新研究终端合入清单**（缺一不合）：
  1. 判据结构用 `criteria_kit` 组装（四态、C4 池与状态、q95、簇打乱），不得自写一份；
  2. rdd 门用 `strategy_grid.rdd_gate_ok` 并传事先固定的参照档；C5 已退役（v0.356，
     终审=判定段 2017~2021 批量只读一次 + holdout，勿再引 `exit_c5_terminal`）；
  3. 窗口走 v2 段（`load_window.SEG_*` 常量），校验调 `load_window.segment_violation`；
     **挖掘窗**用 `load_window.mining_violation`（与判定段**相交即拒**，勿用
     segment_violation 代替）；段末隔离带用 `entry_deadline`/`clip_entries`；
     **段末口径默认**（v0.699，TODO #148）= 所有臂统一持有上限 `load_window.MAX_HOLD_BARS`（200 交易日）
     + 段末未平按段末收盘标记、不整笔剔除，并附「段末同剔」旧口径副读数（已判单元不改）；
     `--count` 用 `resolve_count`；逐股加载的终端调 `check_reach`；v2 模式 warm
     传 `warmup_bars=300`（段前预热只读价格，legacy 显式窗=0）；
  4. 读受保护判定窗（2017~2021）调 `window_usage.record_use`（键 `judgment_2017_2021`，
     旧键冻结拒写；读挖掘段不登记），判定口径用 `load_window.touches_judgment`
     （**相交制**——判定子窗也登记，勿用精确相等 == SEG_JUDGMENT），`synthetic`
     在函数**入口**快照；且须过 `judgment_batch` 批次门（--batch-id/--candidate-id +
     冻结配置哈希，候选不在批/已读/批已关一律拒；**过闸即写 claim 占位**——崩溃/中断
     也算已消耗，需重读开新批；哈希剔除 count——resolve_count 随日漂移；synthetic
     快照豁免）；
  5. 宇宙经 `universe.resolve`（缺省=规则构造全量个股，`--codes-file` 仅兼容通道）；
     报告接 `provenance.build`（宇宙三件套）与 `cost_sensitivity`；
  6. 产物字段清单登记 `result_digest.SPECS` + `tests/test_result_digest.py` 真实产物零缺失用例（回填协议 v0.413）；
     可视化报告走 `result_report` 通用引擎（任何 kind 自动兜底；要定制表/图在 `REPORTS` 加声明式 section，v0.428）；
  7. 带零假设校准两连测 + 回归哨兵（`tests/test_null_calibration.py`，collect_all 口径
     须含成簇用例）；带「生产路径写台账」钉测。
- **进化引擎**：LLM 只做提案，decision 由确定性函数给出；`--joint` / `--grid-judge`
  必须显式 `--count`；`--cell-top-n` 默认 20（=0 是因子轴退化）；非默认门口径
  （`--ic-gate` / `--gate-order`）须已在研究单元预注册。提案双通道（v0.448）：
  API 直连（CUSTOS_LLM_*）/ `--agent-relay` 文件中继（agent 提案、脚本决策，
  退出码 3 握手 + 断点续跑，协议见 `evolution/relay.py` docstring；与
  --mock-llm/--plan 互斥）；`--relay-wait N`（v0.449）常驻轮询，进程与 K 线不退出，超时回落退出码 3。
- **因子 IC 画像**（`factor_ic_profile`）是分诊镜，不是晋级判据（晋级永远走双窗 + 三轴
  交易语义）。
- **V0 分落盘缓存**（`research/score_pool.py`，v0.447）：只服务研究；键 = 三层 as-of 帧内容摘要，版本目录 = 打分源码 +
  契约 JSON 内容哈希（自动失效，勿手改）；测试 conftest 默认 `CUSTOS_V0_SCORE_CACHE=off`，专测用例自行设目录。
- **逐笔重放备忘**（`factor_exit_study.replay_session`，v0.461/v0.464）：研究终端 `run_study` 挂装饰器，collect_all 重放按 (票, df 内容, 出场参数, regime, 成本, bar) 缓存交易，结果逐位不变；
  生产路径落盘 `artifacts/cache/replay_memo/<出场源码哈希>/`（只追加 jsonl，跨运行 / 跨研究复用；版本 = backtest_factors import 闭包哈希，清理用 `scripts/dev/prune_replay_cache.py`），注入件运行只开内存；conftest 默认 `CUSTOS_REPLAY_CACHE=off`。
- **代码冻结**（`core/code_freeze.py`，v0.497）：`python -m custos.research <工具>` 启动即快照 src/custos，子进程 / worker 的 custos import 走快照（`CUSTOS_CODE_FREEZE`）；做源码哈希的地方用 `code_freeze.read_source/read_bytes`，勿直接读盘。测试直接调 `main()` 缺省不冻结。
- **指标盘缓存**（`research/indicator_cache.py`）：不得服务 live、不得服务 as-of 重播种
  路径；指标实现任何改动必须 bump `INDICATOR_PACK_VERSION`。
- **60 分钟缓存**（`research/minute60_cache.py`，v0.693，R55）：只服务研究；覆盖判定段 / holdout 月份的 WDZ 文件不打开、lc5 截到 2026-09-04；
  存未复权根，读取侧按同日日线因子复权；manifest 记源码摘要，代码变了研究终端拒用、须重建。

## 6. 多 agent / 多机协作纪律

1. **开工先 pull**；完成立即 commit + push（版本号顺增，批间可 revert）；
2. TODO / CHANGELOG 是单写者文件：改前 pull，编号冲突时后手避让顺增；
3. 改行为必同步：对应 README / 治理文档 / AGENTS.md 三处至少检视一遍；
4. 文档与代码不一致时**以代码为准**（schema / 注册表在代码里）；
5. 发现旧文档行动项已被推翻：在原出处就地标 🔄「已失效，勿照做」并写原因（代码写 docstring），不静默删除；
6. 生产机产生的台账（窗口使用台账等）跑完即提交，不要留在本地。

## 7. 快速定位

- 核心原则与架构：`README.md`；src 层细则：`src/custos/README.md`
- 研究索引 / 纪律 / 工具目录：`governance/research/README.md`
- 研究工具全量清单：`uv run python -m custos.research`
- 因子接口收敛设计：`governance/strategy/_factors/interface_unification_plan.md`
- 实盘教训台账：`TRADE_LESSONS.md`（只增不删）
