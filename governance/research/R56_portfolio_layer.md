# R56 · B1 组合层：持仓宽度 × 仓位方式 × 排序 × 0AMV 状态化仓位（预注册）

> **家族**：组合层（交易集与出场钉死现行，只改「同时拿几只、每只多大、满了先拿哪只、什么时候多放仓位」）　|
> **证据等级**：L2（双挖掘窗 + 200 随机排序种子 + 结构判据；判定段未读；小市值描述臂另为 L1）　|
> **状态**：✅ **挖掘段 candidate（2026-12-15，`r56_v1`）**——`w8_risk_rnd_c100` / `w8_eq_rnd_c100` 两格过 C1~C4；判定段未读、不开批、不改 live；工具 v0.685；TODO #117 闭环。**owner 2026-12-15：不读判定段**；读数用于 1800 展示——同状态内改按板块分组、板块内按技术分（v0.687，只改展示，不改判定与仓位）　|
> **依赖**：上游：R1（组合层基线与平分种子区间，TODO #107 `tie_seed_r1r2`）｜R45（V0 每日 3 仓组合两窗都亏）｜R35 / R42 / R46（打分排序无效、分档调仓证伪）｜R47（现行出场在浮盈保护网格里最好）｜R48（`mcap_small` 挖掘段 candidate，L1）｜R49（流动性越高 margin 越低，描述）｜R51 ②（空翻多后 10 日内翻回空头 A 64% / B 39%）｜准备文档 [`portfolio_layer_prep.md`](portfolio_layer_prep.md)｜工具 `backtest_factors.simulate_portfolio_topn` / `scan_portfolio_grid`（v0.460）
> 索引与主图见 [`README.md`](README.md)。

## 主题

B1 在交易层有正 margin（R47 参照格合并 5.71pp），到了组合层却几乎不赚钱：R1 的多种子重跑（TODO #107，随机排序、每日最多新开 5 只、同时最多 15 只、单票 ≤6%、每笔止损风险 1%，20 个平分种子）里，CAGR 中位数只有挖掘 A +1.0% / 挖掘 B +3.2%，换一个种子能从 −3.7% 到 +14.0%。
选股排序已反复证明无效（R35 终局 A、R42、R46），收益靠少数右尾大单（R44：去掉前 1% 交易期望约为 0）。交易层和组合层之间丢掉的部分，只可能在组合层：同时拿几只、每只多大、满仓后漏掉了哪些、什么时候敢多放仓位。
本单元把信号和出场都钉在现行口径，只改这四件事，回答「铺宽还是集中、排序有没有用、仓位要不要随 0AMV 变」。

## 目标

1. 主问题：网格里是否存在一个组合配置，在挖掘 A、B 两窗的**盯市收益回撤比**都稳定高于参照格（现行近似配置），而且不是从网格里挑出来的偶然。
2. 铺宽还是集中：宽度 3 / 5 / 8 只（owner 执行上限 8），收益回撤比、右尾富集（选中交易里 ≥+20% 的比例 ÷ 候选池同比例）怎么变；10 / 20 只作描述，看再铺宽趋势是否延续。
3. 排序：按 V0 技术分排序，相对随机排序（零假设臂）有没有增益。
4. 0AMV 状态化仓位：做多期恒 80%（现行）、恒 100%、翻多后 3 个交易日爬坡到 80%（第 1 天 ≤40%、第 2 天 ≤60%、第 3 天起 ≤80%），三档比较。
5. 描述：每格的换手、平均持仓数、资金利用率、最长回撤天数、逐年收益；**翻多后第 1~3 个交易日的实际仓位、3 日内到 80% 的做多段占比**（owner 要求 2~3 个交易日上到 80%，B1 只在 J<13 时进场，翻多初期候选可能不够，先看现行入场能不能做到）；小市值优先排序作描述臂。

## 结论

**✅ 挖掘段 candidate（L2，2026-12-15，`r56_v1`）。** 全量 5,589 票、候选交易 A 190,703 / B 380,980 笔；两格过 C1~C4。判定段未读，live 做多 80% / 防守 30% 与单票 20% 上限均不变。

| 问题 | 机械判决 | 实质读数 | 不能读成什么 |
|---|---|---|---|
| ① 有没有更好的组合配置（C1~C4） | `w8_risk_rnd_c100`、`w8_eq_rnd_c100` 两格 candidate；其余非参照格 falsified | 参照格 calmar A/B=0.026/−0.056；固定风险格 0.112/0.277（逐年胜 13/17、4/4），等权格 0.105/0.301（12/17、4/4）。两格回撤均不比参照深 5pp，50bp 下仍双窗胜参照 | 只是挖掘段候选，须冻结配置、owner 发令并入批判定；不能直接改 live |
| ② 铺宽还是集中 | 正式候选都落在宽度 8；宽度 10 / 20 只作描述，不进候选 | 小市值描述臂 `w8_eq_mcap_c80` calmar A/B=0.301/0.424，但同窗重复使用 R48 发现，且 2026 描述段收益 −14.5%，只作 L1 描述 | 不能据此推出宽度 10 / 20 可上 live，也不能把小市值描述臂当成独立证据 |
| ③ V0 排序 vs 随机 | 18 个 V0 排序格 C4 全部 confirmed_fail | 候选虽都带 `rnd`，含义是 V0 没有超过同结构随机排序 200 种子判定线，不是「随机选股有 alpha」；候选信息在宽度与仓位结构 | 不把随机排序当实盘规则；不推翻 R35「V0 只作粗过滤」的既有结论 |
| ④ 0AMV 状态化仓位 | 两候选均为恒 100%，恒 80% 与 3 日爬坡格无候选 | 参照格 3 日内到 80% 的做多段占比 A 58.4% / B 69.7%；说明按现行入场，owner 的 2~3 日爬坡目标并非总能实现 | 不把恒 100% 当成已验证的仓位建议；结构维度没有天然零假设，须等判定段终审 |

---

## 证据与过程

### 交易集（写死，与 R47 / R52 同口径）

- 信号：日线 J<13 ∧ 0AMV 做多（`exit_campaign.warm_v0_signals` 的 j_low 信号），collect_all：每个信号日一笔候选，组合层决定拿不拿。
- 出场：`plan_rules_replay.LIVE_PARAMS`（现行；R47 刚确认它在浮盈保护网格里最好）。本单元有意不动入场门和出场，因子维度只有「排序」一维（研究纪律「三维度搭配」的例外，理由同上）。
- 成本：单笔 `ret` 已含 25bp；50bp 作副读数。
- 空头期不新开仓（同现行）；已持仓不因翻空强平（出场照 LIVE_PARAMS）。
- 窗口：挖掘 A（`SEG_A_START`~2016-12-31）、挖掘 B（2022-01-01~2026-09-04，段末隔离带 `entry_deadline`）。不读判定段、不读 holdout。
- 宇宙：`universe.resolve` 缺省（规则构造全量个股）；报告接 `provenance.build` 与 `cost_sensitivity`。

### 网格（拟；36 格 + 描述臂）

| 维度 | 档位 | 说明 |
|---|---|---|
| 宽度（同时最多持仓 `max_concurrent`） | 3 / 5 / 8 | 每日最多新开（`top_n`）= 宽度；上限 8 = owner 手工执行上限 |
| 仓位方式 | 等权 / 固定风险 | 等权 = 每只（该档满仓上限 ÷ 宽度），单票 ≤20%：恒 80% 与爬坡档每只 0.8 ÷ 宽度（宽度 5 为 16%、8 为 10%，宽度 3 被 20% 截住、总仓位最多 60%），恒 100% 档每只 1 ÷ 宽度；固定风险 = 止损打掉 1% 权益（`risk_pct` 0.01），单票 ≤20% |
| 排序 | V0 技术分 / 随机 | 随机 = 分数置常数、顺序由平分种子决定（零假设臂） |
| 0AMV 状态化（`exposure_fn` × `max_gross` 1.0） | 恒 80% / 恒 100% / 3 日爬坡（翻多第 1 个交易日 ≤40%、第 2 个 ≤60%、第 3 个起 ≤80%） | 只限当日新开仓的总敞口，已持仓不强平；爬坡档依据 R51 ②（翻多后 10 日内翻回空头 A 64% / B 39%）与 owner「2~3 个交易日上到 80%」。🔄 原拟「翻多后前 10 个交易日 40%」，owner 2026-12-14 改为 3 日爬坡 |

- 3 × 2 × 2 × 3 = 36 格；V0 排序格每格 20 个平分种子，随机排序格每格 200 个种子（同时作 C4 的零假设池）。
- **参照格**（现行近似，owner 2026-12-14：实盘 5 只左右、每只 10%~20%）：宽度 5、等权（每只 16%）、V0 排序、恒 80%。
- **宽度描述臂（不参与选格、不进判定段）**：宽度 10 / 20 × 等权 × V0 排序 × 恒 80%，超出 owner 执行上限 8，只看再铺宽的趋势。
- **小市值描述臂（不参与选格、不进判定段，owner 2026-12-14 同意）**：小市值优先（流通市值升序）× 宽度 3 / 5 / 8 × 等权 × 恒 80%。R48 的 `mcap_small` 就是在这两个窗上挖出来的，同窗再拿来选格是重复使用数据；owner 同日定 1800 不加小市值标记。

### 读数口径（拟）

- 主量：**盯市收益回撤比** = CAGR ÷ 盯市最大回撤（绝对值），取种子中位数。
- 盯市：每只持仓每个交易日按收盘计浮动盈亏（新增，见工程落点）。现有 `simulate_portfolio_topn` 只在平仓时点记权益（准备文档局限 1），不含持仓中的浮亏，会系统性偏向集中；本单元两种口径都报，判据只用盯市口径。
- 副量：CAGR、盯市最大回撤、最长回撤天数、逐年收益（种子中位曲线）、右尾富集、选中子集 margin、换手、平均持仓数与资金利用率、翻多后第 1~3 个交易日仓位（持仓市值 ÷ 盯市权益）与 3 日内到 80% 的做多段占比。

### 判据（拟，跑数前写死）

- **C1 样本**：每窗选中交易 ≥100 笔（🔄 原 300，见预注册修订 4），挖掘 B 覆盖 2022~2025 四个完整年。不过 ⇒ untested。
- **C2 双窗优于参照**：同一格在 A、B 两窗的主量都高于参照格；盯市最大回撤不比参照格深 5pp 以上；逐年收益高于参照格的年份 A ≥2/3、B ≥3/4。
- **C3 平滑与右尾**：宽度相邻的格（同仓位方式 / 排序 / 状态档）至少一个在两窗也高于参照格；右尾富集 ≥ 参照格 × 0.8。
- **C4 选择效应**：
  - 排序维度：V0 排序格的主量须高于同结构随机排序格 200 种子分布的判定线（`criteria_kit.batch_threshold`，m = 过 C2 的 V0 排序格数）。
  - 结构维度（宽度 / 仓位方式 / 状态档）没有天然的零假设；靠「双窗同向 + 相邻格平滑 + 判定段只读一次」把关，候选不超过 3 个。
- **结局**：过 C1~C4 ⇒ candidate（≤3 个），冻结配置后由 owner 发令，判定段 2017~2021 新开批次只读一次；C1 不过 ⇒ untested；其余 ⇒ falsified。

### 功效（2026-12-14 开发机快照冒烟回填；1000 只票、挖掘 A / B，描述性，不作证据）

- 冒烟规模：抽 1000 只（全宇宙 5,555 只的 18%，seed 42），候选交易 A 31,578 / B 68,174 笔，做多段 A 135 / B 23 个；V0 排序 20 种子、随机排序 50 种子。原型脚本未入库（盯市按收盘、开仓金额计仓位），正式工具按本单元口径重写。
- **平分种子离散度**（盯市收益回撤比 min / 中位 / max）：参照格 A 0.01 / 0.03 / 0.06、B 0.33 / 0.63 / 0.73；同结构随机排序 A 0.04 / 0.13 / 0.30、B −0.02 / 0.31 / 1.35。V0 排序同分票少、离散度小；随机排序离散度大，C4 判定线会很高。
- **逐年方差**：参照格逐年收益标准差 A 27pp、B 17pp。各格与参照格的逐年收益差（种子中位曲线配对）标准差 A 5.9~12.1pp、B 4.1~15.4pp ⇒ 逐年差均值的 MDE（2.8 × SE）A 约 4~9pp、B 约 6~22pp（CAGR 口径）。
  B 段只有 4 个完整年，C2 的「B ≥3/4 年」只能当方向门，6pp 以下的差检测不出；判定段 5 年补一部分。
- **盯市 vs 平仓口径**：参照格盯市最大回撤比平仓口径深 A 2.7pp / B 4.3pp，方向与准备文档局限 1 一致，主读数用盯市。
- **翻多初期候选**：抽样里翻多第 1 / 2 / 3 个交易日平均候选 A 17.9 / 8.3 / 9.5、B 159.7 / 91.0 / 51.1 只，按宇宙比例 × 5.6 估全市场 A 约 100 / 46 / 53、B 约 890 / 510 / 290（估；候选按日分布偏斜，均值高估多数日子）。抽样里参照格 3 日内仓位到 80% 的做多段 A 38% / B 65%；全市场候选多 5 倍以上，正式读数应更高。
- **结论**：A 段能分辨约 5pp 以上的宽度 / 仓位方式 / 0AMV 档位差别，B 段只能看方向；V0 排序要过随机排序 200 种子的判定线，门槛高。冒烟宇宙只有 18%，每日可选候选少 5 倍，全宇宙的离散度会不同，正式读数以生产机为准。

### 写死的风险注记（判读时逐条核对）

1. 48 格只跑一次，跑后不加档、不改档；任何修改走预注册修订。
2. 滑点和冲击成本没建模。铺宽会更多选到小盘、低流动性票，宽的格读数偏乐观；50bp 副读数须同向（R49 的流动性表只是描述，不作准入）。
3. 幸存者偏差（R14）：2021 后无退市股，小盘多的格偏乐观。
4. 平仓口径回撤偏向集中；主读数用盯市，两种口径都报。
5. 参照格只是现行的近似：实盘由人选票，不机械执行排序，参照格不等于真实账户。
6. 宽度上限按 owner 执行能力定为 8；宽度 10 / 20 的描述读数即使更好也不进候选，只说明「执行上限是否在拖收益」。
7. 翻多初期候选不足：B1 只在 J<13 时进场，翻多那几天市场在涨、J<13 的票可能很少。若描述读数显示 3 日内多数做多段到不了 80%，说明 owner「2~3 个交易日上到 80%」靠现行入场做不到，要改入场才行——那是另一个研究问题，不在本单元判。

### 预注册修订（2026-12-14，冒烟后、正式跑数前）

1. **右尾指标改口径**：原「右尾捕获率 = ≥+20% 的候选里被选中的比例」随宽度机械变大（选得越多捕获越多，冒烟里 B 段宽度 3 → 20 从 0.2% 到 1.5%），反映的是容量而不是选得好不好；
   改为**右尾富集 = 选中交易里 ≥+20% 的比例 ÷ 候选池同比例**，C3 护栏改为富集 ≥ 参照格 × 0.8。这是方法修正，与读数方向无关。
2. **仓位读数口径**：翻多后仓位 = 持仓市值 ÷ 盯市权益（冒烟原型用的是开仓金额，持仓涨跌后会偏）；「到 80%」= 仓位 ≥ 档位上限 − 半只仓位（参照格即 5 只全满）。
3. **数据使用注记**：冒烟读了挖掘 A / B 的 1000 只票（18%），看到了部分效应方向。网格、档位、判据不因冒烟改动；冒烟读数不作证据；正式跑数用全宇宙，判定段只读一次仍是独立检验。
4. **C1 选中笔数门 300 → 100**（v0.685 写工具时，正式跑数前）：冒烟里参照格（宽度 5）在挖掘 B 只选中约 200 笔、宽度 3 约 130 笔——4.7 年 × 5 个仓位 × 平均持有约两周，受仓位数限制而不是宇宙大小，300 会让宽度 3 / 5 的格全部 untested。改为 100（同 `plan_rules_replay.MIN_N_TAKEN`）。组合层的推断单位是年，笔数门只防极端稀疏。

### owner 已定（2026-12-14）

1. 参照格：实盘 5 只左右、每只 10%~20% ⇒ 宽度 5、等权 16%、V0 排序、恒 80%。
2. 宽度上限 8 ⇒ 选格档位 3 / 5 / 8，10 / 20 只作描述。
3. 0AMV 状态化第三档：2~3 个交易日内上到 80% ⇒ 3 日爬坡（40% / 60% / 80%）。
4. 小市值优先只作描述（不选格、不进判定段）。

### 工程落点（✅ v0.685）

- 研究终端 `research/portfolio_layer_study.py`：交易集走 `plan_rules_replay._scan_prepare` + `_replay_width`（LIVE_PARAMS，与 R47 同信号集、同重放备忘与 V0 分缓存）；自带盯市模拟器（逐交易日按收盘估值，仓位上限按持仓市值 ÷ 盯市权益；分批止盈的半仓提前兑现不单独建模，按全仓收盘估值到最终平仓，盯市回撤偏保守）；未改 `simulate_b1_trade` / `backtest_factors`，重放备忘目录不变。
- 判据：C4 用 `criteria_kit.batch_threshold`，四态 `verdict_four_state`；窗口 `load_window.mining_violation`，段末隔离带沿用 `_scan_prepare` 的 `clip_entries`；`resolve_count` + `check_reach`；宇宙 `_resolve_universe`；`provenance.build`；副成本 `cost_sensitivity.shift_cost`。
- 钉测 `tests/test_portfolio_layer_study.py`：等权 / 20% 截顶 / 恒 100% / 3 日爬坡 40-60-80、盯市回撤深于平仓口径、持有不重复买；C4 零假设两连测（同票成簇 + 段级冲击）、真信号哨兵、回归哨兵（平分键不随种子 ⇒ 零假设误判）；空结果护栏、判定段拒读、入口登记。`result_digest.SPECS` r56 + 真实产物零缺失用例。
- 开发机快照冒烟（200 票，V0 分缓存命中）：加载 + 打分 17 秒，组合模拟两窗各 2 秒（10 进程，V0 4 种子 / 随机 20 种子）。

### 回填区（跑数摘要）

<!-- digest:results/R56/r56_v1.json -->
**跑数摘要** `r56_v1`（kind=r56，产物 `_portfolio_layer__r56_v1.json` sha256 `64b49f2e549453f0`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `candidates` | ["w8_risk_rnd_c100", "w8_eq_rnd_c100"] |
| `cells.w3_eq_rnd_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_eq_rnd_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.10406551601668247, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.22304779790890922, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w3_eq_rnd_c100.C3` | {"neighbor_ok": true, "neighbors": ["w5_eq_rnd_c100"], "ok": true, "tail_enrich": {"mining_a": [1.2134939773235884, 1.065724977031365], "mining_b": [0.9650352661648727, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_eq_rnd_c100.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w3_eq_rnd_c100.verdict` | "falsified" |
| `cells.w3_eq_rnd_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_eq_rnd_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.10174744224136201, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.22304779790890922, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w3_eq_rnd_c80.C3` | {"neighbor_ok": true, "neighbors": ["w5_eq_rnd_c80"], "ok": true, "tail_enrich": {"mining_a": [1.2134137500103295, 1.065724977031365], "mining_b": [0.9650352661648727, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_eq_rnd_c80.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w3_eq_rnd_c80.verdict` | "falsified" |
| `cells.w3_eq_rnd_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_eq_rnd_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.056835955589521196, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.1820850030485905, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w3_eq_rnd_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w5_eq_rnd_ramp"], "ok": true, "tail_enrich": {"mining_a": [1.1663815938301192, 1.065724977031365], "mining_b": [0.9959658836701571, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_eq_rnd_ramp.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w3_eq_rnd_ramp.verdict` | "falsified" |
| `cells.w3_eq_v0_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_eq_v0_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.03618562297677724, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": false, "calmar": -0.09952004471043899, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w3_eq_v0_c100.C3` | {"neighbor_ok": false, "neighbors": ["w5_eq_v0_c100"], "ok": false, "tail_enrich": {"mining_a": [0.9616657640640338, 1.065724977031365], "mining_b": [0.7317398551717895, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_eq_v0_c100.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.03618562297677724, "pass": false, "pool_n": 200, "pool_p50": 0.10406551601668247, "threshold": 0.25724522180688725}, "mining_b": {"calmar": -0.09952004471043899, "pass": false, "pool_n": 200, "pool_p50": 0.22304779790890922, "threshold": 0.8875644871973521}}} |
| `cells.w3_eq_v0_c100.verdict` | "falsified" |
| `cells.w3_eq_v0_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_eq_v0_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.03926812484456188, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": false, "calmar": -0.09952004471043899, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w3_eq_v0_c80.C3` | {"neighbor_ok": false, "neighbors": ["w5_eq_v0_c80"], "ok": false, "tail_enrich": {"mining_a": [0.9652176288872001, 1.065724977031365], "mining_b": [0.7317398551717895, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_eq_v0_c80.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.03926812484456188, "pass": false, "pool_n": 200, "pool_p50": 0.10174744224136201, "threshold": 0.25724522180688725}, "mining_b": {"calmar": -0.09952004471043899, "pass": false, "pool_n": 200, "pool_p50": 0.22304779790890922, "threshold": 0.8875644871973521}}} |
| `cells.w3_eq_v0_c80.verdict` | "falsified" |
| `cells.w3_eq_v0_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_eq_v0_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.06775330758230977, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": -0.0006350169234849443, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w3_eq_v0_ramp.C3` | {"neighbor_ok": false, "neighbors": ["w5_eq_v0_ramp"], "ok": false, "tail_enrich": {"mining_a": [0.9493418554187365, 1.065724977031365], "mining_b": [0.6075495745016077, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_eq_v0_ramp.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.06775330758230977, "pass": false, "pool_n": 200, "pool_p50": 0.056835955589521196, "threshold": 0.19702486932438765}, "mining_b": {"calmar": -0.0006350169234849443, "pass": false, "pool_n": 200, "pool_p50": 0.1820850030485905, "threshold": 1.226724466358766}}} |
| `cells.w3_eq_v0_ramp.verdict` | "falsified" |
| `cells.w3_risk_rnd_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_risk_rnd_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11050967705329859, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 9, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.22222556566883284, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w3_risk_rnd_c100.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_rnd_c100"], "ok": true, "tail_enrich": {"mining_a": [1.2134939773235884, 1.065724977031365], "mining_b": [0.9650352661648727, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_risk_rnd_c100.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w3_risk_rnd_c100.verdict` | "falsified" |
| `cells.w3_risk_rnd_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_risk_rnd_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11050967705329859, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 9, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.22222556566883284, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w3_risk_rnd_c80.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_rnd_c80"], "ok": true, "tail_enrich": {"mining_a": [1.2134939773235884, 1.065724977031365], "mining_b": [0.9650352661648727, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_risk_rnd_c80.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w3_risk_rnd_c80.verdict` | "falsified" |
| `cells.w3_risk_rnd_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_risk_rnd_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11090837271162501, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.22222556566883284, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w3_risk_rnd_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_rnd_ramp"], "ok": true, "tail_enrich": {"mining_a": [1.2089292711474693, 1.065724977031365], "mining_b": [0.9650352661648727, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_risk_rnd_ramp.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w3_risk_rnd_ramp.verdict` | "falsified" |
| `cells.w3_risk_v0_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_risk_v0_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.04889405755966131, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": false, "calmar": -0.07916462889426253, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w3_risk_v0_c100.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_v0_c100"], "ok": true, "tail_enrich": {"mining_a": [0.9616657640640338, 1.065724977031365], "mining_b": [0.7317398551717895, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_risk_v0_c100.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04889405755966131, "pass": false, "pool_n": 200, "pool_p50": 0.11050967705329859, "threshold": 0.2613488306007378}, "mining_b": {"calmar": -0.07916462889426253, "pass": false, "pool_n": 200, "pool_p50": 0.22222556566883284, "threshold": 0.8632990692456874}}} |
| `cells.w3_risk_v0_c100.verdict` | "falsified" |
| `cells.w3_risk_v0_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_risk_v0_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.04889405755966131, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": false, "calmar": -0.07916462889426253, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w3_risk_v0_c80.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_v0_c80"], "ok": true, "tail_enrich": {"mining_a": [0.9616657640640338, 1.065724977031365], "mining_b": [0.7317398551717895, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_risk_v0_c80.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04889405755966131, "pass": false, "pool_n": 200, "pool_p50": 0.11050967705329859, "threshold": 0.2613488306007378}, "mining_b": {"calmar": -0.07916462889426253, "pass": false, "pool_n": 200, "pool_p50": 0.22222556566883284, "threshold": 0.8632990692456874}}} |
| `cells.w3_risk_v0_c80.verdict` | "falsified" |
| `cells.w3_risk_v0_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w3_risk_v0_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.047519251406684615, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": false, "calmar": -0.07916462889426253, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w3_risk_v0_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_v0_ramp"], "ok": true, "tail_enrich": {"mining_a": [0.9634384228591426, 1.065724977031365], "mining_b": [0.7317398551717895, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w3_risk_v0_ramp.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.047519251406684615, "pass": false, "pool_n": 200, "pool_p50": 0.11090837271162501, "threshold": 0.2613488306007378}, "mining_b": {"calmar": -0.07916462889426253, "pass": false, "pool_n": 200, "pool_p50": 0.22222556566883284, "threshold": 0.8632990692456874}}} |
| `cells.w3_risk_v0_ramp.verdict` | "falsified" |
| `cells.w5_eq_rnd_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_eq_rnd_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.08839701862803614, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 11, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.26790283786821295, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w5_eq_rnd_c100.C3` | {"neighbor_ok": true, "neighbors": ["w3_eq_rnd_c100", "w8_eq_rnd_c100"], "ok": true, "tail_enrich": {"mining_a": [1.2095150329764406, 1.065724977031365], "mining_b": [1.0345505183886137, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_eq_rnd_c100.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w5_eq_rnd_c100.verdict` | "falsified" |
| `cells.w5_eq_rnd_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_eq_rnd_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.09645853242364337, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 9, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.24828763734567183, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w5_eq_rnd_c80.C3` | {"neighbor_ok": true, "neighbors": ["w3_eq_rnd_c80", "w8_eq_rnd_c80"], "ok": true, "tail_enrich": {"mining_a": [1.2036639261199182, 1.065724977031365], "mining_b": [1.032126548101855, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_eq_rnd_c80.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w5_eq_rnd_c80.verdict` | "falsified" |
| `cells.w5_eq_rnd_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_eq_rnd_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.048390051444740054, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 6, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.1812236250040274, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w5_eq_rnd_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w3_eq_rnd_ramp", "w8_eq_rnd_ramp"], "ok": true, "tail_enrich": {"mining_a": [1.1173014466360862, 1.065724977031365], "mining_b": [0.9735004877978978, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_eq_rnd_ramp.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w5_eq_rnd_ramp.verdict` | "falsified" |
| `cells.w5_eq_v0_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_eq_v0_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.03434928016820294, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": false, "calmar": -0.07202452935840042, "calmar_ref": -0.0557062466969345, "dd_ok": false, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w5_eq_v0_c100.C3` | {"neighbor_ok": true, "neighbors": ["w3_eq_v0_c100", "w8_eq_v0_c100"], "ok": true, "tail_enrich": {"mining_a": [1.0436699013130593, 1.065724977031365], "mining_b": [0.6964984427282906, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_eq_v0_c100.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.03434928016820294, "pass": false, "pool_n": 200, "pool_p50": 0.08839701862803614, "threshold": 0.22346991613422057}, "mining_b": {"calmar": -0.07202452935840042, "pass": false, "pool_n": 200, "pool_p50": 0.26790283786821295, "threshold": 0.8422478473705312}}} |
| `cells.w5_eq_v0_c100.verdict` | "falsified" |
| `cells.w5_eq_v0_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_eq_v0_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": false, "calmar": 0.016235473854854188, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 6, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.08540646434438677, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w5_eq_v0_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w3_eq_v0_ramp", "w8_eq_v0_ramp"], "ok": true, "tail_enrich": {"mining_a": [0.9678979637411942, 1.065724977031365], "mining_b": [0.686468385210064, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_eq_v0_ramp.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.016235473854854188, "pass": false, "pool_n": 200, "pool_p50": 0.048390051444740054, "threshold": 0.15120702214124593}, "mining_b": {"calmar": 0.08540646434438677, "pass": false, "pool_n": 200, "pool_p50": 0.1812236250040274, "threshold": 0.7934073833910915}}} |
| `cells.w5_eq_v0_ramp.verdict` | "falsified" |
| `cells.w5_risk_rnd_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_risk_rnd_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.1118176184047549, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.24201727797871964, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w5_risk_rnd_c100.C3` | {"neighbor_ok": true, "neighbors": ["w3_risk_rnd_c100", "w8_risk_rnd_c100"], "ok": true, "tail_enrich": {"mining_a": [1.1890407285053843, 1.065724977031365], "mining_b": [0.998044364151549, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_risk_rnd_c100.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w5_risk_rnd_c100.verdict` | "falsified" |
| `cells.w5_risk_rnd_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_risk_rnd_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11118309245374605, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.24201727797871964, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w5_risk_rnd_c80.C3` | {"neighbor_ok": true, "neighbors": ["w3_risk_rnd_c80", "w8_risk_rnd_c80"], "ok": true, "tail_enrich": {"mining_a": [1.1890407285053843, 1.065724977031365], "mining_b": [0.998044364151549, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_risk_rnd_c80.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w5_risk_rnd_c80.verdict` | "falsified" |
| `cells.w5_risk_rnd_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_risk_rnd_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.07839540985166811, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.24343418844614073, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w5_risk_rnd_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w3_risk_rnd_ramp", "w8_risk_rnd_ramp"], "ok": true, "tail_enrich": {"mining_a": [1.1738889731038178, 1.065724977031365], "mining_b": [1.0530921633649215, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_risk_rnd_ramp.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w5_risk_rnd_ramp.verdict` | "falsified" |
| `cells.w5_risk_v0_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_risk_v0_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.04931263026648233, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 9, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": -0.041577589612537214, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w5_risk_v0_c100.C3` | {"neighbor_ok": true, "neighbors": ["w3_risk_v0_c100", "w8_risk_v0_c100"], "ok": true, "tail_enrich": {"mining_a": [1.0173683203846706, 1.065724977031365], "mining_b": [0.7859031834969297, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_risk_v0_c100.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04931263026648233, "pass": false, "pool_n": 200, "pool_p50": 0.1118176184047549, "threshold": 0.23405109133864363}, "mining_b": {"calmar": -0.041577589612537214, "pass": false, "pool_n": 200, "pool_p50": 0.24201727797871964, "threshold": 0.8306158949035568}}} |
| `cells.w5_risk_v0_c100.verdict` | "falsified" |
| `cells.w5_risk_v0_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_risk_v0_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.04931263026648233, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 9, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": -0.041577589612537214, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 2, "years_ok": false}}} |
| `cells.w5_risk_v0_c80.C3` | {"neighbor_ok": true, "neighbors": ["w3_risk_v0_c80", "w8_risk_v0_c80"], "ok": true, "tail_enrich": {"mining_a": [1.0173683203846706, 1.065724977031365], "mining_b": [0.7859031834969297, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_risk_v0_c80.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04931263026648233, "pass": false, "pool_n": 200, "pool_p50": 0.11118309245374605, "threshold": 0.23405109133864363}, "mining_b": {"calmar": -0.041577589612537214, "pass": false, "pool_n": 200, "pool_p50": 0.24201727797871964, "threshold": 0.8306158949035568}}} |
| `cells.w5_risk_v0_c80.verdict` | "falsified" |
| `cells.w5_risk_v0_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w5_risk_v0_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.06540845830467565, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": -0.0482433551539931, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w5_risk_v0_ramp.C3` | {"neighbor_ok": false, "neighbors": ["w3_risk_v0_ramp", "w8_risk_v0_ramp"], "ok": false, "tail_enrich": {"mining_a": [1.0230281476543257, 1.065724977031365], "mining_b": [0.7190901078558645, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w5_risk_v0_ramp.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.06540845830467565, "pass": false, "pool_n": 200, "pool_p50": 0.07839540985166811, "threshold": 0.19792396777996982}, "mining_b": {"calmar": -0.0482433551539931, "pass": false, "pool_n": 200, "pool_p50": 0.24343418844614073, "threshold": 0.963385961564375}}} |
| `cells.w5_risk_v0_ramp.verdict` | "falsified" |
| `cells.w8_eq_rnd_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_eq_rnd_c100.C2` | {"ok": true, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.10501803919935297, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 12, "years_ok": true}, "mining_b": {"beats_ref": true, "calmar": 0.3006640932030665, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_eq_rnd_c100.C3` | {"neighbor_ok": true, "neighbors": ["w5_eq_rnd_c100"], "ok": true, "tail_enrich": {"mining_a": [1.182538231297225, 1.065724977031365], "mining_b": [1.004909601637522, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_eq_rnd_c100.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w8_eq_rnd_c100.verdict` | "candidate" |
| `cells.w8_eq_rnd_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_eq_rnd_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11132336546477975, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 11, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.2783360895249906, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_eq_rnd_c80.C3` | {"neighbor_ok": true, "neighbors": ["w5_eq_rnd_c80"], "ok": true, "tail_enrich": {"mining_a": [1.18872382013001, 1.065724977031365], "mining_b": [1.02359323134478, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_eq_rnd_c80.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w8_eq_rnd_c80.verdict` | "falsified" |
| `cells.w8_eq_rnd_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_eq_rnd_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.057495129998480846, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.23948344783748818, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w8_eq_rnd_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w5_eq_rnd_ramp"], "ok": true, "tail_enrich": {"mining_a": [1.1183561372273318, 1.065724977031365], "mining_b": [0.9905595662428515, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_eq_rnd_ramp.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w8_eq_rnd_ramp.verdict` | "falsified" |
| `cells.w8_eq_v0_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_eq_v0_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.037389369027773726, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 8, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.024628085509004013, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w8_eq_v0_c100.C3` | {"neighbor_ok": false, "neighbors": ["w5_eq_v0_c100"], "ok": false, "tail_enrich": {"mining_a": [1.0314372858339156, 1.065724977031365], "mining_b": [0.8250699628415032, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_eq_v0_c100.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.037389369027773726, "pass": false, "pool_n": 200, "pool_p50": 0.10501803919935297, "threshold": 0.21552045119121452}, "mining_b": {"calmar": 0.024628085509004013, "pass": false, "pool_n": 200, "pool_p50": 0.3006640932030665, "threshold": 0.8276489940958988}}} |
| `cells.w8_eq_v0_c100.verdict` | "falsified" |
| `cells.w8_eq_v0_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_eq_v0_c80.C2` | {"ok": true, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.05116648592908639, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 13, "years_ok": true}, "mining_b": {"beats_ref": true, "calmar": 0.03348214955006977, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_eq_v0_c80.C3` | {"neighbor_ok": false, "neighbors": ["w5_eq_v0_c80"], "ok": false, "tail_enrich": {"mining_a": [1.069968775592507, 1.065724977031365], "mining_b": [0.8262691822453732, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_eq_v0_c80.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.05116648592908639, "pass": false, "pool_n": 200, "pool_p50": 0.11132336546477975, "threshold": 0.20950022067127325}, "mining_b": {"calmar": 0.03348214955006977, "pass": false, "pool_n": 200, "pool_p50": 0.2783360895249906, "threshold": 0.8361995412276215}}} |
| `cells.w8_eq_v0_c80.verdict` | "falsified" |
| `cells.w8_eq_v0_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_eq_v0_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": false, "calmar": 0.005363649054806556, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": -0.03134049519456679, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 1, "years_ok": false}}} |
| `cells.w8_eq_v0_ramp.C3` | {"neighbor_ok": false, "neighbors": ["w5_eq_v0_ramp"], "ok": false, "tail_enrich": {"mining_a": [0.878930592960177, 1.065724977031365], "mining_b": [0.6628167410539656, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_eq_v0_ramp.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.005363649054806556, "pass": false, "pool_n": 200, "pool_p50": 0.057495129998480846, "threshold": 0.1399999932842618}, "mining_b": {"calmar": -0.03134049519456679, "pass": false, "pool_n": 200, "pool_p50": 0.23948344783748818, "threshold": 0.7083893469812516}}} |
| `cells.w8_eq_v0_ramp.verdict` | "falsified" |
| `cells.w8_risk_rnd_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_risk_rnd_c100.C2` | {"ok": true, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11152598372855127, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 13, "years_ok": true}, "mining_b": {"beats_ref": true, "calmar": 0.2768366859457564, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_risk_rnd_c100.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_rnd_c100"], "ok": true, "tail_enrich": {"mining_a": [1.165160932263742, 1.065724977031365], "mining_b": [1.0147598303880483, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_risk_rnd_c100.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w8_risk_rnd_c100.verdict` | "candidate" |
| `cells.w8_risk_rnd_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_risk_rnd_c80.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.11132336546477975, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 11, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.27833608952499, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_risk_rnd_c80.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_rnd_c80"], "ok": true, "tail_enrich": {"mining_a": [1.18872382013001, 1.065724977031365], "mining_b": [1.02359323134478, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_risk_rnd_c80.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w8_risk_rnd_c80.verdict` | "falsified" |
| `cells.w8_risk_rnd_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_risk_rnd_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.057495129998480846, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.23948344783748823, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 3, "years_ok": true}}} |
| `cells.w8_risk_rnd_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_rnd_ramp"], "ok": true, "tail_enrich": {"mining_a": [1.1183561372273318, 1.065724977031365], "mining_b": [0.9905595662428515, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_risk_rnd_ramp.C4` | {"applicable": false, "note": "结构维度无天然零假设（预注册）", "state": "confirmed_pass"} |
| `cells.w8_risk_rnd_ramp.verdict` | "falsified" |
| `cells.w8_risk_v0_c100.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_risk_v0_c100.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.0428403530406717, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 10, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": 0.06403388224364936, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_risk_v0_c100.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_v0_c100"], "ok": true, "tail_enrich": {"mining_a": [1.0108848360563476, 1.065724977031365], "mining_b": [0.85808548151258, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_risk_v0_c100.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.0428403530406717, "pass": false, "pool_n": 200, "pool_p50": 0.11152598372855127, "threshold": 0.20994027938260557}, "mining_b": {"calmar": 0.06403388224364936, "pass": false, "pool_n": 200, "pool_p50": 0.2768366859457564, "threshold": 0.784619261691666}}} |
| `cells.w8_risk_v0_c100.verdict` | "falsified" |
| `cells.w8_risk_v0_c80.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_risk_v0_c80.C2` | {"ok": true, "windows": {"mining_a": {"beats_ref": true, "calmar": 0.05116648592908639, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 13, "years_ok": true}, "mining_b": {"beats_ref": true, "calmar": 0.03348214955006977, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 4, "years_ok": true}}} |
| `cells.w8_risk_v0_c80.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_v0_c80"], "ok": true, "tail_enrich": {"mining_a": [1.069968775592507, 1.065724977031365], "mining_b": [0.8262691822453732, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_risk_v0_c80.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.05116648592908639, "pass": false, "pool_n": 200, "pool_p50": 0.11132336546477975, "threshold": 0.20950022067127325}, "mining_b": {"calmar": 0.03348214955006977, "pass": false, "pool_n": 200, "pool_p50": 0.27833608952499, "threshold": 0.8361995412276222}}} |
| `cells.w8_risk_v0_c80.verdict` | "falsified" |
| `cells.w8_risk_v0_ramp.C1` | {"b_years_full": true, "min_taken": 100, "ok": true} |
| `cells.w8_risk_v0_ramp.C2` | {"ok": false, "windows": {"mining_a": {"beats_ref": false, "calmar": 0.005363649054806365, "calmar_ref": 0.02613952504296955, "dd_ok": true, "n_years": 17, "year_wins": 7, "years_ok": false}, "mining_b": {"beats_ref": true, "calmar": -0.03134049519456697, "calmar_ref": -0.0557062466969345, "dd_ok": true, "n_years": 4, "year_wins": 1, "years_ok": false}}} |
| `cells.w8_risk_v0_ramp.C3` | {"neighbor_ok": true, "neighbors": ["w5_risk_v0_ramp"], "ok": true, "tail_enrich": {"mining_a": [0.878930592960177, 1.065724977031365], "mining_b": [0.6628167410539656, 0.6372003192858968]}, "tail_ok": true} |
| `cells.w8_risk_v0_ramp.C4` | {"applicable": true, "m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.005363649054806365, "pass": false, "pool_n": 200, "pool_p50": 0.057495129998480846, "threshold": 0.1399999932842618}, "mining_b": {"calmar": -0.03134049519456697, "pass": false, "pool_n": 200, "pool_p50": 0.23948344783748823, "threshold": 0.7083893469812519}}} |
| `cells.w8_risk_v0_ramp.verdict` | "falsified" |
| `cost_sensitivity` | {"base_bps": 25.0, "side_bps": 50.0, "windows": {"mining_a": {"beats_ref_side": {"w8_eq_rnd_c100": true, "w8_risk_rnd_c100": true}, "calmar_side": {"w5_eq_v0_c80": -0.0030059811962922906, "w8_eq_rnd_c100": 0.05948960570637988, "w8_risk_rnd_c100": 0.07343588481889624}}, "mining_b": {"beats_ref_side": {"w8_eq_rnd_c100": true, "w8_risk_rnd_c100": true}, "calmar_side": {"w5_eq_v0_c80": -0.06219842446469273, "w8_eq_rnd_c100": 0.2510607420850048, "w8_risk_rnd_c100": 0.23058585749587523}}}} |
| `criteria_version` | "v0.685" |
| `desc.w10_eq_v0_c80.mining_a.cagr` | 0.019216243993375626 |
| `desc.w10_eq_v0_c80.mining_a.calmar` | {"max": 0.05495438072801882, "min": 0.012215989063906682, "p50": 0.03608392230485315} |
| `desc.w10_eq_v0_c80.mining_a.maxdd` | 0.5266818134400932 |
| `desc.w10_eq_v0_c80.mining_b.cagr` | 0.017738083460441256 |
| `desc.w10_eq_v0_c80.mining_b.calmar` | {"max": 0.1303196177370337, "min": -0.006551626667827497, "p50": 0.05769190943627854} |
| `desc.w10_eq_v0_c80.mining_b.maxdd` | 0.32951218665866006 |
| `desc.w20_eq_v0_c80.mining_a.cagr` | 0.04417128095033951 |
| `desc.w20_eq_v0_c80.mining_a.calmar` | {"max": 0.10001475495062793, "min": 0.07292584665863411, "p50": 0.08956042440825149} |
| `desc.w20_eq_v0_c80.mining_a.maxdd` | 0.4940083685340504 |
| `desc.w20_eq_v0_c80.mining_b.cagr` | 0.03435144636874177 |
| `desc.w20_eq_v0_c80.mining_b.calmar` | {"max": 0.1804094848519503, "min": 0.08316328442527729, "p50": 0.11352666952501803} |
| `desc.w20_eq_v0_c80.mining_b.maxdd` | 0.3009461427863591 |
| `desc.w3_eq_mcap_c80.mining_a.cagr` | 0.11101402631386659 |
| `desc.w3_eq_mcap_c80.mining_a.calmar` | {"max": 0.24350814625051256, "min": 0.19486621107725424, "p50": 0.2229189640614627} |
| `desc.w3_eq_mcap_c80.mining_a.maxdd` | 0.4981888222087173 |
| `desc.w3_eq_mcap_c80.mining_b.cagr` | 0.10761104635859309 |
| `desc.w3_eq_mcap_c80.mining_b.calmar` | {"max": 0.2520535760572854, "min": 0.2520535760572854, "p50": 0.2520535760572854} |
| `desc.w3_eq_mcap_c80.mining_b.maxdd` | 0.42693719344071446 |
| `desc.w5_eq_mcap_c80.mining_a.cagr` | 0.11204977605256805 |
| `desc.w5_eq_mcap_c80.mining_a.calmar` | {"max": 0.2505820479050605, "min": 0.2272116746589719, "p50": 0.23639352754242737} |
| `desc.w5_eq_mcap_c80.mining_a.maxdd` | 0.47278737913911156 |
| `desc.w5_eq_mcap_c80.mining_b.cagr` | 0.08440666590936852 |
| `desc.w5_eq_mcap_c80.mining_b.calmar` | {"max": 0.24381682870027976, "min": 0.24381682870027976, "p50": 0.24381682870027976} |
| `desc.w5_eq_mcap_c80.mining_b.maxdd` | 0.3461888433186387 |
| `desc.w8_eq_mcap_c80.mining_a.cagr` | 0.15915464498111886 |
| `desc.w8_eq_mcap_c80.mining_a.calmar` | {"max": 0.32433309738371174, "min": 0.27738644027100473, "p50": 0.3011416898227086} |
| `desc.w8_eq_mcap_c80.mining_a.maxdd` | 0.5315869332589783 |
| `desc.w8_eq_mcap_c80.mining_b.cagr` | 0.14854138723932242 |
| `desc.w8_eq_mcap_c80.mining_b.calmar` | {"max": 0.4236270032123082, "min": 0.4236270032123082, "p50": 0.4236270032123082} |
| `desc.w8_eq_mcap_c80.mining_b.maxdd` | 0.35064192346793877 |
| `grid.w3_eq_rnd_c100.mining_a.cagr` | 0.04764266156604646 |
| `grid.w3_eq_rnd_c100.mining_a.calmar` | {"max": 0.31385250380522817, "min": -0.02958226279411685, "p50": 0.10406551601668247} |
| `grid.w3_eq_rnd_c100.mining_a.flip_expo` | {"1": 0.6033289543170054, "2": 0.6049356111326176, "3": 0.6074100844948422} |
| `grid.w3_eq_rnd_c100.mining_a.maxdd` | 0.48090109776275497 |
| `grid.w3_eq_rnd_c100.mining_a.maxdd_realized` | 0.42993096503618494 |
| `grid.w3_eq_rnd_c100.mining_a.n_taken` | 492.0 |
| `grid.w3_eq_rnd_c100.mining_a.reach80_day3` | 0.017699115044247787 |
| `grid.w3_eq_rnd_c100.mining_a.tail_enrich` | 1.2134939773235884 |
| `grid.w3_eq_rnd_c100.mining_b.cagr` | 0.057563427892152186 |
| `grid.w3_eq_rnd_c100.mining_b.calmar` | {"max": 1.5968808031479123, "min": -0.12056816653138928, "p50": 0.22304779790890922} |
| `grid.w3_eq_rnd_c100.mining_b.flip_expo` | {"1": 0.5690337433535209, "2": 0.5690314486865435, "3": 0.5669686560019254} |
| `grid.w3_eq_rnd_c100.mining_b.maxdd` | 0.27393016772116274 |
| `grid.w3_eq_rnd_c100.mining_b.maxdd_realized` | 0.22635684349609164 |
| `grid.w3_eq_rnd_c100.mining_b.n_taken` | 125.0 |
| `grid.w3_eq_rnd_c100.mining_b.reach80_day3` | 0.0 |
| `grid.w3_eq_rnd_c100.mining_b.tail_enrich` | 0.9650352661648727 |
| `grid.w3_eq_rnd_c80.mining_a.cagr` | 0.047505511818694224 |
| `grid.w3_eq_rnd_c80.mining_a.calmar` | {"max": 0.3087315442830758, "min": -0.02958226279411685, "p50": 0.10174744224136201} |
| `grid.w3_eq_rnd_c80.mining_a.flip_expo` | {"1": 0.6031274652439707, "2": 0.6045944162818407, "3": 0.6069729867011432} |
| `grid.w3_eq_rnd_c80.mining_a.maxdd` | 0.48182146489940136 |
| `grid.w3_eq_rnd_c80.mining_a.maxdd_realized` | 0.42893512244342014 |
| `grid.w3_eq_rnd_c80.mining_a.n_taken` | 492.0 |
| `grid.w3_eq_rnd_c80.mining_a.reach80_day3` | 0.017699115044247787 |
| `grid.w3_eq_rnd_c80.mining_a.tail_enrich` | 1.2134137500103295 |
| `grid.w3_eq_rnd_c80.mining_b.cagr` | 0.05747696549273773 |
| `grid.w3_eq_rnd_c80.mining_b.calmar` | {"max": 1.5968808031479123, "min": -0.12056816653138928, "p50": 0.22304779790890922} |
| `grid.w3_eq_rnd_c80.mining_b.flip_expo` | {"1": 0.5689083395539968, "2": 0.5690200010999735, "3": 0.5669686560019254} |
| `grid.w3_eq_rnd_c80.mining_b.maxdd` | 0.2731219303572245 |
| `grid.w3_eq_rnd_c80.mining_b.maxdd_realized` | 0.22635684349609164 |
| `grid.w3_eq_rnd_c80.mining_b.n_taken` | 125.0 |
| `grid.w3_eq_rnd_c80.mining_b.reach80_day3` | 0.0 |
| `grid.w3_eq_rnd_c80.mining_b.tail_enrich` | 0.9650352661648727 |
| `grid.w3_eq_rnd_ramp.mining_a.cagr` | 0.028202693413447832 |
| `grid.w3_eq_rnd_ramp.mining_a.calmar` | {"max": 0.23317794791811441, "min": -0.05366837385887158, "p50": 0.056835955589521196} |
| `grid.w3_eq_rnd_ramp.mining_a.flip_expo` | {"1": 0.3838189251378024, "2": 0.47516212997213736, "3": 0.5975725212480546} |
| `grid.w3_eq_rnd_ramp.mining_a.maxdd` | 0.5129226502840387 |
| `grid.w3_eq_rnd_ramp.mining_a.maxdd_realized` | 0.4709683835462547 |
| `grid.w3_eq_rnd_ramp.mining_a.n_taken` | 468.0 |
| `grid.w3_eq_rnd_ramp.mining_a.reach80_day3` | 0.017699115044247787 |
| `grid.w3_eq_rnd_ramp.mining_a.tail_enrich` | 1.1663815938301192 |
| `grid.w3_eq_rnd_ramp.mining_b.cagr` | 0.05054190144177484 |
| `grid.w3_eq_rnd_ramp.mining_b.calmar` | {"max": 1.7662080132734645, "min": -0.16899382542904107, "p50": 0.1820850030485905} |
| `grid.w3_eq_rnd_ramp.mining_b.flip_expo` | {"1": 0.3810293354543821, "2": 0.468215119811342, "3": 0.5666000608587668} |
| `grid.w3_eq_rnd_ramp.mining_b.maxdd` | 0.26658356531066596 |
| `grid.w3_eq_rnd_ramp.mining_b.maxdd_realized` | 0.22864464465289958 |
| `grid.w3_eq_rnd_ramp.mining_b.n_taken` | 123.0 |
| `grid.w3_eq_rnd_ramp.mining_b.reach80_day3` | 0.0 |
| `grid.w3_eq_rnd_ramp.mining_b.tail_enrich` | 0.9959658836701571 |
| `grid.w3_eq_v0_c100.mining_a.cagr` | 0.020226944013007953 |
| `grid.w3_eq_v0_c100.mining_a.calmar` | {"max": 0.07962473237500119, "min": 0.009650263788661325, "p50": 0.03618562297677724} |
| `grid.w3_eq_v0_c100.mining_a.flip_expo` | {"1": 0.6052154848127764, "2": 0.6070798418763621, "3": 0.6079239713197448} |
| `grid.w3_eq_v0_c100.mining_a.maxdd` | 0.5863708138978403 |
| `grid.w3_eq_v0_c100.mining_a.maxdd_realized` | 0.5511062939856627 |
| `grid.w3_eq_v0_c100.mining_a.n_taken` | 538.0 |
| `grid.w3_eq_v0_c100.mining_a.reach80_day3` | 0.035398230088495575 |
| `grid.w3_eq_v0_c100.mining_a.tail_enrich` | 0.9616657640640338 |
| `grid.w3_eq_v0_c100.mining_b.cagr` | -0.03823192246280782 |
| `grid.w3_eq_v0_c100.mining_b.calmar` | {"max": -0.04221765813052865, "min": -0.14552342146193398, "p50": -0.09952004471043899} |
| `grid.w3_eq_v0_c100.mining_b.flip_expo` | {"1": 0.560806638014975, "2": 0.5627841331144641, "3": 0.5634982795600159} |
| `grid.w3_eq_v0_c100.mining_b.maxdd` | 0.39702145983608017 |
| `grid.w3_eq_v0_c100.mining_b.maxdd_realized` | 0.3786255041824993 |
| `grid.w3_eq_v0_c100.mining_b.n_taken` | 139.5 |
| `grid.w3_eq_v0_c100.mining_b.reach80_day3` | 0.0 |
| `grid.w3_eq_v0_c100.mining_b.tail_enrich` | 0.7317398551717895 |
| `grid.w3_eq_v0_c80.mining_a.cagr` | 0.021987776138758908 |
| `grid.w3_eq_v0_c80.mining_a.calmar` | {"max": 0.08020740480721147, "min": 0.010398636676772415, "p50": 0.03926812484456188} |
| `grid.w3_eq_v0_c80.mining_a.flip_expo` | {"1": 0.603734003331295, "2": 0.6054614253454064, "3": 0.6061767332685757} |
| `grid.w3_eq_v0_c80.mining_a.maxdd` | 0.5863708138978403 |
| `grid.w3_eq_v0_c80.mining_a.maxdd_realized` | 0.5511062939856627 |
| `grid.w3_eq_v0_c80.mining_a.n_taken` | 537.0 |
| `grid.w3_eq_v0_c80.mining_a.reach80_day3` | 0.02654867256637168 |
| `grid.w3_eq_v0_c80.mining_a.tail_enrich` | 0.9652176288872001 |
| `grid.w3_eq_v0_c80.mining_b.cagr` | -0.03823192246280782 |
| `grid.w3_eq_v0_c80.mining_b.calmar` | {"max": -0.04221765813052865, "min": -0.14552342146193398, "p50": -0.09952004471043899} |
| `grid.w3_eq_v0_c80.mining_b.flip_expo` | {"1": 0.560806638014975, "2": 0.5627841331144641, "3": 0.5634982795600159} |
| `grid.w3_eq_v0_c80.mining_b.maxdd` | 0.39702145983608017 |
| `grid.w3_eq_v0_c80.mining_b.maxdd_realized` | 0.3786255041824993 |
| `grid.w3_eq_v0_c80.mining_b.n_taken` | 139.5 |
| `grid.w3_eq_v0_c80.mining_b.reach80_day3` | 0.0 |
| `grid.w3_eq_v0_c80.mining_b.tail_enrich` | 0.7317398551717895 |
| `grid.w3_eq_v0_ramp.mining_a.cagr` | 0.03853561421423968 |
| `grid.w3_eq_v0_ramp.mining_a.calmar` | {"max": 0.09800943932392518, "min": 0.04043016408190842, "p50": 0.06775330758230977} |
| `grid.w3_eq_v0_ramp.mining_a.flip_expo` | {"1": 0.3890307747634607, "2": 0.4808823792174961, "3": 0.6057082700626818} |
| `grid.w3_eq_v0_ramp.mining_a.maxdd` | 0.5676590076757428 |
| `grid.w3_eq_v0_ramp.mining_a.maxdd_realized` | 0.5400502676623271 |
| `grid.w3_eq_v0_ramp.mining_a.n_taken` | 490.5 |
| `grid.w3_eq_v0_ramp.mining_a.reach80_day3` | 0.02654867256637168 |
| `grid.w3_eq_v0_ramp.mining_a.tail_enrich` | 0.9493418554187365 |
| `grid.w3_eq_v0_ramp.mining_b.cagr` | -8.32519570758139e-05 |
| `grid.w3_eq_v0_ramp.mining_b.calmar` | {"max": 0.16021732452412546, "min": -0.09691613756636408, "p50": -0.0006350169234849443} |
| `grid.w3_eq_v0_ramp.mining_b.flip_expo` | {"1": 0.3701731909451883, "2": 0.49282549984891444, "3": 0.5637707312744691} |
| `grid.w3_eq_v0_ramp.mining_b.maxdd` | 0.2697383482501338 |
| `grid.w3_eq_v0_ramp.mining_b.maxdd_realized` | 0.24990858748007405 |
| `grid.w3_eq_v0_ramp.mining_b.n_taken` | 138.5 |
| `grid.w3_eq_v0_ramp.mining_b.reach80_day3` | 0.0 |
| `grid.w3_eq_v0_ramp.mining_b.tail_enrich` | 0.6075495745016077 |
| `grid.w3_risk_rnd_c100.mining_a.cagr` | 0.028456050542103872 |
| `grid.w3_risk_rnd_c100.mining_a.calmar` | {"max": 0.32258087550607567, "min": -0.017258583265383414, "p50": 0.11050967705329859} |
| `grid.w3_risk_rnd_c100.mining_a.flip_expo` | {"1": 0.30347528629700926, "2": 0.30503812036126554, "3": 0.3068081720394754} |
| `grid.w3_risk_rnd_c100.mining_a.maxdd` | 0.2783073685369677 |
| `grid.w3_risk_rnd_c100.mining_a.maxdd_realized` | 0.23643396102984798 |
| `grid.w3_risk_rnd_c100.mining_a.n_taken` | 492.0 |
| `grid.w3_risk_rnd_c100.mining_a.reach80_day3` | 0.0 |
| `grid.w3_risk_rnd_c100.mining_a.tail_enrich` | 1.2134939773235884 |
| `grid.w3_risk_rnd_c100.mining_b.cagr` | 0.03146329087544286 |
| `grid.w3_risk_rnd_c100.mining_b.calmar` | {"max": 1.54850326379049, "min": -0.10174289744984712, "p50": 0.22222556566883284} |
| `grid.w3_risk_rnd_c100.mining_b.flip_expo` | {"1": 0.285134036824067, "2": 0.2853184983384016, "3": 0.28597491400189357} |
| `grid.w3_risk_rnd_c100.mining_b.maxdd` | 0.14620875074173062 |
| `grid.w3_risk_rnd_c100.mining_b.maxdd_realized` | 0.11864895185061522 |
| `grid.w3_risk_rnd_c100.mining_b.n_taken` | 125.0 |
| `grid.w3_risk_rnd_c100.mining_b.reach80_day3` | 0.0 |
| `grid.w3_risk_rnd_c100.mining_b.tail_enrich` | 0.9650352661648727 |
| `grid.w3_risk_rnd_c80.mining_a.cagr` | 0.028456050542103872 |
| `grid.w3_risk_rnd_c80.mining_a.calmar` | {"max": 0.32258087550607567, "min": -0.017258583265383414, "p50": 0.11050967705329859} |
| `grid.w3_risk_rnd_c80.mining_a.flip_expo` | {"1": 0.30347528629700926, "2": 0.30503812036126554, "3": 0.3068081720394754} |
| `grid.w3_risk_rnd_c80.mining_a.maxdd` | 0.2783073685369677 |
| `grid.w3_risk_rnd_c80.mining_a.maxdd_realized` | 0.23643396102984798 |
| `grid.w3_risk_rnd_c80.mining_a.n_taken` | 492.0 |
| `grid.w3_risk_rnd_c80.mining_a.reach80_day3` | 0.0 |
| `grid.w3_risk_rnd_c80.mining_a.tail_enrich` | 1.2134939773235884 |
| `grid.w3_risk_rnd_c80.mining_b.cagr` | 0.03146329087544286 |
| `grid.w3_risk_rnd_c80.mining_b.calmar` | {"max": 1.54850326379049, "min": -0.10174289744984712, "p50": 0.22222556566883284} |
| `grid.w3_risk_rnd_c80.mining_b.flip_expo` | {"1": 0.285134036824067, "2": 0.2853184983384016, "3": 0.28597491400189357} |
| `grid.w3_risk_rnd_c80.mining_b.maxdd` | 0.14620875074173062 |
| `grid.w3_risk_rnd_c80.mining_b.maxdd_realized` | 0.11864895185061522 |
| `grid.w3_risk_rnd_c80.mining_b.n_taken` | 125.0 |
| `grid.w3_risk_rnd_c80.mining_b.reach80_day3` | 0.0 |
| `grid.w3_risk_rnd_c80.mining_b.tail_enrich` | 0.9650352661648727 |
| `grid.w3_risk_rnd_ramp.mining_a.cagr` | 0.028755164468136085 |
| `grid.w3_risk_rnd_ramp.mining_a.calmar` | {"max": 0.32165774775248845, "min": -0.017258583265383414, "p50": 0.11090837271162501} |
| `grid.w3_risk_rnd_ramp.mining_a.flip_expo` | {"1": 0.3029955912310444, "2": 0.305096731707876, "3": 0.30682911509629296} |
| `grid.w3_risk_rnd_ramp.mining_a.maxdd` | 0.27801499700516696 |
| `grid.w3_risk_rnd_ramp.mining_a.maxdd_realized` | 0.23643396102984798 |
| `grid.w3_risk_rnd_ramp.mining_a.n_taken` | 492.0 |
| `grid.w3_risk_rnd_ramp.mining_a.reach80_day3` | 0.0 |
| `grid.w3_risk_rnd_ramp.mining_a.tail_enrich` | 1.2089292711474693 |
| `grid.w3_risk_rnd_ramp.mining_b.cagr` | 0.03146329087544286 |
| `grid.w3_risk_rnd_ramp.mining_b.calmar` | {"max": 1.54850326379049, "min": -0.10174289744984712, "p50": 0.22222556566883284} |
| `grid.w3_risk_rnd_ramp.mining_b.flip_expo` | {"1": 0.2850462398638738, "2": 0.2853184983384016, "3": 0.28597491400189357} |
| `grid.w3_risk_rnd_ramp.mining_b.maxdd` | 0.14620875074173062 |
| `grid.w3_risk_rnd_ramp.mining_b.maxdd_realized` | 0.11864895185061522 |
| `grid.w3_risk_rnd_ramp.mining_b.n_taken` | 125.0 |
| `grid.w3_risk_rnd_ramp.mining_b.reach80_day3` | 0.0 |
| `grid.w3_risk_rnd_ramp.mining_b.tail_enrich` | 0.9650352661648727 |
| `grid.w3_risk_v0_c100.mining_a.cagr` | 0.016214662851077977 |
| `grid.w3_risk_v0_c100.mining_a.calmar` | {"max": 0.08651665047041565, "min": 0.023627911807881256, "p50": 0.04889405755966131} |
| `grid.w3_risk_v0_c100.mining_a.flip_expo` | {"1": 0.30443647792231143, "2": 0.30645692012858783, "3": 0.3074059688846561} |
| `grid.w3_risk_v0_c100.mining_a.maxdd` | 0.3519405577608641 |
| `grid.w3_risk_v0_c100.mining_a.maxdd_realized` | 0.3237196782830144 |
| `grid.w3_risk_v0_c100.mining_a.n_taken` | 538.0 |
| `grid.w3_risk_v0_c100.mining_a.reach80_day3` | 0.0 |
| `grid.w3_risk_v0_c100.mining_a.tail_enrich` | 0.9616657640640338 |
| `grid.w3_risk_v0_c100.mining_b.cagr` | -0.01678674669666852 |
| `grid.w3_risk_v0_c100.mining_b.calmar` | {"max": -0.02515867600240973, "min": -0.12179397646623337, "p50": -0.07916462889426253} |
| `grid.w3_risk_v0_c100.mining_b.flip_expo` | {"1": 0.2812939547958162, "2": 0.2827544383266447, "3": 0.2834615281634441} |
| `grid.w3_risk_v0_c100.mining_b.maxdd` | 0.22021007103246137 |
| `grid.w3_risk_v0_c100.mining_b.maxdd_realized` | 0.20820988745729507 |
| `grid.w3_risk_v0_c100.mining_b.n_taken` | 139.5 |
| `grid.w3_risk_v0_c100.mining_b.reach80_day3` | 0.0 |
| `grid.w3_risk_v0_c100.mining_b.tail_enrich` | 0.7317398551717895 |
| `grid.w3_risk_v0_c80.mining_a.cagr` | 0.016214662851077977 |
| `grid.w3_risk_v0_c80.mining_a.calmar` | {"max": 0.08651665047041565, "min": 0.023627911807881256, "p50": 0.04889405755966131} |
| `grid.w3_risk_v0_c80.mining_a.flip_expo` | {"1": 0.30443647792231143, "2": 0.30645692012858783, "3": 0.3074059688846561} |
| `grid.w3_risk_v0_c80.mining_a.maxdd` | 0.3519405577608641 |
| `grid.w3_risk_v0_c80.mining_a.maxdd_realized` | 0.3237196782830144 |
| `grid.w3_risk_v0_c80.mining_a.n_taken` | 538.0 |
| `grid.w3_risk_v0_c80.mining_a.reach80_day3` | 0.0 |
| `grid.w3_risk_v0_c80.mining_a.tail_enrich` | 0.9616657640640338 |
| `grid.w3_risk_v0_c80.mining_b.cagr` | -0.01678674669666852 |
| `grid.w3_risk_v0_c80.mining_b.calmar` | {"max": -0.02515867600240973, "min": -0.12179397646623337, "p50": -0.07916462889426253} |
| `grid.w3_risk_v0_c80.mining_b.flip_expo` | {"1": 0.2812939547958162, "2": 0.2827544383266447, "3": 0.2834615281634441} |
| `grid.w3_risk_v0_c80.mining_b.maxdd` | 0.22021007103246137 |
| `grid.w3_risk_v0_c80.mining_b.maxdd_realized` | 0.20820988745729507 |
| `grid.w3_risk_v0_c80.mining_b.n_taken` | 139.5 |
| `grid.w3_risk_v0_c80.mining_b.reach80_day3` | 0.0 |
| `grid.w3_risk_v0_c80.mining_b.tail_enrich` | 0.7317398551717895 |
| `grid.w3_risk_v0_ramp.mining_a.cagr` | 0.016568572652704172 |
| `grid.w3_risk_v0_ramp.mining_a.calmar` | {"max": 0.08496862173902683, "min": 0.024096447073096473, "p50": 0.047519251406684615} |
| `grid.w3_risk_v0_ramp.mining_a.flip_expo` | {"1": 0.3026599341340046, "2": 0.30644256670380843, "3": 0.30740008951473047} |
| `grid.w3_risk_v0_ramp.mining_a.maxdd` | 0.3519405577608641 |
| `grid.w3_risk_v0_ramp.mining_a.maxdd_realized` | 0.3237196782830144 |
| `grid.w3_risk_v0_ramp.mining_a.n_taken` | 538.0 |
| `grid.w3_risk_v0_ramp.mining_a.reach80_day3` | 0.0 |
| `grid.w3_risk_v0_ramp.mining_a.tail_enrich` | 0.9634384228591426 |
| `grid.w3_risk_v0_ramp.mining_b.cagr` | -0.01678674669666852 |
| `grid.w3_risk_v0_ramp.mining_b.calmar` | {"max": -0.02515867600240973, "min": -0.12179397646623337, "p50": -0.07916462889426253} |
| `grid.w3_risk_v0_ramp.mining_b.flip_expo` | {"1": 0.2812939547958162, "2": 0.2827544383266447, "3": 0.2834615281634441} |
| `grid.w3_risk_v0_ramp.mining_b.maxdd` | 0.22021007103246137 |
| `grid.w3_risk_v0_ramp.mining_b.maxdd_realized` | 0.20820988745729507 |
| `grid.w3_risk_v0_ramp.mining_b.n_taken` | 139.5 |
| `grid.w3_risk_v0_ramp.mining_b.reach80_day3` | 0.0 |
| `grid.w3_risk_v0_ramp.mining_b.tail_enrich` | 0.7317398551717895 |
| `grid.w5_eq_rnd_c100.mining_a.cagr` | 0.05396615699638907 |
| `grid.w5_eq_rnd_c100.mining_a.calmar` | {"max": 0.26446450967889507, "min": -0.035833352905558065, "p50": 0.08839701862803614} |
| `grid.w5_eq_rnd_c100.mining_a.flip_expo` | {"1": 0.8969152299594852, "2": 0.9014417280210265, "3": 0.8986583302891624} |
| `grid.w5_eq_rnd_c100.mining_a.maxdd` | 0.5964726920900113 |
| `grid.w5_eq_rnd_c100.mining_a.maxdd_realized` | 0.542930884360491 |
| `grid.w5_eq_rnd_c100.mining_a.n_taken` | 695.0 |
| `grid.w5_eq_rnd_c100.mining_a.reach80_day3` | 0.9734513274336283 |
| `grid.w5_eq_rnd_c100.mining_a.tail_enrich` | 1.2095150329764406 |
| `grid.w5_eq_rnd_c100.mining_b.cagr` | 0.08833017952971545 |
| `grid.w5_eq_rnd_c100.mining_b.calmar` | {"max": 1.794504719271687, "min": -0.04750693967153986, "p50": 0.26790283786821295} |
| `grid.w5_eq_rnd_c100.mining_b.flip_expo` | {"1": 0.8950006533974851, "2": 0.8931067478171465, "3": 0.8851251576951772} |
| `grid.w5_eq_rnd_c100.mining_b.maxdd` | 0.3515580293030418 |
| `grid.w5_eq_rnd_c100.mining_b.maxdd_realized` | 0.297414184853929 |
| `grid.w5_eq_rnd_c100.mining_b.n_taken` | 180.5 |
| `grid.w5_eq_rnd_c100.mining_b.reach80_day3` | 0.9130434782608695 |
| `grid.w5_eq_rnd_c100.mining_b.tail_enrich` | 1.0345505183886137 |
| `grid.w5_eq_rnd_c80.mining_a.cagr` | 0.050586092498029145 |
| `grid.w5_eq_rnd_c80.mining_a.calmar` | {"max": 0.28754021193847085, "min": -0.021447662428286274, "p50": 0.09645853242364337} |
| `grid.w5_eq_rnd_c80.mining_a.flip_expo` | {"1": 0.7215267913799198, "2": 0.7267290558268595, "3": 0.7256077192366924} |
| `grid.w5_eq_rnd_c80.mining_a.maxdd` | 0.5165229782522656 |
| `grid.w5_eq_rnd_c80.mining_a.maxdd_realized` | 0.4654027286411325 |
| `grid.w5_eq_rnd_c80.mining_a.n_taken` | 694.0 |
| `grid.w5_eq_rnd_c80.mining_a.reach80_day3` | 0.5398230088495575 |
| `grid.w5_eq_rnd_c80.mining_a.tail_enrich` | 1.2036639261199182 |
| `grid.w5_eq_rnd_c80.mining_b.cagr` | 0.07525133967776776 |
| `grid.w5_eq_rnd_c80.mining_b.calmar` | {"max": 1.8484695656959171, "min": -0.07371939566142383, "p50": 0.24828763734567183} |
| `grid.w5_eq_rnd_c80.mining_b.flip_expo` | {"1": 0.7190669158229552, "2": 0.7181069032603005, "3": 0.7126950361143216} |
| `grid.w5_eq_rnd_c80.mining_b.maxdd` | 0.30237973974191334 |
| `grid.w5_eq_rnd_c80.mining_b.maxdd_realized` | 0.2546617895731089 |
| `grid.w5_eq_rnd_c80.mining_b.n_taken` | 183.0 |
| `grid.w5_eq_rnd_c80.mining_b.reach80_day3` | 0.6521739130434783 |
| `grid.w5_eq_rnd_c80.mining_b.tail_enrich` | 1.032126548101855 |
| `grid.w5_eq_rnd_ramp.mining_a.cagr` | 0.02603303246917632 |
| `grid.w5_eq_rnd_ramp.mining_a.calmar` | {"max": 0.23173917346057427, "min": -0.042400428678491225, "p50": 0.048390051444740054} |
| `grid.w5_eq_rnd_ramp.mining_a.flip_expo` | {"1": 0.3705616420437182, "2": 0.49920026814114926, "3": 0.6772030530559672} |
| `grid.w5_eq_rnd_ramp.mining_a.maxdd` | 0.566620761725174 |
| `grid.w5_eq_rnd_ramp.mining_a.maxdd_realized` | 0.5242023215386632 |
| `grid.w5_eq_rnd_ramp.mining_a.n_taken` | 656.0 |
| `grid.w5_eq_rnd_ramp.mining_a.reach80_day3` | 0.2831858407079646 |
| `grid.w5_eq_rnd_ramp.mining_a.tail_enrich` | 1.1173014466360862 |
| `grid.w5_eq_rnd_ramp.mining_b.cagr` | 0.050281458830249925 |
| `grid.w5_eq_rnd_ramp.mining_b.calmar` | {"max": 1.527592124094295, "min": -0.11548959117745619, "p50": 0.1812236250040274} |
| `grid.w5_eq_rnd_ramp.mining_b.flip_expo` | {"1": 0.34936764119345837, "2": 0.4754432150665245, "3": 0.6514286757774532} |
| `grid.w5_eq_rnd_ramp.mining_b.maxdd` | 0.3002374793902861 |
| `grid.w5_eq_rnd_ramp.mining_b.maxdd_realized` | 0.2594638952245939 |
| `grid.w5_eq_rnd_ramp.mining_b.n_taken` | 175.0 |
| `grid.w5_eq_rnd_ramp.mining_b.reach80_day3` | 0.30434782608695654 |
| `grid.w5_eq_rnd_ramp.mining_b.tail_enrich` | 0.9735004877978978 |
| `grid.w5_eq_v0_c100.mining_a.cagr` | 0.022466231646597112 |
| `grid.w5_eq_v0_c100.mining_a.calmar` | {"max": 0.0580859281447531, "min": 0.007041064997659284, "p50": 0.03434928016820294} |
| `grid.w5_eq_v0_c100.mining_a.flip_expo` | {"1": 0.9004908814824161, "2": 0.9082225767754732, "3": 0.9067668020205049} |
| `grid.w5_eq_v0_c100.mining_a.maxdd` | 0.6593315034763112 |
| `grid.w5_eq_v0_c100.mining_a.maxdd_realized` | 0.6190048085714661 |
| `grid.w5_eq_v0_c100.mining_a.n_taken` | 740.0 |
| `grid.w5_eq_v0_c100.mining_a.reach80_day3` | 0.9734513274336283 |
| `grid.w5_eq_v0_c100.mining_a.tail_enrich` | 1.0436699013130593 |
| `grid.w5_eq_v0_c100.mining_b.cagr` | -0.03808087026416884 |
| `grid.w5_eq_v0_c100.mining_b.calmar` | {"max": -0.015511506250209715, "min": -0.12262196541896962, "p50": -0.07202452935840042} |
| `grid.w5_eq_v0_c100.mining_b.flip_expo` | {"1": 0.8834286302251544, "2": 0.8849228224155421, "3": 0.8771215054828441} |
| `grid.w5_eq_v0_c100.mining_b.maxdd` | 0.5376700111986168 |
| `grid.w5_eq_v0_c100.mining_b.maxdd_realized` | 0.5108755238746246 |
| `grid.w5_eq_v0_c100.mining_b.n_taken` | 202.0 |
| `grid.w5_eq_v0_c100.mining_b.reach80_day3` | 0.9130434782608695 |
| `grid.w5_eq_v0_c100.mining_b.tail_enrich` | 0.6964984427282906 |
| `grid.w5_eq_v0_c80.mining_a.cagr` | 0.015790470665075884 |
| `grid.w5_eq_v0_c80.mining_a.calmar` | {"max": 0.06186047471336821, "min": 0.009576110087230388, "p50": 0.02613952504296955} |
| `grid.w5_eq_v0_c80.mining_a.flip_expo` | {"1": 0.7243691841447628, "2": 0.7328433124231619, "3": 0.7334197816038917} |
| `grid.w5_eq_v0_c80.mining_a.maxdd` | 0.6176732804986379 |
| `grid.w5_eq_v0_c80.mining_a.maxdd_realized` | 0.5732647023905635 |
| `grid.w5_eq_v0_c80.mining_a.n_taken` | 748.0 |
| `grid.w5_eq_v0_c80.mining_a.reach80_day3` | 0.584070796460177 |
| `grid.w5_eq_v0_c80.mining_a.tail_enrich` | 1.065724977031365 |
| `grid.w5_eq_v0_c80.mining_b.cagr` | -0.02652439646334509 |
| `grid.w5_eq_v0_c80.mining_b.calmar` | {"max": 0.014490348637037555, "min": -0.1336807606820688, "p50": -0.0557062466969345} |
| `grid.w5_eq_v0_c80.mining_b.flip_expo` | {"1": 0.7198295352582764, "2": 0.7212614843660474, "3": 0.7093611755967004} |
| `grid.w5_eq_v0_c80.mining_b.maxdd` | 0.4664649112400503 |
| `grid.w5_eq_v0_c80.mining_b.maxdd_realized` | 0.4414148114494073 |
| `grid.w5_eq_v0_c80.mining_b.n_taken` | 208.5 |
| `grid.w5_eq_v0_c80.mining_b.reach80_day3` | 0.6956521739130435 |
| `grid.w5_eq_v0_c80.mining_b.tail_enrich` | 0.6372003192858968 |
| `grid.w5_eq_v0_ramp.mining_a.cagr` | 0.010736126318755757 |
| `grid.w5_eq_v0_ramp.mining_a.calmar` | {"max": 0.03821725748331511, "min": -0.02009643318639166, "p50": 0.016235473854854188} |
| `grid.w5_eq_v0_ramp.mining_a.flip_expo` | {"1": 0.37313553835486035, "2": 0.504623931539157, "3": 0.6802628300995819} |
| `grid.w5_eq_v0_ramp.mining_a.maxdd` | 0.6582970593683881 |
| `grid.w5_eq_v0_ramp.mining_a.maxdd_realized` | 0.6348238367901533 |
| `grid.w5_eq_v0_ramp.mining_a.n_taken` | 684.5 |
| `grid.w5_eq_v0_ramp.mining_a.reach80_day3` | 0.2831858407079646 |
| `grid.w5_eq_v0_ramp.mining_a.tail_enrich` | 0.9678979637411942 |
| `grid.w5_eq_v0_ramp.mining_b.cagr` | 0.024480844519552125 |
| `grid.w5_eq_v0_ramp.mining_b.calmar` | {"max": 0.19085283347424123, "min": 0.0023916606628203714, "p50": 0.08540646434438677} |
| `grid.w5_eq_v0_ramp.mining_b.flip_expo` | {"1": 0.3419611054765097, "2": 0.4742953243286572, "3": 0.6569790459066128} |
| `grid.w5_eq_v0_ramp.mining_b.maxdd` | 0.2932068641892286 |
| `grid.w5_eq_v0_ramp.mining_b.maxdd_realized` | 0.29127516903490297 |
| `grid.w5_eq_v0_ramp.mining_b.n_taken` | 190.5 |
| `grid.w5_eq_v0_ramp.mining_b.reach80_day3` | 0.391304347826087 |
| `grid.w5_eq_v0_ramp.mining_b.tail_enrich` | 0.686468385210064 |
| `grid.w5_risk_rnd_c100.mining_a.cagr` | 0.04457049991425299 |
| `grid.w5_risk_rnd_c100.mining_a.calmar` | {"max": 0.27955972874478385, "min": -0.0017610755505199308, "p50": 0.1118176184047549} |
| `grid.w5_risk_rnd_c100.mining_a.flip_expo` | {"1": 0.49824973567093167, "2": 0.5033779035635466, "3": 0.5048812291393303} |
| `grid.w5_risk_rnd_c100.mining_a.maxdd` | 0.39178759441991273 |
| `grid.w5_risk_rnd_c100.mining_a.maxdd_realized` | 0.3519494797690257 |
| `grid.w5_risk_rnd_c100.mining_a.n_taken` | 811.0 |
| `grid.w5_risk_rnd_c100.mining_a.reach80_day3` | 0.0 |
| `grid.w5_risk_rnd_c100.mining_a.tail_enrich` | 1.1890407285053843 |
| `grid.w5_risk_rnd_c100.mining_b.cagr` | 0.05380589492536847 |
| `grid.w5_risk_rnd_c100.mining_b.calmar` | {"max": 1.123689298337944, "min": -0.06264419552722525, "p50": 0.24201727797871964} |
| `grid.w5_risk_rnd_c100.mining_b.flip_expo` | {"1": 0.47447528577914244, "2": 0.4747337730629536, "3": 0.4760127293985604} |
| `grid.w5_risk_rnd_c100.mining_b.maxdd` | 0.21907198614409165 |
| `grid.w5_risk_rnd_c100.mining_b.maxdd_realized` | 0.1810256235291673 |
| `grid.w5_risk_rnd_c100.mining_b.n_taken` | 209.0 |
| `grid.w5_risk_rnd_c100.mining_b.reach80_day3` | 0.0 |
| `grid.w5_risk_rnd_c100.mining_b.tail_enrich` | 0.998044364151549 |
| `grid.w5_risk_rnd_c80.mining_a.cagr` | 0.04457049991425299 |
| `grid.w5_risk_rnd_c80.mining_a.calmar` | {"max": 0.27955972874478385, "min": -0.0017610755505199308, "p50": 0.11118309245374605} |
| `grid.w5_risk_rnd_c80.mining_a.flip_expo` | {"1": 0.49824973567093167, "2": 0.5033779035635466, "3": 0.5048468624527193} |
| `grid.w5_risk_rnd_c80.mining_a.maxdd` | 0.39178759441991273 |
| `grid.w5_risk_rnd_c80.mining_a.maxdd_realized` | 0.3519494797690257 |
| `grid.w5_risk_rnd_c80.mining_a.n_taken` | 811.0 |
| `grid.w5_risk_rnd_c80.mining_a.reach80_day3` | 0.0 |
| `grid.w5_risk_rnd_c80.mining_a.tail_enrich` | 1.1890407285053843 |
| `grid.w5_risk_rnd_c80.mining_b.cagr` | 0.05380589492536847 |
| `grid.w5_risk_rnd_c80.mining_b.calmar` | {"max": 1.123689298337944, "min": -0.06264419552722525, "p50": 0.24201727797871964} |
| `grid.w5_risk_rnd_c80.mining_b.flip_expo` | {"1": 0.47447528577914244, "2": 0.4747337730629536, "3": 0.4760127293985604} |
| `grid.w5_risk_rnd_c80.mining_b.maxdd` | 0.21907198614409165 |
| `grid.w5_risk_rnd_c80.mining_b.maxdd_realized` | 0.1810256235291673 |
| `grid.w5_risk_rnd_c80.mining_b.n_taken` | 209.0 |
| `grid.w5_risk_rnd_c80.mining_b.reach80_day3` | 0.0 |
| `grid.w5_risk_rnd_c80.mining_b.tail_enrich` | 0.998044364151549 |
| `grid.w5_risk_rnd_ramp.mining_a.cagr` | 0.033888720501255465 |
| `grid.w5_risk_rnd_ramp.mining_a.calmar` | {"max": 0.2298692782836994, "min": -0.004652532747542852, "p50": 0.07839540985166811} |
| `grid.w5_risk_rnd_ramp.mining_a.flip_expo` | {"1": 0.3699973353891031, "2": 0.49502824760374253, "3": 0.500881479487178} |
| `grid.w5_risk_rnd_ramp.mining_a.maxdd` | 0.4187374996800952 |
| `grid.w5_risk_rnd_ramp.mining_a.maxdd_realized` | 0.37725663670383647 |
| `grid.w5_risk_rnd_ramp.mining_a.n_taken` | 791.5 |
| `grid.w5_risk_rnd_ramp.mining_a.reach80_day3` | 0.0 |
| `grid.w5_risk_rnd_ramp.mining_a.tail_enrich` | 1.1738889731038178 |
| `grid.w5_risk_rnd_ramp.mining_b.cagr` | 0.05264216818315304 |
| `grid.w5_risk_rnd_ramp.mining_b.calmar` | {"max": 1.2483715514558866, "min": -0.10141120014513329, "p50": 0.24343418844614073} |
| `grid.w5_risk_rnd_ramp.mining_b.flip_expo` | {"1": 0.37071289600485946, "2": 0.4751406557499701, "3": 0.47630905827861714} |
| `grid.w5_risk_rnd_ramp.mining_b.maxdd` | 0.2168456769908536 |
| `grid.w5_risk_rnd_ramp.mining_b.maxdd_realized` | 0.18225395089862984 |
| `grid.w5_risk_rnd_ramp.mining_b.n_taken` | 206.0 |
| `grid.w5_risk_rnd_ramp.mining_b.reach80_day3` | 0.0 |
| `grid.w5_risk_rnd_ramp.mining_b.tail_enrich` | 1.0530921633649215 |
| `grid.w5_risk_v0_c100.mining_a.cagr` | 0.021795901891649927 |
| `grid.w5_risk_v0_c100.mining_a.calmar` | {"max": 0.08028575757396077, "min": 0.017704862666139614, "p50": 0.04931263026648233} |
| `grid.w5_risk_v0_c100.mining_a.flip_expo` | {"1": 0.49938416402418884, "2": 0.5052120398927339, "3": 0.5063155092106499} |
| `grid.w5_risk_v0_c100.mining_a.maxdd` | 0.4454401201309014 |
| `grid.w5_risk_v0_c100.mining_a.maxdd_realized` | 0.40875651705147165 |
| `grid.w5_risk_v0_c100.mining_a.n_taken` | 887.0 |
| `grid.w5_risk_v0_c100.mining_a.reach80_day3` | 0.0 |
| `grid.w5_risk_v0_c100.mining_a.tail_enrich` | 1.0173683203846706 |
| `grid.w5_risk_v0_c100.mining_b.cagr` | -0.0130575549307958 |
| `grid.w5_risk_v0_c100.mining_b.calmar` | {"max": 0.007327915388544562, "min": -0.1067337417891978, "p50": -0.041577589612537214} |
| `grid.w5_risk_v0_c100.mining_b.flip_expo` | {"1": 0.46853387006088343, "2": 0.4701037714184418, "3": 0.46971096318342964} |
| `grid.w5_risk_v0_c100.mining_b.maxdd` | 0.31017830912504296 |
| `grid.w5_risk_v0_c100.mining_b.maxdd_realized` | 0.28950424491574844 |
| `grid.w5_risk_v0_c100.mining_b.n_taken` | 232.5 |
| `grid.w5_risk_v0_c100.mining_b.reach80_day3` | 0.0 |
| `grid.w5_risk_v0_c100.mining_b.tail_enrich` | 0.7859031834969297 |
| `grid.w5_risk_v0_c80.mining_a.cagr` | 0.021795901891649927 |
| `grid.w5_risk_v0_c80.mining_a.calmar` | {"max": 0.08028575757396077, "min": 0.017704862666139614, "p50": 0.04931263026648233} |
| `grid.w5_risk_v0_c80.mining_a.flip_expo` | {"1": 0.49938416402418884, "2": 0.5052120398927339, "3": 0.5063155092106499} |
| `grid.w5_risk_v0_c80.mining_a.maxdd` | 0.4454401201309014 |
| `grid.w5_risk_v0_c80.mining_a.maxdd_realized` | 0.40875651705147165 |
| `grid.w5_risk_v0_c80.mining_a.n_taken` | 887.0 |
| `grid.w5_risk_v0_c80.mining_a.reach80_day3` | 0.0 |
| `grid.w5_risk_v0_c80.mining_a.tail_enrich` | 1.0173683203846706 |
| `grid.w5_risk_v0_c80.mining_b.cagr` | -0.0130575549307958 |
| `grid.w5_risk_v0_c80.mining_b.calmar` | {"max": 0.007327915388544562, "min": -0.1067337417891978, "p50": -0.041577589612537214} |
| `grid.w5_risk_v0_c80.mining_b.flip_expo` | {"1": 0.46853387006088343, "2": 0.4701037714184418, "3": 0.46971096318342964} |
| `grid.w5_risk_v0_c80.mining_b.maxdd` | 0.31017830912504296 |
| `grid.w5_risk_v0_c80.mining_b.maxdd_realized` | 0.28950424491574844 |
| `grid.w5_risk_v0_c80.mining_b.n_taken` | 232.5 |
| `grid.w5_risk_v0_c80.mining_b.reach80_day3` | 0.0 |
| `grid.w5_risk_v0_c80.mining_b.tail_enrich` | 0.7859031834969297 |
| `grid.w5_risk_v0_ramp.mining_a.cagr` | 0.029415934132984156 |
| `grid.w5_risk_v0_ramp.mining_a.calmar` | {"max": 0.08573161931256969, "min": 0.0438740828851775, "p50": 0.06540845830467565} |
| `grid.w5_risk_v0_ramp.mining_a.flip_expo` | {"1": 0.37132531851695993, "2": 0.49940666442750975, "3": 0.5070324567593462} |
| `grid.w5_risk_v0_ramp.mining_a.maxdd` | 0.4541854504374027 |
| `grid.w5_risk_v0_ramp.mining_a.maxdd_realized` | 0.42903731481719054 |
| `grid.w5_risk_v0_ramp.mining_a.n_taken` | 836.5 |
| `grid.w5_risk_v0_ramp.mining_a.reach80_day3` | 0.0 |
| `grid.w5_risk_v0_ramp.mining_a.tail_enrich` | 1.0230281476543257 |
| `grid.w5_risk_v0_ramp.mining_b.cagr` | -0.013671039242684091 |
| `grid.w5_risk_v0_ramp.mining_b.calmar` | {"max": 0.05494835599748569, "min": -0.11038983210699568, "p50": -0.0482433551539931} |
| `grid.w5_risk_v0_ramp.mining_b.flip_expo` | {"1": 0.3661331813705193, "2": 0.46804968547664194, "3": 0.4696111874273934} |
| `grid.w5_risk_v0_ramp.mining_b.maxdd` | 0.29343558477018894 |
| `grid.w5_risk_v0_ramp.mining_b.maxdd_realized` | 0.2766026765282608 |
| `grid.w5_risk_v0_ramp.mining_b.n_taken` | 229.0 |
| `grid.w5_risk_v0_ramp.mining_b.reach80_day3` | 0.0 |
| `grid.w5_risk_v0_ramp.mining_b.tail_enrich` | 0.7190901078558645 |
| `grid.w8_eq_rnd_c100.mining_a.cagr` | 0.06263842172039769 |
| `grid.w8_eq_rnd_c100.mining_a.calmar` | {"max": 0.27510748352458675, "min": 0.01708037227456334, "p50": 0.10501803919935297} |
| `grid.w8_eq_rnd_c100.mining_a.flip_expo` | {"1": 0.9090961935512825, "2": 0.918282199644663, "3": 0.9195323149224509} |
| `grid.w8_eq_rnd_c100.mining_a.maxdd` | 0.5931236706089245 |
| `grid.w8_eq_rnd_c100.mining_a.maxdd_realized` | 0.54645323271618 |
| `grid.w8_eq_rnd_c100.mining_a.n_taken` | 1166.0 |
| `grid.w8_eq_rnd_c100.mining_a.reach80_day3` | 0.9734513274336283 |
| `grid.w8_eq_rnd_c100.mining_a.tail_enrich` | 1.182538231297225 |
| `grid.w8_eq_rnd_c100.mining_b.cagr` | 0.0986399224665313 |
| `grid.w8_eq_rnd_c100.mining_b.calmar` | {"max": 1.624487243801863, "min": -0.01860252388763926, "p50": 0.3006640932030665} |
| `grid.w8_eq_rnd_c100.mining_b.flip_expo` | {"1": 0.9049707757581685, "2": 0.9024380212873166, "3": 0.8963046026443009} |
| `grid.w8_eq_rnd_c100.mining_b.maxdd` | 0.3393786002992695 |
| `grid.w8_eq_rnd_c100.mining_b.maxdd_realized` | 0.28848925020577354 |
| `grid.w8_eq_rnd_c100.mining_b.n_taken` | 301.0 |
| `grid.w8_eq_rnd_c100.mining_b.reach80_day3` | 0.9130434782608695 |
| `grid.w8_eq_rnd_c100.mining_b.tail_enrich` | 1.004909601637522 |
| `grid.w8_eq_rnd_c80.mining_a.cagr` | 0.05675766701546037 |
| `grid.w8_eq_rnd_c80.mining_a.calmar` | {"max": 0.2878830737079173, "min": 0.03166058277786697, "p50": 0.11132336546477975} |
| `grid.w8_eq_rnd_c80.mining_a.flip_expo` | {"1": 0.7288993922899505, "2": 0.7377402664357533, "3": 0.7403169662561191} |
| `grid.w8_eq_rnd_c80.mining_a.maxdd` | 0.5114501033715448 |
| `grid.w8_eq_rnd_c80.mining_a.maxdd_realized` | 0.46252588805228323 |
| `grid.w8_eq_rnd_c80.mining_a.n_taken` | 1165.0 |
| `grid.w8_eq_rnd_c80.mining_a.reach80_day3` | 0.49557522123893805 |
| `grid.w8_eq_rnd_c80.mining_a.tail_enrich` | 1.18872382013001 |
| `grid.w8_eq_rnd_c80.mining_b.cagr` | 0.08223713419720036 |
| `grid.w8_eq_rnd_c80.mining_b.calmar` | {"max": 1.2980913554705271, "min": -0.021758579624124093, "p50": 0.2783360895249906} |
| `grid.w8_eq_rnd_c80.mining_b.flip_expo` | {"1": 0.7257215466520504, "2": 0.7255311750604756, "3": 0.7219164953681294} |
| `grid.w8_eq_rnd_c80.mining_b.maxdd` | 0.2852304643225264 |
| `grid.w8_eq_rnd_c80.mining_b.maxdd_realized` | 0.2395135485037535 |
| `grid.w8_eq_rnd_c80.mining_b.n_taken` | 303.0 |
| `grid.w8_eq_rnd_c80.mining_b.reach80_day3` | 0.6086956521739131 |
| `grid.w8_eq_rnd_c80.mining_b.tail_enrich` | 1.02359323134478 |
| `grid.w8_eq_rnd_ramp.mining_a.cagr` | 0.030954374691988695 |
| `grid.w8_eq_rnd_ramp.mining_a.calmar` | {"max": 0.1871276579929493, "min": -0.027179423806182327, "p50": 0.057495129998480846} |
| `grid.w8_eq_rnd_ramp.mining_a.flip_expo` | {"1": 0.39862534028919994, "2": 0.5332130340999582, "3": 0.7052259581978745} |
| `grid.w8_eq_rnd_ramp.mining_a.maxdd` | 0.5637989218168278 |
| `grid.w8_eq_rnd_ramp.mining_a.maxdd_realized` | 0.5258842824314955 |
| `grid.w8_eq_rnd_ramp.mining_a.n_taken` | 1105.0 |
| `grid.w8_eq_rnd_ramp.mining_a.reach80_day3` | 0.2831858407079646 |
| `grid.w8_eq_rnd_ramp.mining_a.tail_enrich` | 1.1183561372273318 |
| `grid.w8_eq_rnd_ramp.mining_b.cagr` | 0.06804381460490927 |
| `grid.w8_eq_rnd_ramp.mining_b.calmar` | {"max": 0.9778986173221971, "min": -0.08819849917981801, "p50": 0.23948344783748818} |
| `grid.w8_eq_rnd_ramp.mining_b.flip_expo` | {"1": 0.3946753235411594, "2": 0.5223822352601413, "3": 0.6876173269998744} |
| `grid.w8_eq_rnd_ramp.mining_b.maxdd` | 0.2886112813745979 |
| `grid.w8_eq_rnd_ramp.mining_b.maxdd_realized` | 0.24774530771469488 |
| `grid.w8_eq_rnd_ramp.mining_b.n_taken` | 294.0 |
| `grid.w8_eq_rnd_ramp.mining_b.reach80_day3` | 0.2608695652173913 |
| `grid.w8_eq_rnd_ramp.mining_b.tail_enrich` | 0.9905595662428515 |
| `grid.w8_eq_v0_c100.mining_a.cagr` | 0.022763163873280257 |
| `grid.w8_eq_v0_c100.mining_a.calmar` | {"max": 0.06359499047366168, "min": 0.006160243219769934, "p50": 0.037389369027773726} |
| `grid.w8_eq_v0_c100.mining_a.flip_expo` | {"1": 0.9095668182034142, "2": 0.9180725097031244, "3": 0.9209538195431758} |
| `grid.w8_eq_v0_c100.mining_a.maxdd` | 0.5991693585219677 |
| `grid.w8_eq_v0_c100.mining_a.maxdd_realized` | 0.5777831647630409 |
| `grid.w8_eq_v0_c100.mining_a.n_taken` | 1243.5 |
| `grid.w8_eq_v0_c100.mining_a.reach80_day3` | 0.9734513274336283 |
| `grid.w8_eq_v0_c100.mining_a.tail_enrich` | 1.0314372858339156 |
| `grid.w8_eq_v0_c100.mining_b.cagr` | 0.010867035514935064 |
| `grid.w8_eq_v0_c100.mining_b.calmar` | {"max": 0.11247560210273688, "min": -0.044803173937740096, "p50": 0.024628085509004013} |
| `grid.w8_eq_v0_c100.mining_b.flip_expo` | {"1": 0.8909360621881697, "2": 0.8917452698676666, "3": 0.8868293951057613} |
| `grid.w8_eq_v0_c100.mining_b.maxdd` | 0.4535973174447707 |
| `grid.w8_eq_v0_c100.mining_b.maxdd_realized` | 0.43573034119071474 |
| `grid.w8_eq_v0_c100.mining_b.n_taken` | 346.5 |
| `grid.w8_eq_v0_c100.mining_b.reach80_day3` | 0.9130434782608695 |
| `grid.w8_eq_v0_c100.mining_b.tail_enrich` | 0.8250699628415032 |
| `grid.w8_eq_v0_c80.mining_a.cagr` | 0.027509789621506076 |
| `grid.w8_eq_v0_c80.mining_a.calmar` | {"max": 0.07736401660091384, "min": 0.02348422088533797, "p50": 0.05116648592908639} |
| `grid.w8_eq_v0_c80.mining_a.flip_expo` | {"1": 0.7329602275669036, "2": 0.7417479633064334, "3": 0.7438326474860762} |
| `grid.w8_eq_v0_c80.mining_a.maxdd` | 0.5256563753533416 |
| `grid.w8_eq_v0_c80.mining_a.maxdd_realized` | 0.5025745025556363 |
| `grid.w8_eq_v0_c80.mining_a.n_taken` | 1241.0 |
| `grid.w8_eq_v0_c80.mining_a.reach80_day3` | 0.5398230088495575 |
| `grid.w8_eq_v0_c80.mining_a.tail_enrich` | 1.069968775592507 |
| `grid.w8_eq_v0_c80.mining_b.cagr` | 0.01179918631626442 |
| `grid.w8_eq_v0_c80.mining_b.calmar` | {"max": 0.1165721957687761, "min": -0.04093682609130883, "p50": 0.03348214955006977} |
| `grid.w8_eq_v0_c80.mining_b.flip_expo` | {"1": 0.7187053800003986, "2": 0.7242095253716175, "3": 0.7218470774795486} |
| `grid.w8_eq_v0_c80.mining_b.maxdd` | 0.3599634662122898 |
| `grid.w8_eq_v0_c80.mining_b.maxdd_realized` | 0.34078378553353383 |
| `grid.w8_eq_v0_c80.mining_b.n_taken` | 346.5 |
| `grid.w8_eq_v0_c80.mining_b.reach80_day3` | 0.6956521739130435 |
| `grid.w8_eq_v0_c80.mining_b.tail_enrich` | 0.8262691822453732 |
| `grid.w8_eq_v0_ramp.mining_a.cagr` | 0.0031757702881758387 |
| `grid.w8_eq_v0_ramp.mining_a.calmar` | {"max": 0.022520331141182997, "min": -0.011028357139031388, "p50": 0.005363649054806556} |
| `grid.w8_eq_v0_ramp.mining_a.flip_expo` | {"1": 0.39400947710130607, "2": 0.5362302161001666, "3": 0.7074100943556536} |
| `grid.w8_eq_v0_ramp.mining_a.maxdd` | 0.5889235343510241 |
| `grid.w8_eq_v0_ramp.mining_a.maxdd_realized` | 0.5684295634091365 |
| `grid.w8_eq_v0_ramp.mining_a.n_taken` | 1173.0 |
| `grid.w8_eq_v0_ramp.mining_a.reach80_day3` | 0.26548672566371684 |
| `grid.w8_eq_v0_ramp.mining_a.tail_enrich` | 0.878930592960177 |
| `grid.w8_eq_v0_ramp.mining_b.cagr` | -0.010735215451462055 |
| `grid.w8_eq_v0_ramp.mining_b.calmar` | {"max": 0.06379513911288962, "min": -0.1202004380999048, "p50": -0.03134049519456679} |
| `grid.w8_eq_v0_ramp.mining_b.flip_expo` | {"1": 0.37703633246126633, "2": 0.5081396895448383, "3": 0.6810852726177634} |
| `grid.w8_eq_v0_ramp.mining_b.maxdd` | 0.33709419526513373 |
| `grid.w8_eq_v0_ramp.mining_b.maxdd_realized` | 0.3134849117660955 |
| `grid.w8_eq_v0_ramp.mining_b.n_taken` | 328.0 |
| `grid.w8_eq_v0_ramp.mining_b.reach80_day3` | 0.30434782608695654 |
| `grid.w8_eq_v0_ramp.mining_b.tail_enrich` | 0.6628167410539656 |
| `grid.w8_risk_rnd_c100.mining_a.cagr` | 0.061790791968021175 |
| `grid.w8_risk_rnd_c100.mining_a.calmar` | {"max": 0.2696902091555935, "min": 0.025328750188423572, "p50": 0.11152598372855127} |
| `grid.w8_risk_rnd_c100.mining_a.flip_expo` | {"1": 0.7779968738760068, "2": 0.789641333396415, "3": 0.795026819663027} |
| `grid.w8_risk_rnd_c100.mining_a.maxdd` | 0.5407444454358665 |
| `grid.w8_risk_rnd_c100.mining_a.maxdd_realized` | 0.49808896236628053 |
| `grid.w8_risk_rnd_c100.mining_a.n_taken` | 1288.0 |
| `grid.w8_risk_rnd_c100.mining_a.reach80_day3` | 0.9557522123893806 |
| `grid.w8_risk_rnd_c100.mining_a.tail_enrich` | 1.165160932263742 |
| `grid.w8_risk_rnd_c100.mining_b.cagr` | 0.08070232147005096 |
| `grid.w8_risk_rnd_c100.mining_b.calmar` | {"max": 1.4335150884273715, "min": -0.02633314322368672, "p50": 0.2768366859457564} |
| `grid.w8_risk_rnd_c100.mining_b.flip_expo` | {"1": 0.7578522336869873, "2": 0.7579872647501145, "3": 0.7567388915803803} |
| `grid.w8_risk_rnd_c100.mining_b.maxdd` | 0.30637101200089556 |
| `grid.w8_risk_rnd_c100.mining_b.maxdd_realized` | 0.26182123814107905 |
| `grid.w8_risk_rnd_c100.mining_b.n_taken` | 333.0 |
| `grid.w8_risk_rnd_c100.mining_b.reach80_day3` | 0.9130434782608695 |
| `grid.w8_risk_rnd_c100.mining_b.tail_enrich` | 1.0147598303880483 |
| `grid.w8_risk_rnd_c80.mining_a.cagr` | 0.05675766701546037 |
| `grid.w8_risk_rnd_c80.mining_a.calmar` | {"max": 0.2878830737079173, "min": 0.03166058277786697, "p50": 0.11132336546477975} |
| `grid.w8_risk_rnd_c80.mining_a.flip_expo` | {"1": 0.7288993922899503, "2": 0.7377402664357532, "3": 0.7403169662561191} |
| `grid.w8_risk_rnd_c80.mining_a.maxdd` | 0.5114501033715448 |
| `grid.w8_risk_rnd_c80.mining_a.maxdd_realized` | 0.4625258880522831 |
| `grid.w8_risk_rnd_c80.mining_a.n_taken` | 1165.0 |
| `grid.w8_risk_rnd_c80.mining_a.reach80_day3` | 0.49557522123893805 |
| `grid.w8_risk_rnd_c80.mining_a.tail_enrich` | 1.18872382013001 |
| `grid.w8_risk_rnd_c80.mining_b.cagr` | 0.08223713419720036 |
| `grid.w8_risk_rnd_c80.mining_b.calmar` | {"max": 1.2980913554705262, "min": -0.021758579624124082, "p50": 0.27833608952499} |
| `grid.w8_risk_rnd_c80.mining_b.flip_expo` | {"1": 0.7257215466520504, "2": 0.7255311750604756, "3": 0.7219164953681293} |
| `grid.w8_risk_rnd_c80.mining_b.maxdd` | 0.28523046432252636 |
| `grid.w8_risk_rnd_c80.mining_b.maxdd_realized` | 0.2395135485037535 |
| `grid.w8_risk_rnd_c80.mining_b.n_taken` | 303.0 |
| `grid.w8_risk_rnd_c80.mining_b.reach80_day3` | 0.6086956521739131 |
| `grid.w8_risk_rnd_c80.mining_b.tail_enrich` | 1.02359323134478 |
| `grid.w8_risk_rnd_ramp.mining_a.cagr` | 0.030954374691988695 |
| `grid.w8_risk_rnd_ramp.mining_a.calmar` | {"max": 0.1871276579929493, "min": -0.027179423806182518, "p50": 0.057495129998480846} |
| `grid.w8_risk_rnd_ramp.mining_a.flip_expo` | {"1": 0.39862534028919994, "2": 0.5332130340999581, "3": 0.7052259581978744} |
| `grid.w8_risk_rnd_ramp.mining_a.maxdd` | 0.5637989218168278 |
| `grid.w8_risk_rnd_ramp.mining_a.maxdd_realized` | 0.5258842824314955 |
| `grid.w8_risk_rnd_ramp.mining_a.n_taken` | 1105.0 |
| `grid.w8_risk_rnd_ramp.mining_a.reach80_day3` | 0.2831858407079646 |
| `grid.w8_risk_rnd_ramp.mining_a.tail_enrich` | 1.1183561372273318 |
| `grid.w8_risk_rnd_ramp.mining_b.cagr` | 0.06804381460490927 |
| `grid.w8_risk_rnd_ramp.mining_b.calmar` | {"max": 0.9778986173221967, "min": -0.08819849917981805, "p50": 0.23948344783748823} |
| `grid.w8_risk_rnd_ramp.mining_b.flip_expo` | {"1": 0.3946753235411594, "2": 0.5223822352601412, "3": 0.6876173269998744} |
| `grid.w8_risk_rnd_ramp.mining_b.maxdd` | 0.2886112813745979 |
| `grid.w8_risk_rnd_ramp.mining_b.maxdd_realized` | 0.24774530771469522 |
| `grid.w8_risk_rnd_ramp.mining_b.n_taken` | 294.0 |
| `grid.w8_risk_rnd_ramp.mining_b.reach80_day3` | 0.2608695652173913 |
| `grid.w8_risk_rnd_ramp.mining_b.tail_enrich` | 0.9905595662428515 |
| `grid.w8_risk_v0_c100.mining_a.cagr` | 0.024169487306916815 |
| `grid.w8_risk_v0_c100.mining_a.calmar` | {"max": 0.06976931792284781, "min": 0.014461048403414715, "p50": 0.0428403530406717} |
| `grid.w8_risk_v0_c100.mining_a.flip_expo` | {"1": 0.7831875891798317, "2": 0.7936381228374665, "3": 0.7986597126055377} |
| `grid.w8_risk_v0_c100.mining_a.maxdd` | 0.541994617385984 |
| `grid.w8_risk_v0_c100.mining_a.maxdd_realized` | 0.5120543850242346 |
| `grid.w8_risk_v0_c100.mining_a.n_taken` | 1395.5 |
| `grid.w8_risk_v0_c100.mining_a.reach80_day3` | 0.9469026548672567 |
| `grid.w8_risk_v0_c100.mining_a.tail_enrich` | 1.0108848360563476 |
| `grid.w8_risk_v0_c100.mining_b.cagr` | 0.02354848527236153 |
| `grid.w8_risk_v0_c100.mining_b.calmar` | {"max": 0.13950733178000427, "min": -0.011233670311757541, "p50": 0.06403388224364936} |
| `grid.w8_risk_v0_c100.mining_b.flip_expo` | {"1": 0.7466587357141663, "2": 0.7482438775779069, "3": 0.7485241312659849} |
| `grid.w8_risk_v0_c100.mining_b.maxdd` | 0.35649173907163134 |
| `grid.w8_risk_v0_c100.mining_b.maxdd_realized` | 0.32958019124121934 |
| `grid.w8_risk_v0_c100.mining_b.n_taken` | 386.0 |
| `grid.w8_risk_v0_c100.mining_b.reach80_day3` | 0.9130434782608695 |
| `grid.w8_risk_v0_c100.mining_b.tail_enrich` | 0.85808548151258 |
| `grid.w8_risk_v0_c80.mining_a.cagr` | 0.027509789621506076 |
| `grid.w8_risk_v0_c80.mining_a.calmar` | {"max": 0.07736401660091427, "min": 0.02348422088533797, "p50": 0.05116648592908639} |
| `grid.w8_risk_v0_c80.mining_a.flip_expo` | {"1": 0.7329602275669034, "2": 0.7417479633064333, "3": 0.7438326474860761} |
| `grid.w8_risk_v0_c80.mining_a.maxdd` | 0.5256563753533415 |
| `grid.w8_risk_v0_c80.mining_a.maxdd_realized` | 0.5025745025556362 |
| `grid.w8_risk_v0_c80.mining_a.n_taken` | 1241.0 |
| `grid.w8_risk_v0_c80.mining_a.reach80_day3` | 0.5398230088495575 |
| `grid.w8_risk_v0_c80.mining_a.tail_enrich` | 1.069968775592507 |
| `grid.w8_risk_v0_c80.mining_b.cagr` | 0.01179918631626442 |
| `grid.w8_risk_v0_c80.mining_b.calmar` | {"max": 0.11657219576877688, "min": -0.04093682609130883, "p50": 0.03348214955006977} |
| `grid.w8_risk_v0_c80.mining_b.flip_expo` | {"1": 0.7187053800003986, "2": 0.7242095253716174, "3": 0.7218470774795485} |
| `grid.w8_risk_v0_c80.mining_b.maxdd` | 0.35996346621228964 |
| `grid.w8_risk_v0_c80.mining_b.maxdd_realized` | 0.34078378553353383 |
| `grid.w8_risk_v0_c80.mining_b.n_taken` | 346.5 |
| `grid.w8_risk_v0_c80.mining_b.reach80_day3` | 0.6956521739130435 |
| `grid.w8_risk_v0_c80.mining_b.tail_enrich` | 0.8262691822453732 |
| `grid.w8_risk_v0_ramp.mining_a.cagr` | 0.0031757702881757277 |
| `grid.w8_risk_v0_ramp.mining_a.calmar` | {"max": 0.022520331141182997, "min": -0.011028357139031388, "p50": 0.005363649054806365} |
| `grid.w8_risk_v0_ramp.mining_a.flip_expo` | {"1": 0.394009477101306, "2": 0.5362302161001665, "3": 0.7074100943556535} |
| `grid.w8_risk_v0_ramp.mining_a.maxdd` | 0.5889235343510242 |
| `grid.w8_risk_v0_ramp.mining_a.maxdd_realized` | 0.5684295634091365 |
| `grid.w8_risk_v0_ramp.mining_a.n_taken` | 1173.0 |
| `grid.w8_risk_v0_ramp.mining_a.reach80_day3` | 0.26548672566371684 |
| `grid.w8_risk_v0_ramp.mining_a.tail_enrich` | 0.878930592960177 |
| `grid.w8_risk_v0_ramp.mining_b.cagr` | -0.01073521545146211 |
| `grid.w8_risk_v0_ramp.mining_b.calmar` | {"max": 0.06379513911288962, "min": -0.12020043809990472, "p50": -0.03134049519456697} |
| `grid.w8_risk_v0_ramp.mining_b.flip_expo` | {"1": 0.3770363324612663, "2": 0.5081396895448383, "3": 0.6810852726177632} |
| `grid.w8_risk_v0_ramp.mining_b.maxdd` | 0.33709419526513373 |
| `grid.w8_risk_v0_ramp.mining_b.maxdd_realized` | 0.31348491176609555 |
| `grid.w8_risk_v0_ramp.mining_b.n_taken` | 328.0 |
| `grid.w8_risk_v0_ramp.mining_b.reach80_day3` | 0.30434782608695654 |
| `grid.w8_risk_v0_ramp.mining_b.tail_enrich` | 0.6628167410539656 |
| `n_passing` | 2 |
| `ordering_value` | {"w3_eq_v0_c100": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.03618562297677724, "pass": false, "pool_n": 200, "pool_p50": 0.10406551601668247, "threshold": 0.25724522180688725}, "mining_b": {"calmar": -0.09952004471043899, "pass": false, "pool_n": 200, "pool_p50": 0.22304779790890922, "threshold": 0.8875644871973521}}}, "w3_eq_v0_c80": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.03926812484456188, "pass": false, "pool_n": 200, "pool_p50": 0.10174744224136201, "threshold": 0.25724522180688725}, "mining_b": {"calmar": -0.09952004471043899, "pass": false, "pool_n": 200, "pool_p50": 0.22304779790890922, "threshold": 0.8875644871973521}}}, "w3_eq_v0_ramp": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.06775330758230977, "pass": false, "pool_n": 200, "pool_p50": 0.056835955589521196, "threshold": 0.19702486932438765}, "mining_b": {"calmar": -0.0006350169234849443, "pass": false, "pool_n": 200, "pool_p50": 0.1820850030485905, "threshold": 1.226724466358766}}}, "w3_risk_v0_c100": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04889405755966131, "pass": false, "pool_n": 200, "pool_p50": 0.11050967705329859, "threshold": 0.2613488306007378}, "mining_b": {"calmar": -0.07916462889426253, "pass": false, "pool_n": 200, "pool_p50": 0.22222556566883284, "threshold": 0.8632990692456874}}}, "w3_risk_v0_c80": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04889405755966131, "pass": false, "pool_n": 200, "pool_p50": 0.11050967705329859, "threshold": 0.2613488306007378}, "mining_b": {"calmar": -0.07916462889426253, "pass": false, "pool_n": 200, "pool_p50": 0.22222556566883284, "threshold": 0.8632990692456874}}}, "w3_risk_v0_ramp": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.047519251406684615, "pass": false, "pool_n": 200, "pool_p50": 0.11090837271162501, "threshold": 0.2613488306007378}, "mining_b": {"calmar": -0.07916462889426253, "pass": false, "pool_n": 200, "pool_p50": 0.22222556566883284, "threshold": 0.8632990692456874}}}, "w5_eq_v0_c100": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.03434928016820294, "pass": false, "pool_n": 200, "pool_p50": 0.08839701862803614, "threshold": 0.22346991613422057}, "mining_b": {"calmar": -0.07202452935840042, "pass": false, "pool_n": 200, "pool_p50": 0.26790283786821295, "threshold": 0.8422478473705312}}}, "w5_eq_v0_c80": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.02613952504296955, "pass": false, "pool_n": 200, "pool_p50": 0.09645853242364337, "threshold": 0.2398127929616864}, "mining_b": {"calmar": -0.0557062466969345, "pass": false, "pool_n": 200, "pool_p50": 0.24828763734567183, "threshold": 0.8130109983955697}}}, "w5_eq_v0_ramp": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.016235473854854188, "pass": false, "pool_n": 200, "pool_p50": 0.048390051444740054, "threshold": 0.15120702214124593}, "mining_b": {"calmar": 0.08540646434438677, "pass": false, "pool_n": 200, "pool_p50": 0.1812236250040274, "threshold": 0.7934073833910915}}}, "w5_risk_v0_c100": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04931263026648233, "pass": false, "pool_n": 200, "pool_p50": 0.1118176184047549, "threshold": 0.23405109133864363}, "mining_b": {"calmar": -0.041577589612537214, "pass": false, "pool_n": 200, "pool_p50": 0.24201727797871964, "threshold": 0.8306158949035568}}}, "w5_risk_v0_c80": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.04931263026648233, "pass": false, "pool_n": 200, "pool_p50": 0.11118309245374605, "threshold": 0.23405109133864363}, "mining_b": {"calmar": -0.041577589612537214, "pass": false, "pool_n": 200, "pool_p50": 0.24201727797871964, "threshold": 0.8306158949035568}}}, "w5_risk_v0_ramp": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.06540845830467565, "pass": false, "pool_n": 200, "pool_p50": 0.07839540985166811, "threshold": 0.19792396777996982}, "mining_b": {"calmar": -0.0482433551539931, "pass": false, "pool_n": 200, "pool_p50": 0.24343418844614073, "threshold": 0.963385961564375}}}, "w8_eq_v0_c100": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.037389369027773726, "pass": false, "pool_n": 200, "pool_p50": 0.10501803919935297, "threshold": 0.21552045119121452}, "mining_b": {"calmar": 0.024628085509004013, "pass": false, "pool_n": 200, "pool_p50": 0.3006640932030665, "threshold": 0.8276489940958988}}}, "w8_eq_v0_c80": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.05116648592908639, "pass": false, "pool_n": 200, "pool_p50": 0.11132336546477975, "threshold": 0.20950022067127325}, "mining_b": {"calmar": 0.03348214955006977, "pass": false, "pool_n": 200, "pool_p50": 0.2783360895249906, "threshold": 0.8361995412276215}}}, "w8_eq_v0_ramp": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.005363649054806556, "pass": false, "pool_n": 200, "pool_p50": 0.057495129998480846, "threshold": 0.1399999932842618}, "mining_b": {"calmar": -0.03134049519456679, "pass": false, "pool_n": 200, "pool_p50": 0.23948344783748818, "threshold": 0.7083893469812516}}}, "w8_risk_v0_c100": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.0428403530406717, "pass": false, "pool_n": 200, "pool_p50": 0.11152598372855127, "threshold": 0.20994027938260557}, "mining_b": {"calmar": 0.06403388224364936, "pass": false, "pool_n": 200, "pool_p50": 0.2768366859457564, "threshold": 0.784619261691666}}}, "w8_risk_v0_c80": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.05116648592908639, "pass": false, "pool_n": 200, "pool_p50": 0.11132336546477975, "threshold": 0.20950022067127325}, "mining_b": {"calmar": 0.03348214955006977, "pass": false, "pool_n": 200, "pool_p50": 0.27833608952499, "threshold": 0.8361995412276222}}}, "w8_risk_v0_ramp": {"m": 2, "state": "confirmed_fail", "windows": {"mining_a": {"calmar": 0.005363649054806365, "pass": false, "pool_n": 200, "pool_p50": 0.057495129998480846, "threshold": 0.1399999932842618}, "mining_b": {"calmar": -0.03134049519456697, "pass": false, "pool_n": 200, "pool_p50": 0.23948344783748823, "threshold": 0.7083893469812519}}}} |
| `power` | {"mining_a": {"diff_sd_pp": [4.73, 28.82], "mde_pp": [3.21, 19.57], "n_years": 17}, "mining_b": {"diff_sd_pp": [2.6, 13.61], "mde_pp": [3.64, 19.06], "n_years": 4}} |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\portfolio_layer_study.py --warm-procs 4 --score-workers 4 --sim-procs 4 --tag r56_v1" |
| `provenance.data_last_date` | "2026-06-05" |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "3123b37c53" |
| `provenance.n_codes` | 5589 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "458268848aa9aeb3" |
| `ref` | "w5_eq_v0_c80" |
| `verdict` | "candidate" |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
| `windows.mining_a.cands_by_flip_day` | {"1": 107.65925925925926, "2": 49.292682926829265, "3": 56.7787610619469} |
| `windows.mining_a.full_years` | ["2000", "2001", "2002", "2003", "2004", "2005", "2006", "2007", "2008", "2009", "2010", "2011", "2012", "2013", "2014", "2015", "2016"] |
| `windows.mining_a.n_long_segments` | 135 |
| `windows.mining_a.n_trades` | 190703 |
| `windows.mining_a.pool_tail_share` | 0.05739815314913766 |
| `windows.mining_a.span` | ["2000-01-01", "2016-12-31"] |
| `windows.mining_b.cands_by_flip_day` | {"1": 892.0, "2": 493.1304347826087, "3": 290.69565217391306} |
| `windows.mining_b.full_years` | ["2022", "2023", "2024", "2025"] |
| `windows.mining_b.n_long_segments` | 23 |
| `windows.mining_b.n_trades` | 380980 |
| `windows.mining_b.pool_tail_share` | 0.06007139482387527 |
| `windows.mining_b.span` | ["2022-01-01", "2026-09-04"] |
<!-- /digest -->


正式读数见上方结论与自动摘要；原始产物：`artifacts/logs/portfolio_layer/_portfolio_layer__r56_v1.json`。
