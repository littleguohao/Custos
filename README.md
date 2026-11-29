# Custos Strategy Team

Custos 是一套以风控为先的 A 股策略研究与交易辅助系统。确定性 Python 管线负责数据采集、因子计算、择时选股、持仓诊断和复盘；LLM 仅用于消息分析与研究，不参与实盘交易决策。项目强调规则可复现、过程可审计、敏感数据留在本地。

**核心原则：数据采集和因子计算全部由 Python 脚本完成，LLM 参与数据和消息分析、市场信息判断、因子研究。**

LLM 不进 live 交易决策与执行链路——live 保持纯脚本（研究侧边界见
[`research/README.md`](governance/research/README.md)「LLM 进化引擎口径」）。

> ⚠️ **免责声明**：本项目是个人研究与交易辅助工具，**不构成任何投资建议**，也不承诺任何收益。
> 仓库中的回测与研究结论均基于历史数据，带幸存者偏差等已知局限（近期窗口无退市股，见
> [`R14`](governance/research/R14_meta_data_foundation.md)），**绝对收益读数不代表实盘可得**；
> 历史表现不预示未来。代码按现状提供，不保证正确或适用于任何特定用途。使用者须自行判断
> 并承担全部交易风险与盈亏；所用行情/财务数据源（通达信、东方财富等）的使用须遵守其各自条款。

## 核心思想与架构原则

**核心思想（owner 2026-08-19 定案）**：不追求胜率，追求「一定胜率基础上的更高盈亏比」，
通过优化**止盈止损与仓位管理**达成持续盈利——评价任何信号看期望/盈亏比（胜率只是底线），
改进杠杆优先加在出场与仓位而非入场精度（研究口径与此一致：选股无 alpha，
出场侧是少数反复过线的地方）。全文见
[`strategy/_shared/system_principles.md`](governance/strategy/_shared/system_principles.md) 核心原则第 0 条。

**架构主线：因子 + 止损策略 + 止盈策略**（v0.81-v0.85，Phase A-E）：

- **因子**——实现全项目唯一一份（`core/factors/` + 注册表强制登记），权重外置
  `SCREEN_FORMULA_REGISTRY.json` 的 `scoring.weights`（调参不改代码，调前先回测）
- **止损/止盈**——规则唯一来源 `core/exit_rules.py` + `contracts/EXIT_RULES.json` 覆盖层；
  买入时计划点位持久化（选股 stop_loss_ref 不再断链）
- **研究→live 回流**——`research/strategy_grid.py` 因子×出场联合寻优，
  优胜配置的键名与 live `EXIT_RULES.json` 一致可直接拷入；**调任何分值/阈值先回测**
- 三件套全景：[`b1/90_regime_overview.md`](governance/strategy/b1/90_regime_overview.md)（按 0AMV 区间的现行规则 × 研究状态）· 因子清单 [`_factors/README.md`](governance/strategy/_factors/README.md)

**决策与风控哲学**：

- 个股服从板块，板块服从大盘；风控优先于买入；候选池仅为证据层，
  `chief_decision` 是最终输出层；所有计划必须可复盘——
  [`_shared/decision_priority.md`](governance/strategy/_shared/decision_priority.md)
- **无交易是默认**：B1 默认盘中不交易，除非用户确认或台账更新
- **0AMV** 是全链方向的主过滤器
- **fail-closed**：缺配置/缺数据直接报错而不兜底（如报告投递收件人必须显式配置）；
  运行时数据不入库（`data/` 等由 .gitignore 排除）
- **数据口径哲学**：本地优先（通达信 vipdoc / TQ-Local），HTTP 只做补齐；
  全链默认**前复权**——实测与坑见 [`governance/data/`](governance/data/)

**研究纪律**：

- 判据**预注册**，翻车如实记录——「推翻不删除，标推翻者」
- 策略类研究以**因子×止损×止盈三维搭配**为实验单元（机制不能单独评价）
- 研究单元只增不改，结论允许被推翻——[`governance/research/`](governance/research/)

**工程硬约束**（都有测试守着）：

- 路径只在 `paths.py` 定义一次；因子实现全项目唯一一份；
  有公认定义的指标只在 `indicators.py`；产物 schema 在 `contracts.py`，
  生产者落盘前 `require(...)`——**字段级真相以代码为准**（治理层 `.md` 不参与执行、会漂移）
- `src/` 按依赖分层（L0 基础→L1 数据→L2 因子→L3 决策→L4 编排），
  下层不得依赖上层——见 [`src/custos/README.md`](src/custos/README.md)

## 文档索引

本文件只保留思想框架；一切操作细节的去处：

- **运行与调度**（交易日四时点 cron、手动执行、报告体系）：
  [`governance/contracts/MASTER_WORKFLOW.md`](governance/contracts/MASTER_WORKFLOW.md)
- **运行门控**（改任何判定前先读）：[`contracts/RUNTIME_GATE.md`](governance/contracts/RUNTIME_GATE.md)
- **策略规则**：[`governance/strategy/`](governance/strategy/)
  （B1 见 [`strategy/b1/`](governance/strategy/b1/)、CZ 波段见 [`strategy/cz/`](governance/strategy/cz/)，各有 README 索引）
- **契约与运行时配置（代码直接依赖）**：[`governance/contracts/`](governance/contracts/)
- **版本记录 / 待办 / 实盘教训**：[CHANGELOG.md](CHANGELOG.md)（每条 ≤2 行，细节指向研究单元/commit）·
  [TODO.md](TODO.md) · [TRADE_LESSONS.md](TRADE_LESSONS.md)
- **持仓数据**：`data/trades/`（`master_trade_ledger.csv` 主台账、`current_positions.json` 持仓快照、
  `position_confirmations.json` — 交易日无交易确认标记）
- **开发操作**：环境用 uv（`uv sync`），测试 `uv run pytest -q`，
  静态检查 `scripts/audit.sh` / `scripts/audit.ps1`，代码风格 `ruff format`——
  细节见各脚本自身与 `pyproject.toml`

## 数据与隐私边界

本仓库只公开代码、合成测试数据和治理文档。真实持仓、成交台账、账户权益、个人或聊天标识、访问令牌、本机私有配置及每日报告不得提交，由 `.gitignore` 与仓库卫生测试共同约束。首次配置入站桥时通过 `FEISHU_CHAT_ID` 指定聊天，后续只读本地 `bridge_state.json`，个人聊天 ID 不写入代码。若历史中出现真实凭据，应先吊销或轮换，再清理历史；仅删除当前文件并不足以消除暴露。

## License

代码与公开文档采用 [MIT License](LICENSE)。MIT 不延伸至上述私有数据、第三方行情或数据内容及其原始知识产权；使用各类数据源时须遵守其对应条款。
