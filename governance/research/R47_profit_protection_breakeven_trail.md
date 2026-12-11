# R47 · B1 出场的浮盈保护：保本止损 × 移动止损（叠加在现行出场之上）（已判毕）

> **家族**：交易管理（出场）　|
> **证据等级**：L2（生产机 `r47_scan`：4×4 网格 + 双挖掘段，全量 as-of 但含幸存者偏差）　|
> **状态**：❌ **判毕 falsified**（2026-12-12，生产机 `r47_scan`）：C1 过，C2 / C3 不过，C4 按 early-stop 规则跳过；两段挖掘窗所有非参照格 margin 均未超过现行出场，**不产生判定段候选、不改 live**，TODO #114 闭环　|
> **依赖**：上游：R44（同基底 0AMV 做多 + J<13 信号集、随机参数臂构造、现行 pct10 参照档）R10（旧窗 be_05 / trail
> 累计 R 为正，但口径与宇宙已过时）R37（出场轴进化 top 基因组 breakeven=off、trail=0.08，基准是 pct5_trail08 而非现行版）
> R41（现行出场忠实口径 LIVE_PARAMS）｜动机来源（**不是证据**）：`trade_counterfactual` 实盘复盘（v0.432）｜
> 约束：R11（绝对读数不作数）R14（幸存者宇宙）｜判据纪律：R12、research README「研究纪律」（v2 窗口、判定段攒批协议）
> 索引与主图见 [`README.md`](README.md)。

## 主题

实盘操作复盘（2026-10-20，71 笔已清仓回合，按现行出场规则推演）显示规则侧的一个结构问题：**BBI 两连破出场的 45 笔
平均曾有 +7.2% 浮盈，最终平均 −2.34% 离场；15 笔先浮盈 ≥5% 后仍亏损出局**——现行出场（−10% 收盘止损 + 双中大阳分批
止盈 + BBI 跌破两根清仓）在「涨过、没涨到分批止盈、又跌回」这段路径上没有任何保护。保本止损与移动止损在引擎里早已实现
（R10 v0.x 补齐），live 配置里 `enabled=false`。本单元问：**把它们叠加到现行出场上，能否减少浮盈回吐，同时不砍掉
靠分批止盈跑出来的右尾大单？**

⚠️ 实盘复盘只是**动机**：样本 71 笔、处在前向 holdout 期、入场多数不是 B1 信号——不作任何判据输入。

## 目标

机械验证：在 0AMV 做多 + J<13 基底、现行出场其余规则不变的条件下，是否存在一格（保本触发 × 移动止损回撤）在两段挖掘窗
都同时满足 ①margin 高于现行版 ②回撤收益比不劣于现行版 ③右尾大单数量不被明显砍掉，且打得过「同范围随机参数挑最好」。

非目标（写死）：不动止损宽度（R44 已判 pct10 不改）、不动分批止盈与 BBI 清仓、不搜入场；不改 live（回流走独立提交）。

## 结论

❌ **判毕 falsified（L2）**：在当前 16 格与双挖掘段上，现行出场 `be0_tr0` 不需要替换。所有非参照格在挖掘 A / B 的 margin 都低于参照格；合并候选 `be0_tr15` 也未通过 C2、C3。**不进入判定段，不启用保本或移动止损。**

| 问题 | 机械判决 | 实质读数 | 不能读成什么 |
|---|---|---|---|
| ① 存在更优格（C2） | **不过** | 合并参照 margin = 5.71pp；g* = `be0_tr15` 4.83pp，Δ = −0.88pp。A / B 参照分别为 6.30pp / 5.40pp，所有非参照格均更低；g* 在 B 的 Δ 为 −1.31pp，2024 显著反向 | 不是「差一点就晋级」，也不能把合并候选当作可用方案 |
| ② 平滑与右尾（C3） | **不过** | 两个相邻格中正 Δ 数 = 0 / 2，未达 ≥2/3；右尾通过：A 10,889 / 10,879 = 100.09%，B 22,573 / 22,886 = 98.63% | 右尾保留不能抵消主判据与平滑失败；也不能说保护机制必然砍掉大单 |
| ③ 随机参数臂（C4） | **indeterminate** | C1~C3 已定 falsified，按预注册 early-stop 跳过，池 0 / 200 | 未跑随机臂不是证据不足，更不能改判为 provisional 或 candidate |
| ④ 结局 | **falsified** | C1 通过：A / B 信号簇 74,790 / 114,305（n_taken 886 / 237）；C2、C3 不过 | 结论只覆盖当前网格、信号集与窗口；不证明其他触发阈值或其他入场规则永远无效 |

---

## 证据与过程

### 实验单元（写死）

- **基底**：0AMV 做多 + J<13 信号（`_amv_checker` + j_low，同 R44）；入场 = 信号日收盘；宇宙 = 研究宇宙单源（全量个股 as-of）。
- **参照档**：现行出场 `plan_rules_replay.LIVE_PARAMS`（stop_mode=pct / stop_pct=10 / 收盘触发 / scale_out_frac=0.5 /
  bbi_exit_consec=2）——**事先固定、不经挑选**；`loss_reduction −7%` 减仓引擎表达不了，同 R41 / R44 注明。
- **网格**（4×4 = 16 格，含参照格 (0,0)）：
  - `breakeven_trigger` ∈ {0, 0.05, 0.08, 0.12}：峰值涨幅达到该值后，止损上移到成本价（盘中触发）；
  - `trail_pct` ∈ {0, 0.08, 0.12, 0.15}：止损跟随持仓期最高价、回撤该比例出场（按 stop_trigger=收盘触发）；
  - 其余参数逐位同参照档；两者同时开启时取较高的止损位（引擎现行语义）。
- **配对**：16 格在同一信号集上 collect_all 重放（精确配对，Δ 只来自保护机制）。
- **窗口**（v2）：选格只用挖掘 A ∪ B（段末隔离带 `clip_entries`，段前预热 300 根）；冻结单格后入第二批判定段（攒批协议）。

### 读数口径（写死）

- **主判据量**：`margin`（收益率口径胜率 × 盈亏比合成，`strategy_grid._margin`）；**rdd 相对门**：ret_over_dd(候选格) ≥
  ret_over_dd(参照格)（objective v2.1）。
- **右尾量（判据 C3② 用）**：单笔收益 ≥ +20% 的交易笔数（已实现口径），逐窗计。
- **必报读数**（描述性）：胜率、盈亏比、平均每笔收益、各出场原因占比（stop / breakeven_stop / trail_stop / bbi_exit /
  scaled）、平均持有天数、**浮盈回吐笔数**（持有期最大浮盈 ≥5% 且最终 ≤0）占比、`trade_dist` 分布画像（`--trade-dist`）、
  组合层 CAGR / 最大回撤 / 收益回撤比。
- **禁止作判据**：expectancy_R（保本 / 移动止损改变 R 分母，跨格不可比）。

### 功效（跑数前回填，2026-10-20）

- 信号集同 R44（同基底同窗口）：R44 `r44_scan` accounting 子集 n：A 189,302 / B 380,833；基线胜率 0.44；格间同信号配对，
  ρ_pair 取 0.75。`power_mde --wr 0.44 --rho 0.75`：A ≈ 0.23pp（deff=1）/ ≈ 0.51pp（deff=5），B ≈ 0.16pp / 0.36pp。
- **跑数前规则（写死）**：任一窗 MDE（deff=5）> 2pp ⇒ 网格合并为 {0, 0.08} × {0, 0.12} 四格再估，仍 > 2pp ⇒ untested 不跑。
  按上式不触发 ⇒ **维持 16 格**。
- C1 另以组合层参照格 n_taken ≥ 100 把关（R44 同口径：A 865 / B 266，预期可过）。

### 判据（跑数前写死）

- **C1 样本**：两段挖掘窗各自参照格组合 n_taken ≥ 100；不过 ⇒ untested。（🔄 v0.501 跑数前修订改为质量门，见下「跑数前修订（v0.501）」节）
- **C2 存在更优格**：g* = 两窗合并 margin 最高、且两窗都过 rdd 相对门的非参照格；要求 g* 在**两窗各自** Δmargin（g* − 参照）> 0。
  无格过门 ⇒ falsified（现行出场不劣于全部保护方案）。
- **C3 稳健 + 右尾护栏**：①平滑——g* 的相邻格（两个轴各 ±1 档，越界不计）中 ≥ 2/3 在两窗 Δmargin 均 > 0；
  ②**右尾护栏**——g* 在两窗各自的「单笔 ≥ +20%」笔数 ≥ 参照格同窗的 80%。任一不过 ⇒ C3 不过（结局最高 provisional）。
- **C4 选择效应**（`criteria_kit` 单源）：随机参数臂 N=200（过门臂数，重抽上限 10×N）：每臂抽 15 组、每组一个固定参数
  (breakeven_trigger ~ U[0.03, 0.15], trail_pct ~ U[0.05, 0.20]) 作用于全部信号，取合并 Δmargin 的 max（与 15 个非参照格
  同预算）；g* 合并 Δmargin > `kit.q95` ⇒ confirmed_pass。
- **判定段**（第二批，攒批协议）：判定段读数时同次运行重抽随机参数臂（每臂一组固定参数、不取 max），判定线
  `judgment_batch.judgment_line`（m 来自名册）；C1 / rdd 门 / 右尾护栏在判定段同样适用。
- **结局**：C1~C4 全过 = candidate ⇒ g* 冻结入第二批；判定段过线才可进 live 拍板（改 `EXIT_RULES.json` 启用对应方案是独立提交，
  且须先确认 live 判定点的触发时点与引擎语义一致）。

### 写死的风险注记（判读时逐条核对）

1. **保本止损吃掉分批止盈前的回调**：B1 的大单常见「先涨 5~8%、回踩成本附近、再走主升」——保本触发 5% 会把这类单在回踩时
   扫掉；C3② 右尾护栏就是为此设的，读数时必须同时看「浮盈回吐笔数」降了多少、「≥ +20% 笔数」掉了多少。
2. **盘中触发偏乐观**：保本止损盘中触发、按止损价成交，跳空低开时实际成交更低——报告平均穿越幅度。
3. **先验**：R10 旧窗 be_05 / trail 累计 R 为正；R37 top 基因组 breakeven=off、trail=0.08（基准 pct5_trail08，与现行版不同）
   ⇒ 先验为「移动止损可能有小增量、保本止损方向不定」，不作判据。
4. **与实盘复盘的关系**：实盘回吐数字只是动机，不论本单元结论如何，**都不回头解释那 71 笔**（入场多为非 B1、holdout 期）。

### 定稿修订（v0.434，实现时，跑数前；判据实质不放松）

- C3① 相邻格里**不计参照格** (0,0)：它的 Δ 按定义恒为 0，计入会让紧贴参照格的候选机械少一个正邻格，与「平滑」的本意无关。
- 浮盈回吐用持有期**最高价**相对入场收盘计算（日线口径）；合并窗不另算回吐（逐窗读数已报）。

### 工程落点（TODO #114 ✅ v0.434）

- 复用 `plan_rules_replay --scan-widths` 的扫描骨架（逐窗 × 逐格重放、合并窗、C1~C4、随机参数臂、`--trade-dist`），
  新增 `--scan-protect` 模式：参照 = LIVE_PARAMS，网格 = 上述 16 格（参数直接进 `simulate_b1_trade` 的 `breakeven_trigger` /
  `trail_pct`），C3② 右尾护栏与「浮盈回吐笔数」读数为新增；零假设校准两连测 + 回归哨兵 + `result_digest` / `result_report` 登记。

### 跑数前修订（v0.501，owner 2026-11-09；第二批正式全量尚无读数）

两条原则（owner 2026-11-09）：①**看质量不看数量**——稀疏但效应大的信号不该被计数门挡掉，样本少的风险是读数不可靠，用效应的**簇稳健 95% 置信下界**过线来管，计数只留「≥30 个有效簇」底线（只为下界算得出来）；②**更关注近年有效性**——挖掘 B 的 2022 / 2023 / 2024 / 2025 四个完整年各自独立读数（2026 只有 1~9 月只描述；2020/2021 属判定段不可读），`criteria_kit.yearly_stability`：可判年（簇 ≥30）中同向占比 ≥3/4，**任何一年**（含稀疏年）95% 上界落到零假设另一侧即不过；稀疏年不单独判方向，可判年为 0 时只要求无显著反向（`evidence=none` 留痕）。挖掘 A 照旧作门（owner 选 (a)：早年 + 近年都稳才是最强证据）。
界的实现单源 `criteria_kit.cluster_ratio_bounds` / `margin_delta_bounds`（比率估计簇三明治 / 配对簇 bootstrap）；合成校准：成簇零假设下界越线 1.5%（名义 2.5%），逐笔口径哨兵 22.5%。

- **C1**：🔄 「两窗参照格 n_taken ≥100」→ **两窗参照格已实现交易的信号簇数 ≥30**（n_taken 保留为描述）。
- **C2**：🔄 「g* 两窗各自 Δmargin >0」→ **两窗各自 Δmargin 的配对簇 bootstrap 95% 下界 >0**（同批信号按簇整簇重抽、g* 与参照共用权重，抵消信号侧方差）∧ rdd 门 ∧ **挖掘 B 2022~2025 逐年 Δmargin 稳定**（同向 = >0）。C3 / C4 不变（C4 臂统计量仍是合并 Δmargin 的 max，C2 收严只会让候选更难过，不影响校准方向）。工具 `criteria_version` 升 v0.501。

### 生产机执行注记（2026-12-12，`r47_scan`）

- 全市场 5588 只、16 格完整重放，耗时约 9 小时 18 分；挖掘 A / B 的 warm 分别 7548s / 14150s。`git_dirty=false`，代码冻结 HEAD `295c2e6f`、digest `1c32a08ae400eae6`。
- 实际纳入交易数：A 190,703 / B 380,980；段末隔离剔除 A 20,763 / B 11,231。判定段不读、批次门不触发；C1~C3 已定 falsified 后按 early-stop 跳过 C4，未强行补臂。
- 7 只票权息异常并按未复权参与：`301661`、`688827`、`688845`、`920067`、`920085`、`920309`、`920319`；详见 `artifacts/logs/plan_protect/r47_scan.console.log`。

### 回填区（逐 Phase 填）

<!-- digest:results/R47/r47_scan.json -->
**跑数摘要** `r47_scan`（kind=r47_scan，产物 `_plan_protect_scan__r47_scan.json` sha256 `2470dd81bd11edb7`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `accounting` | {"mining_a": {"anchor": "signal_low", "n_anchor_ge_entry": 8895, "n_clipped": 20763, "n_missing": 0, "n_score_missing": 0, "n_signals": 199598, "n_subset": 190703, "x_pct": 0.0}, "mining_b": {"anchor": "signal_low", "n_anchor_ge_entry": 22240, "n_clipped": 11231, "n_missing": 0, "n_score_missing": 0, "n_signals": 403220, "n_subset": 380980, "x_pct": 0.0}} |
| `criteria.C1` | {"n_clusters": {"mining_a": 74790, "mining_b": 114305}, "n_taken": {"mining_a": 886, "mining_b": 237}, "ok": true, "rule": "两窗参照格已实现交易的信号簇数 ≥ 30（v0.501；不过=untested）"} |
| `criteria.C2` | {"cell": [0.0, 0.15], "g_star": "be0_tr15", "merged_delta_margin": -0.008809716247031918, "ok": false, "passing_rdd_merged": ["be0_tr15"], "rule": "g*=合并 margin 最高且过 rdd 门的非参照格；两窗各自 Δmargin 配对簇 95% 下界>0 且过门；挖掘 B 2022~2025 逐年稳定（v0.501）", "windows": {"mining_a": {"delta_hi95": 0.0016132728842873337, "delta_lo95": -0.00169918944330269, "delta_margin": -0.00020000000000003348, "n_clusters": 74791, "ok": false, "rdd_gate": false}, "mining_b": {"delta_hi95": -0.011210373191704833, "delta_lo95": -0.01515934582876866, "delta_margin": -0.013144185124625007, "n_clusters": 114305, "ok": false, "rdd_gate": true}}, "yearly": {"agree": 3, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": 0.0033465598309056323, "judged": true, "lo": 0.00020655605825345847, "n_clusters": 22119, "point": 0.00198836808240771, "same_direction": true, "significantly_reversed": false}, "2023": {"hi": 0.005380582588369893, "judged": true, "lo": -0.0006808065132536983, "n_clusters": 37754, "point": 0.0025547353648679993, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -0.02727377537230428, "judged": true, "lo": -0.03475466494828754, "n_clusters": 26023, "point": -0.030634485398504663, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": 0.003740268947476261, "judged": true, "lo": -0.00013512030420455843, "n_clusters": 11659, "point": 0.0017531122185732717, "same_direction": true, "significantly_reversed": false}}}} |
| `criteria.C3` | {"neighbors": ["be5_tr15", "be0_tr12"], "neighbors_positive": [], "ok": false, "rule": "①相邻格（参照格不计）≥2/3 两窗 Δmargin>0；②两窗 ≥+20% 笔数 ≥ 参照 ×0.8", "smooth_ok": false, "tail": {"mining_a": {"g_star": 10889, "ref": 10879}, "mining_b": {"g_star": 22573, "ref": 22886}}, "tail_ok": true} |
| `criteria.C4` | {"arm_draws": 15, "early_stop": {"reason": "C1~C3 已定结局 falsified", "skipped": true}, "evaluated": 0, "gate_pass": 0, "gate_pass_rate": null, "max_arms": 2000, "min_pool": 20, "note": "随机参数臂：每组一个固定 (be~U[3%,15%], trail~U[5%,20%]) 作用于全部信号，每臂 15 组取 max", "plan_delta_merged": -0.008809716247031918, "pool_size": 0, "q95": null, "state": "indeterminate", "target_pool": 200} |
| `grid` | {"breakeven_trigger": [0.0, 0.05, 0.08, 0.12], "ref": "be0_tr0", "trail_pct": [0.0, 0.08, 0.12, 0.15]} |
| `merged.be0_tr0.margin` | 0.05711212121212117 |
| `merged.be0_tr0.n_big_win` | 33765 |
| `merged.be0_tr0.n_taken` | 1123 |
| `merged.be0_tr0.payoff_ratio` | 1.64 |
| `merged.be0_tr0.rdd_gate` | true |
| `merged.be0_tr0.stop_share` | 0.17116129043543363 |
| `merged.be0_tr0.win_rate` | 0.4359 |
| `merged.be0_tr12.margin` | 0.047152811167119 |
| `merged.be0_tr12.n_big_win` | 33049 |
| `merged.be0_tr12.n_taken` | 1176 |
| `merged.be0_tr12.payoff_ratio` | 1.579 |
| `merged.be0_tr12.rdd_gate` | false |
| `merged.be0_tr12.stop_share` | 0.11820361983826701 |
| `merged.be0_tr12.win_rate` | 0.4349 |
| `merged.be0_tr15.margin` | 0.04830240496508925 |
| `merged.be0_tr15.n_big_win` | 33462 |
| `merged.be0_tr15.n_taken` | 1131 |
| `merged.be0_tr15.payoff_ratio` | 1.578 |
| `merged.be0_tr15.rdd_gate` | true |
| `merged.be0_tr15.stop_share` | 0.16209507716689145 |
| `merged.be0_tr15.win_rate` | 0.4362 |
| `merged.be0_tr8.margin` | 0.04336547842401506 |
| `merged.be0_tr8.n_big_win` | 28705 |
| `merged.be0_tr8.n_taken` | 1383 |
| `merged.be0_tr8.payoff_ratio` | 1.665 |
| `merged.be0_tr8.rdd_gate` | false |
| `merged.be0_tr8.stop_share` | 0.0 |
| `merged.be0_tr8.win_rate` | 0.4186 |
| `merged.be12_tr0.margin` | 0.05582307127112418 |
| `merged.be12_tr0.n_big_win` | 33470 |
| `merged.be12_tr0.n_taken` | 1131 |
| `merged.be12_tr0.payoff_ratio` | 1.722 |
| `merged.be12_tr0.rdd_gate` | false |
| `merged.be12_tr0.stop_share` | 0.17031641661550195 |
| `merged.be12_tr0.win_rate` | 0.4232 |
| `merged.be12_tr12.margin` | 0.04663248750480581 |
| `merged.be12_tr12.n_big_win` | 32943 |
| `merged.be12_tr12.n_taken` | 1180 |
| `merged.be12_tr12.payoff_ratio` | 1.601 |
| `merged.be12_tr12.rdd_gate` | false |
| `merged.be12_tr12.stop_share` | 0.11820361983826701 |
| `merged.be12_tr12.win_rate` | 0.4311 |
| `merged.be12_tr15.margin` | 0.04740508925180403 |
| `merged.be12_tr15.n_big_win` | 33232 |
| `merged.be12_tr15.n_taken` | 1141 |
| `merged.be12_tr15.payoff_ratio` | 1.633 |
| `merged.be12_tr15.rdd_gate` | false |
| `merged.be12_tr15.stop_share` | 0.16209507716689145 |
| `merged.be12_tr15.win_rate` | 0.4272 |
| `merged.be12_tr8.margin` | 0.04336547842401506 |
| `merged.be12_tr8.n_big_win` | 28705 |
| `merged.be12_tr8.n_taken` | 1383 |
| `merged.be12_tr8.payoff_ratio` | 1.665 |
| `merged.be12_tr8.rdd_gate` | false |
| `merged.be12_tr8.stop_share` | 0.0 |
| `merged.be12_tr8.win_rate` | 0.4186 |
| `merged.be5_tr0.margin` | 0.0513019417475728 |
| `merged.be5_tr0.n_big_win` | 30313 |
| `merged.be5_tr0.n_taken` | 1230 |
| `merged.be5_tr0.payoff_ratio` | 2.296 |
| `merged.be5_tr0.rdd_gate` | false |
| `merged.be5_tr0.stop_share` | 0.1575610959220407 |
| `merged.be5_tr0.win_rate` | 0.3547 |
| `merged.be5_tr12.margin` | 0.042281590763309784 |
| `merged.be5_tr12.n_big_win` | 29974 |
| `merged.be5_tr12.n_taken` | 1256 |
| `merged.be5_tr12.payoff_ratio` | 2.118 |
| `merged.be5_tr12.rdd_gate` | false |
| `merged.be5_tr12.stop_share` | 0.11820361983826701 |
| `merged.be5_tr12.win_rate` | 0.363 |
| `merged.be5_tr15.margin` | 0.042940844626536356 |
| `merged.be5_tr15.n_big_win` | 30028 |
| `merged.be5_tr15.n_taken` | 1261 |
| `merged.be5_tr15.payoff_ratio` | 2.173 |
| `merged.be5_tr15.rdd_gate` | false |
| `merged.be5_tr15.stop_share` | 0.1575610959220407 |
| `merged.be5_tr15.win_rate` | 0.3581 |
| `merged.be5_tr8.margin` | 0.040344912164401725 |
| `merged.be5_tr8.n_big_win` | 27086 |
| `merged.be5_tr8.n_taken` | 1470 |
| `merged.be5_tr8.payoff_ratio` | 2.017 |
| `merged.be5_tr8.rdd_gate` | false |
| `merged.be5_tr8.stop_share` | 0.0 |
| `merged.be5_tr8.win_rate` | 0.3718 |
| `merged.be8_tr0.margin` | 0.05437923875432521 |
| `merged.be8_tr0.n_big_win` | 32589 |
| `merged.be8_tr0.n_taken` | 1157 |
| `merged.be8_tr0.payoff_ratio` | 1.89 |
| `merged.be8_tr0.rdd_gate` | false |
| `merged.be8_tr0.stop_share` | 0.1673689789621171 |
| `merged.be8_tr0.win_rate` | 0.4004 |
| `merged.be8_tr12.margin` | 0.04493135685703897 |
| `merged.be8_tr12.n_big_win` | 32142 |
| `merged.be8_tr12.n_taken` | 1209 |
| `merged.be8_tr12.payoff_ratio` | 1.749 |
| `merged.be8_tr12.rdd_gate` | false |
| `merged.be8_tr12.stop_share` | 0.11820361983826701 |
| `merged.be8_tr12.win_rate` | 0.4087 |
| `merged.be8_tr15.margin` | 0.045748547866618805 |
| `merged.be8_tr15.n_big_win` | 32353 |
| `merged.be8_tr15.n_taken` | 1163 |
| `merged.be8_tr15.payoff_ratio` | 1.789 |
| `merged.be8_tr15.rdd_gate` | false |
| `merged.be8_tr15.stop_share` | 0.16209507716689145 |
| `merged.be8_tr15.win_rate` | 0.4043 |
| `merged.be8_tr8.margin` | 0.043017649239896205 |
| `merged.be8_tr8.n_big_win` | 28570 |
| `merged.be8_tr8.n_taken` | 1386 |
| `merged.be8_tr8.payoff_ratio` | 1.697 |
| `merged.be8_tr8.rdd_gate` | false |
| `merged.be8_tr8.stop_share` | 0.0 |
| `merged.be8_tr8.win_rate` | 0.4138 |
| `provenance.cmdline` | "--scan-protect --trade-dist --warm-procs 4 --score-workers 4 --tag r47_scan --out-dir artifacts/logs/plan_protect" |
| `provenance.data_last_date` | null |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "295c2e6ffe" |
| `provenance.n_codes` | 5588 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "0e3e403a688f37f3" |
| `readings.mining_a.be0_tr0.avg_holding` | 14.3 |
| `readings.mining_a.be0_tr0.cagr` | 0.0211 |
| `readings.mining_a.be0_tr0.expectancy` | 0.01 |
| `readings.mining_a.be0_tr0.give_back_share` | 0.13280716678744342 |
| `readings.mining_a.be0_tr0.margin` | 0.06299190031152652 |
| `readings.mining_a.be0_tr0.max_drawdown` | 0.4131 |
| `readings.mining_a.be0_tr0.n_big_win` | 10879 |
| `readings.mining_a.be0_tr0.payoff_ratio` | 1.568 |
| `readings.mining_a.be0_tr0.rdd_gate` | true |
| `readings.mining_a.be0_tr0.win_rate` | 0.4524 |
| `readings.mining_a.be0_tr12.avg_holding` | 13.6 |
| `readings.mining_a.be0_tr12.cagr` | 0.0101 |
| `readings.mining_a.be0_tr12.expectancy` | 0.0087 |
| `readings.mining_a.be0_tr12.give_back_share` | 0.13397779901492318 |
| `readings.mining_a.be0_tr12.margin` | 0.056481232822928884 |
| `readings.mining_a.be0_tr12.max_drawdown` | 0.4263 |
| `readings.mining_a.be0_tr12.n_big_win` | 10589 |
| `readings.mining_a.be0_tr12.payoff_ratio` | 1.547 |
| `readings.mining_a.be0_tr12.rdd_gate` | false |
| `readings.mining_a.be0_tr12.win_rate` | 0.4491 |
| `readings.mining_a.be0_tr15.avg_holding` | 14.1 |
| `readings.mining_a.be0_tr15.cagr` | 0.0211 |
| `readings.mining_a.be0_tr15.expectancy` | 0.0099 |
| `readings.mining_a.be0_tr15.give_back_share` | 0.13302106744523096 |
| `readings.mining_a.be0_tr15.margin` | 0.06279190031152648 |
| `readings.mining_a.be0_tr15.max_drawdown` | 0.4181 |
| `readings.mining_a.be0_tr15.n_big_win` | 10889 |
| `readings.mining_a.be0_tr15.payoff_ratio` | 1.568 |
| `readings.mining_a.be0_tr15.rdd_gate` | false |
| `readings.mining_a.be0_tr15.win_rate` | 0.4522 |
| `readings.mining_a.be0_tr8.avg_holding` | 11.3 |
| `readings.mining_a.be0_tr8.cagr` | -0.0036 |
| `readings.mining_a.be0_tr8.expectancy` | 0.0057 |
| `readings.mining_a.be0_tr8.give_back_share` | 0.12212016658001565 |
| `readings.mining_a.be0_tr8.margin` | 0.04088123282292888 |
| `readings.mining_a.be0_tr8.max_drawdown` | 0.3998 |
| `readings.mining_a.be0_tr8.n_big_win` | 8646 |
| `readings.mining_a.be0_tr8.payoff_ratio` | 1.547 |
| `readings.mining_a.be0_tr8.rdd_gate` | false |
| `readings.mining_a.be0_tr8.win_rate` | 0.4335 |
| `readings.mining_a.be12_tr0.avg_holding` | 14.2 |
| `readings.mining_a.be12_tr0.cagr` | 0.0119 |
| `readings.mining_a.be12_tr0.expectancy` | 0.0095 |
| `readings.mining_a.be12_tr0.give_back_share` | 0.1479042607937658 |
| `readings.mining_a.be12_tr0.margin` | 0.05994150943396226 |
| `readings.mining_a.be12_tr0.max_drawdown` | 0.4222 |
| `readings.mining_a.be12_tr0.n_big_win` | 10730 |
| `readings.mining_a.be12_tr0.payoff_ratio` | 1.65 |
| `readings.mining_a.be12_tr0.rdd_gate` | false |
| `readings.mining_a.be12_tr0.win_rate` | 0.4373 |
| `readings.mining_a.be12_tr12.avg_holding` | 13.6 |
| `readings.mining_a.be12_tr12.cagr` | 0.0054 |
| `readings.mining_a.be12_tr12.expectancy` | 0.0086 |
| `readings.mining_a.be12_tr12.give_back_share` | 0.13849886054546792 |
| `readings.mining_a.be12_tr12.margin` | 0.05549494163424129 |
| `readings.mining_a.be12_tr12.max_drawdown` | 0.4298 |
| `readings.mining_a.be12_tr12.n_big_win` | 10535 |
| `readings.mining_a.be12_tr12.payoff_ratio` | 1.57 |
| `readings.mining_a.be12_tr12.rdd_gate` | false |
| `readings.mining_a.be12_tr12.win_rate` | 0.4446 |
| `readings.mining_a.be12_tr15.avg_holding` | 14.1 |
| `readings.mining_a.be12_tr15.cagr` | 0.0127 |
| `readings.mining_a.be12_tr15.expectancy` | 0.0095 |
| `readings.mining_a.be12_tr15.give_back_share` | 0.14426368963851371 |
| `readings.mining_a.be12_tr15.margin` | 0.060482496194824986 |
| `readings.mining_a.be12_tr15.max_drawdown` | 0.42 |
| `readings.mining_a.be12_tr15.n_big_win` | 10758 |
| `readings.mining_a.be12_tr15.payoff_ratio` | 1.628 |
| `readings.mining_a.be12_tr15.rdd_gate` | false |
| `readings.mining_a.be12_tr15.win_rate` | 0.441 |
| `readings.mining_a.be12_tr8.avg_holding` | 11.3 |
| `readings.mining_a.be12_tr8.cagr` | -0.0036 |
| `readings.mining_a.be12_tr8.expectancy` | 0.0057 |
| `readings.mining_a.be12_tr8.give_back_share` | 0.12212016658001565 |
| `readings.mining_a.be12_tr8.margin` | 0.04088123282292888 |
| `readings.mining_a.be12_tr8.max_drawdown` | 0.3998 |
| `readings.mining_a.be12_tr8.n_big_win` | 8646 |
| `readings.mining_a.be12_tr8.payoff_ratio` | 1.547 |
| `readings.mining_a.be12_tr8.rdd_gate` | false |
| `readings.mining_a.be12_tr8.win_rate` | 0.4335 |
| `readings.mining_a.be5_tr0.avg_holding` | 13.2 |
| `readings.mining_a.be5_tr0.cagr` | -0.0074 |
| `readings.mining_a.be5_tr0.expectancy` | 0.0076 |
| `readings.mining_a.be5_tr0.give_back_share` | 0.22982041587901703 |
| `readings.mining_a.be5_tr0.margin` | 0.049589602446483194 |
| `readings.mining_a.be5_tr0.max_drawdown` | 0.5169 |
| `readings.mining_a.be5_tr0.n_big_win` | 9404 |
| `readings.mining_a.be5_tr0.payoff_ratio` | 2.27 |
| `readings.mining_a.be5_tr0.rdd_gate` | false |
| `readings.mining_a.be5_tr0.win_rate` | 0.3554 |
| `readings.mining_a.be5_tr12.avg_holding` | 12.8 |
| `readings.mining_a.be5_tr12.cagr` | -0.0191 |
| `readings.mining_a.be5_tr12.expectancy` | 0.0069 |
| `readings.mining_a.be5_tr12.give_back_share` | 0.21918959080479083 |
| `readings.mining_a.be5_tr12.margin` | 0.04643968253968256 |
| `readings.mining_a.be5_tr12.max_drawdown` | 0.5222 |
| `readings.mining_a.be5_tr12.n_big_win` | 9345 |
| `readings.mining_a.be5_tr12.payoff_ratio` | 2.15 |
| `readings.mining_a.be5_tr12.rdd_gate` | false |
| `readings.mining_a.be5_tr12.win_rate` | 0.3639 |
| `readings.mining_a.be5_tr15.avg_holding` | 13.1 |
| `readings.mining_a.be5_tr15.cagr` | -0.0111 |
| `readings.mining_a.be5_tr15.expectancy` | 0.0076 |
| `readings.mining_a.be5_tr15.give_back_share` | 0.22666218586236228 |
| `readings.mining_a.be5_tr15.margin` | 0.05024353993216152 |
| `readings.mining_a.be5_tr15.max_drawdown` | 0.5104 |
| `readings.mining_a.be5_tr15.n_big_win` | 9450 |
| `readings.mining_a.be5_tr15.payoff_ratio` | 2.243 |
| `readings.mining_a.be5_tr15.rdd_gate` | false |
| `readings.mining_a.be5_tr15.win_rate` | 0.3586 |
| `readings.mining_a.be5_tr8.avg_holding` | 10.8 |
| `readings.mining_a.be5_tr8.cagr` | -0.0189 |
| `readings.mining_a.be5_tr8.expectancy` | 0.0049 |
| `readings.mining_a.be5_tr8.give_back_share` | 0.17736675436799898 |
| `readings.mining_a.be5_tr8.margin` | 0.03630273597811218 |
| `readings.mining_a.be5_tr8.max_drawdown` | 0.5193 |
| `readings.mining_a.be5_tr8.n_big_win` | 8024 |
| `readings.mining_a.be5_tr8.payoff_ratio` | 1.924 |
| `readings.mining_a.be5_tr8.rdd_gate` | false |
| `readings.mining_a.be5_tr8.win_rate` | 0.3783 |
| `readings.mining_a.be8_tr0.avg_holding` | 14.0 |
| `readings.mining_a.be8_tr0.cagr` | 0.0116 |
| `readings.mining_a.be8_tr0.expectancy` | 0.0089 |
| `readings.mining_a.be8_tr0.give_back_share` | 0.17532491401265524 |
| `readings.mining_a.be8_tr0.margin` | 0.056792655367231604 |
| `readings.mining_a.be8_tr0.max_drawdown` | 0.428 |
| `readings.mining_a.be8_tr0.n_big_win` | 10351 |
| `readings.mining_a.be8_tr0.payoff_ratio` | 1.832 |
| `readings.mining_a.be8_tr0.rdd_gate` | false |
| `readings.mining_a.be8_tr0.win_rate` | 0.4099 |
| `readings.mining_a.be8_tr12.avg_holding` | 13.4 |
| `readings.mining_a.be8_tr12.cagr` | 0.0035 |
| `readings.mining_a.be8_tr12.expectancy` | 0.008 |
| `readings.mining_a.be8_tr12.give_back_share` | 0.16524104325178662 |
| `readings.mining_a.be8_tr12.margin` | 0.052269287020109745 |
| `readings.mining_a.be8_tr12.max_drawdown` | 0.4311 |
| `readings.mining_a.be8_tr12.n_big_win` | 10199 |
| `readings.mining_a.be8_tr12.payoff_ratio` | 1.735 |
| `readings.mining_a.be8_tr12.rdd_gate` | false |
| `readings.mining_a.be8_tr12.win_rate` | 0.4179 |
| `readings.mining_a.be8_tr15.avg_holding` | 13.8 |
| `readings.mining_a.be8_tr15.cagr` | 0.0137 |
| `readings.mining_a.be8_tr15.expectancy` | 0.0089 |
| `readings.mining_a.be8_tr15.give_back_share` | 0.17165781859617615 |
| `readings.mining_a.be8_tr15.margin` | 0.05747464387464385 |
| `readings.mining_a.be8_tr15.max_drawdown` | 0.4203 |
| `readings.mining_a.be8_tr15.n_big_win` | 10392 |
| `readings.mining_a.be8_tr15.payoff_ratio` | 1.808 |
| `readings.mining_a.be8_tr15.rdd_gate` | false |
| `readings.mining_a.be8_tr15.win_rate` | 0.4136 |
| `readings.mining_a.be8_tr8.avg_holding` | 11.2 |
| `readings.mining_a.be8_tr8.cagr` | -0.0077 |
| `readings.mining_a.be8_tr8.expectancy` | 0.0056 |
| `readings.mining_a.be8_tr8.give_back_share` | 0.12786539158382304 |
| `readings.mining_a.be8_tr8.margin` | 0.04050333075135554 |
| `readings.mining_a.be8_tr8.max_drawdown` | 0.4075 |
| `readings.mining_a.be8_tr8.n_big_win` | 8588 |
| `readings.mining_a.be8_tr8.payoff_ratio` | 1.582 |
| `readings.mining_a.be8_tr8.rdd_gate` | false |
| `readings.mining_a.be8_tr8.win_rate` | 0.4278 |
| `readings.mining_b.be0_tr0.avg_holding` | 14.1 |
| `readings.mining_b.be0_tr0.cagr` | -0.0053 |
| `readings.mining_b.be0_tr0.expectancy` | 0.0086 |
| `readings.mining_b.be0_tr0.give_back_share` | 0.12790932690768111 |
| `readings.mining_b.be0_tr0.margin` | 0.054047515875980556 |
| `readings.mining_b.be0_tr0.max_drawdown` | 0.2892 |
| `readings.mining_b.be0_tr0.n_big_win` | 22886 |
| `readings.mining_b.be0_tr0.payoff_ratio` | 1.677 |
| `readings.mining_b.be0_tr0.rdd_gate` | true |
| `readings.mining_b.be0_tr0.win_rate` | 0.4276 |
| `readings.mining_b.be0_tr12.avg_holding` | 13.0 |
| `readings.mining_b.be0_tr12.cagr` | -0.0023 |
| `readings.mining_b.be0_tr12.expectancy` | 0.0064 |
| `readings.mining_b.be0_tr12.give_back_share` | 0.12621891840104155 |
| `readings.mining_b.be0_tr12.margin` | 0.04244354527938343 |
| `readings.mining_b.be0_tr12.max_drawdown` | 0.2431 |
| `readings.mining_b.be0_tr12.n_big_win` | 22460 |
| `readings.mining_b.be0_tr12.payoff_ratio` | 1.595 |
| `readings.mining_b.be0_tr12.rdd_gate` | true |
| `readings.mining_b.be0_tr12.win_rate` | 0.4278 |
| `readings.mining_b.be0_tr15.avg_holding` | 13.5 |
| `readings.mining_b.be0_tr15.cagr` | -0.0054 |
| `readings.mining_b.be0_tr15.expectancy` | 0.0063 |
| `readings.mining_b.be0_tr15.give_back_share` | 0.12730035986802216 |
| `readings.mining_b.be0_tr15.margin` | 0.04090333075135555 |
| `readings.mining_b.be0_tr15.max_drawdown` | 0.2623 |
| `readings.mining_b.be0_tr15.n_big_win` | 22573 |
| `readings.mining_b.be0_tr15.payoff_ratio` | 1.582 |
| `readings.mining_b.be0_tr15.rdd_gate` | true |
| `readings.mining_b.be0_tr15.win_rate` | 0.4282 |
| `readings.mining_b.be0_tr8.avg_holding` | 10.6 |
| `readings.mining_b.be0_tr8.cagr` | -0.013 |
| `readings.mining_b.be0_tr8.expectancy` | 0.0062 |
| `readings.mining_b.be0_tr8.give_back_share` | 0.1116214974735875 |
| `readings.mining_b.be0_tr8.margin` | 0.04439666299963335 |
| `readings.mining_b.be0_tr8.max_drawdown` | 0.2776 |
| `readings.mining_b.be0_tr8.n_big_win` | 20059 |
| `readings.mining_b.be0_tr8.payoff_ratio` | 1.727 |
| `readings.mining_b.be0_tr8.rdd_gate` | false |
| `readings.mining_b.be0_tr8.win_rate` | 0.4111 |
| `readings.mining_b.be12_tr0.avg_holding` | 14.1 |
| `readings.mining_b.be12_tr0.cagr` | -0.0038 |
| `readings.mining_b.be12_tr0.expectancy` | 0.0085 |
| `readings.mining_b.be12_tr0.give_back_share` | 0.13946132665569477 |
| `readings.mining_b.be12_tr0.margin` | 0.053781159420289826 |
| `readings.mining_b.be12_tr0.max_drawdown` | 0.2948 |
| `readings.mining_b.be12_tr0.n_big_win` | 22740 |
| `readings.mining_b.be12_tr0.payoff_ratio` | 1.76 |
| `readings.mining_b.be12_tr0.rdd_gate` | true |
| `readings.mining_b.be12_tr0.win_rate` | 0.4161 |
| `readings.mining_b.be12_tr12.avg_holding` | 13.0 |
| `readings.mining_b.be12_tr12.cagr` | -0.0015 |
| `readings.mining_b.be12_tr12.expectancy` | 0.0064 |
| `readings.mining_b.be12_tr12.give_back_share` | 0.1296233591356868 |
| `readings.mining_b.be12_tr12.margin` | 0.04228307222009936 |
| `readings.mining_b.be12_tr12.max_drawdown` | 0.2384 |
| `readings.mining_b.be12_tr12.n_big_win` | 22408 |
| `readings.mining_b.be12_tr12.payoff_ratio` | 1.617 |
| `readings.mining_b.be12_tr12.rdd_gate` | true |
| `readings.mining_b.be12_tr12.win_rate` | 0.4244 |
| `readings.mining_b.be12_tr15.avg_holding` | 13.4 |
| `readings.mining_b.be12_tr15.cagr` | -0.0051 |
| `readings.mining_b.be12_tr15.expectancy` | 0.0062 |
| `readings.mining_b.be12_tr15.give_back_share` | 0.1352746782580393 |
| `readings.mining_b.be12_tr15.margin` | 0.04079335863377609 |
| `readings.mining_b.be12_tr15.max_drawdown` | 0.2681 |
| `readings.mining_b.be12_tr15.n_big_win` | 22474 |
| `readings.mining_b.be12_tr15.payoff_ratio` | 1.635 |
| `readings.mining_b.be12_tr15.rdd_gate` | true |
| `readings.mining_b.be12_tr15.win_rate` | 0.4203 |
| `readings.mining_b.be12_tr8.avg_holding` | 10.6 |
| `readings.mining_b.be12_tr8.cagr` | -0.013 |
| `readings.mining_b.be12_tr8.expectancy` | 0.0062 |
| `readings.mining_b.be12_tr8.give_back_share` | 0.1116214974735875 |
| `readings.mining_b.be12_tr8.margin` | 0.04439666299963335 |
| `readings.mining_b.be12_tr8.max_drawdown` | 0.2776 |
| `readings.mining_b.be12_tr8.n_big_win` | 20059 |
| `readings.mining_b.be12_tr8.payoff_ratio` | 1.727 |
| `readings.mining_b.be12_tr8.rdd_gate` | false |
| `readings.mining_b.be12_tr8.win_rate` | 0.4111 |
| `readings.mining_b.be5_tr0.avg_holding` | 13.2 |
| `readings.mining_b.be5_tr0.cagr` | -0.0257 |
| `readings.mining_b.be5_tr0.expectancy` | 0.0081 |
| `readings.mining_b.be5_tr0.give_back_share` | 0.2011523065817967 |
| `readings.mining_b.be5_tr0.margin` | 0.05219389543668784 |
| `readings.mining_b.be5_tr0.max_drawdown` | 0.2095 |
| `readings.mining_b.be5_tr0.n_big_win` | 20909 |
| `readings.mining_b.be5_tr0.payoff_ratio` | 2.309 |
| `readings.mining_b.be5_tr0.rdd_gate` | false |
| `readings.mining_b.be5_tr0.win_rate` | 0.3544 |
| `readings.mining_b.be5_tr12.avg_holding` | 12.3 |
| `readings.mining_b.be5_tr12.cagr` | 0.0016 |
| `readings.mining_b.be5_tr12.expectancy` | 0.0059 |
| `readings.mining_b.be5_tr12.give_back_share` | 0.19151650370759235 |
| `readings.mining_b.be5_tr12.margin` | 0.040231227844021944 |
| `readings.mining_b.be5_tr12.max_drawdown` | 0.1985 |
| `readings.mining_b.be5_tr12.n_big_win` | 20629 |
| `readings.mining_b.be5_tr12.payoff_ratio` | 2.103 |
| `readings.mining_b.be5_tr12.rdd_gate` | true |
| `readings.mining_b.be5_tr12.win_rate` | 0.3625 |
| `readings.mining_b.be5_tr15.avg_holding` | 12.7 |
| `readings.mining_b.be5_tr15.cagr` | 0.0011 |
| `readings.mining_b.be5_tr15.expectancy` | 0.0058 |
| `readings.mining_b.be5_tr15.give_back_share` | 0.19769013714810682 |
| `readings.mining_b.be5_tr15.margin` | 0.03932866242038219 |
| `readings.mining_b.be5_tr15.max_drawdown` | 0.1765 |
| `readings.mining_b.be5_tr15.n_big_win` | 20578 |
| `readings.mining_b.be5_tr15.payoff_ratio` | 2.14 |
| `readings.mining_b.be5_tr15.rdd_gate` | true |
| `readings.mining_b.be5_tr15.win_rate` | 0.3578 |
| `readings.mining_b.be5_tr8.avg_holding` | 10.2 |
| `readings.mining_b.be5_tr8.cagr` | -0.0135 |
| `readings.mining_b.be5_tr8.expectancy` | 0.0059 |
| `readings.mining_b.be5_tr8.give_back_share` | 0.15412034910427194 |
| `readings.mining_b.be5_tr8.margin` | 0.04233572593800977 |
| `readings.mining_b.be5_tr8.max_drawdown` | 0.2514 |
| `readings.mining_b.be5_tr8.n_big_win` | 19062 |
| `readings.mining_b.be5_tr8.payoff_ratio` | 2.065 |
| `readings.mining_b.be5_tr8.rdd_gate` | false |
| `readings.mining_b.be5_tr8.win_rate` | 0.3686 |
| `readings.mining_b.be8_tr0.avg_holding` | 13.9 |
| `readings.mining_b.be8_tr0.cagr` | -0.0545 |
| `readings.mining_b.be8_tr0.expectancy` | 0.0084 |
| `readings.mining_b.be8_tr0.give_back_share` | 0.1598354739049749 |
| `readings.mining_b.be8_tr0.margin` | 0.05323424657534248 |
| `readings.mining_b.be8_tr0.max_drawdown` | 0.3288 |
| `readings.mining_b.be8_tr0.n_big_win` | 22238 |
| `readings.mining_b.be8_tr0.payoff_ratio` | 1.92 |
| `readings.mining_b.be8_tr0.rdd_gate` | false |
| `readings.mining_b.be8_tr0.win_rate` | 0.3957 |
| `readings.mining_b.be8_tr12.avg_holding` | 12.8 |
| `readings.mining_b.be8_tr12.cagr` | -0.0288 |
| `readings.mining_b.be8_tr12.expectancy` | 0.0062 |
| `readings.mining_b.be8_tr12.give_back_share` | 0.14992663522086866 |
| `readings.mining_b.be8_tr12.margin` | 0.041255297532656054 |
| `readings.mining_b.be8_tr12.max_drawdown` | 0.3022 |
| `readings.mining_b.be8_tr12.n_big_win` | 21943 |
| `readings.mining_b.be8_tr12.payoff_ratio` | 1.756 |
| `readings.mining_b.be8_tr12.rdd_gate` | false |
| `readings.mining_b.be8_tr12.win_rate` | 0.4041 |
| `readings.mining_b.be8_tr15.avg_holding` | 13.3 |
| `readings.mining_b.be8_tr15.cagr` | -0.0386 |
| `readings.mining_b.be8_tr15.expectancy` | 0.006 |
| `readings.mining_b.be8_tr15.give_back_share` | 0.15586931357340283 |
| `readings.mining_b.be8_tr15.margin` | 0.03998776978417268 |
| `readings.mining_b.be8_tr15.max_drawdown` | 0.3262 |
| `readings.mining_b.be8_tr15.n_big_win` | 21961 |
| `readings.mining_b.be8_tr15.payoff_ratio` | 1.78 |
| `readings.mining_b.be8_tr15.rdd_gate` | false |
| `readings.mining_b.be8_tr15.win_rate` | 0.3997 |
| `readings.mining_b.be8_tr8.avg_holding` | 10.5 |
| `readings.mining_b.be8_tr8.cagr` | -0.0068 |
| `readings.mining_b.be8_tr8.expectancy` | 0.0062 |
| `readings.mining_b.be8_tr8.give_back_share` | 0.1159761139182361 |
| `readings.mining_b.be8_tr8.margin` | 0.044218419144307464 |
| `readings.mining_b.be8_tr8.max_drawdown` | 0.2713 |
| `readings.mining_b.be8_tr8.n_big_win` | 19982 |
| `readings.mining_b.be8_tr8.payoff_ratio` | 1.758 |
| `readings.mining_b.be8_tr8.rdd_gate` | false |
| `readings.mining_b.be8_tr8.win_rate` | 0.4068 |
| `verdict` | "falsified" |
| `window_usage` | {"k": null, "note": "扫描模式只读挖掘 A∪B——判定段不读、批次门不触发", "window": "not_read"} |
| `windows` | {"mining_a": ["2000-01-01", "2016-12-31"], "mining_b": ["2022-01-01", "2026-09-04"]} |
<!-- /digest -->
