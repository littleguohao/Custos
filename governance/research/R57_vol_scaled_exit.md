# R57 · B1 出场宽度按个股波动缩放（判毕）

> **家族**：交易管理 × 出场（B1 信号与入场钉死现行，只改止损宽度与 BBI 跌破的容忍度）　|
> **证据等级**：L2（双挖掘窗 + 簇配对区间 + 每臂 200 条整簇随机臂 + 固定宽度归因对照；判定段未读）　|
> **状态**：❌ **判毕 falsified（2026-12-16，`r57_v1`）**——S / V1 / V2 全部 C2 / C3 不过；不进入判定段、不改 live；工具 v0.689；TODO #146 闭环　|
> **依赖**：上游：`mechanism_hypotheses_v1.md` H2 与第一轮描述读数（快照 1000 只：两段都是波动越大大单越多、大亏也越多，B 段 margin 随波动单调上升）｜R50 兑现（B1 匹配波段平均只拿到幅度的 1.1% / 4.3%，BBI 跌破出场占多数）｜R47（固定百分比的保本 / 移动止损都不如现行，falsified）｜R44（固定止损宽度 5%~20% 寻优，falsified）｜R10（止损 5% 是崖）｜R52（同信号集、同判据件）｜波动回看 120 根（owner 2026-12-15；🔄 原拟同 R49 `vol60` 的 60 根）
> 索引与主图见 [`README.md`](README.md)。

## 主题

现行出场对所有票用同一口径：持有盈亏 −10% 止损，站上 BBI 后连续 2 日收盘跌破 BBI 清仓。同样一个 −10% 或「跌破 BBI」，在日波动 1.5% 的票上是一次真正的转弱，在日波动 4% 的票上只是一次正常的波动。
第一轮描述读数显示，B1 的大单集中在高波动票里；R50 兑现读数显示 B1 交易平均只拿到波段幅度的 1%~4%，出场以 BBI 跌破为主。R44、R47 改的都是「对所有票一样宽」的固定百分比，已判否。
本单元只问一件事：**出场的容忍度跟着个股自身的波动走，能不能让 B1 交易更好；如果能，好处是不是来自「跟着波动走」本身，而不只是整体放宽。**

## 目标

1. 主问题：三条波动缩放出场（低波动票止损按波动收紧、BBI 跌破线下移 0.5 倍 / 1 倍日波动），相对现行出场的 Δmargin 是否两窗为正、近年逐年稳定、且超出「把波动随机分给别的票」的选择效应。
2. 归因：BBI 缩放臂是否也好于「所有票下移同样幅度」的固定宽度对照臂——好于才说明是「跟着波动走」起作用。
3. 描述：按波动三分位拆开的 Δ（预期改善集中在高波动组、低波动组基本不变）、≥+20% 笔数、大亏率、出场原因分布、平均持有天数。

## 结论

**❌ 判毕 falsified（L2，2026-12-16，`r57_v1`）。** S / V1 / V2 全部 C2 / C3 不过，不进入判定段；live 出场（−7% 减仓、−10% 止损、BBI 两日跌破清仓）不改。

| 臂 | 挖掘 A：Δmargin［簇 95%］ | 挖掘 B：Δmargin［簇 95%］ | C4 / 结局 |
|---|---|---|---|
| S 低波动收紧止损 | +0.0363pp［−0.0468，+0.1151］ | +0.2177pp［+0.1617，+0.2737］ | confirmed_pass / ❌ |
| V1 BBI 下移 0.5σ | +1.3167pp［+0.8344，+1.7553］ | −1.4339pp［−1.6547，−1.1899］ | confirmed_pass / ❌ |
| V2 BBI 下移 1.0σ | +2.9369pp［+2.2372，+3.6144］ | −4.0171pp［−4.3330，−3.6365］ | confirmed_fail / ❌ |

| 问题 | 机械判决 | 实质读数 | 不能读成什么 |
|---|---|---|---|
| ① 波动缩放出场是否好于现行（C1~C4） | 三臂 C1 全过、C2 / C3 全不过 | S 仅 A 跨 0 且 2022 / 2023 反向；V1 / V2 在 B 段 2022~2025 每年全负 | A 段改善或 C4 过线不等于双窗有效 |
| ② 好处是否来自「跟着波动走」（归因对照） | V1 / V2 点估计均优于固定宽度 F1 / F2，但跨窗门不过 | F1 / F2 也呈 A 正、B 负；V2 高波动组 A +4.77pp、B −5.87pp | 优于固定宽度不等于机制跨窗稳定 |
| ③ 改善是否集中在高波动组（描述） | 只有 A 段符合方向，B 段反向 | V2 大亏率 A 26.57% / B 28.09%，高于 B0 的 18.84% / 19.43% | 右尾笔数增加不能抵消大亏与反向 |

50bp 副成本下五组臂 × 窗均未翻号。样本 A/B = 174,064 / 375,834，MDE 约 A 0.39~0.55pp、B 0.31~0.44pp，反向效应大于功效门，不是样本不足。σ_med=2.7005%；不足 120 根剔除 A/B=8,414 / 10,130，段末同剔 16,569 / 16,983。
审计注记：301661、688827、688845、920067、920085、920113、920309、920319 有权息不可得并回退未复权的告警；未事后删样或改口径。

---

## 证据与过程

### 实验单元（写死，与 R47 / R52 / R56 同信号集）

- 信号：日 J<13 ∧ 0AMV 做多（`exit_campaign.warm_v0_signals` 的 j_low 信号），collect_all：每个信号日一笔。
- 参照臂 B0：`plan_rules_replay.LIVE_PARAMS`（收盘口径 −10% 止损、BBI 两日跌破清仓、双中大阳分批），成本 25bp。
- 波动 σᵢ：信号日（含）前 120 根日收益率的标准差，只读 ≤ 信号日（owner 2026-12-15 改 120 根：量的是这只票平时的波动性格，少受信号前那一段下跌影响；🔄 原拟 60 根，同 R49 `vol60`）。不足 120 根的信号不进本单元（`backtest_factors` 段前预热 300 根，绝大多数信号够用；剔除数写进产物）。
- 中位波动 σ_med：两个挖掘段全部信号 σᵢ 的中位数（只看信号，不看收益），写进产物；判定段读数沿用挖掘段算出的值，不重算。
- 窗口：挖掘 A（`SEG_A_START`~2016-12-31）、挖掘 B（2022-01-01~2026-09-04，段末隔离带 `entry_deadline`）；判定段只在候选冻结后由 owner 发令读一次。

### 臂（拟）

| 臂 | 止损 | BBI 跌破清仓 | 角色 |
|---|---|---|---|
| B0 | −10% | 收盘 < BBI，连续 2 日 | 参照（现行） |
| S | −10% × σᵢ / σ_med，夹在 [7%, 10%] | 同 B0 | 候选：波动低于中位的票止损按比例收紧（最紧 7%），其余维持 10% |
| V1 | 同 B0 | 收盘 < BBI × (1 − 0.5σᵢ)，连续 2 日 | 候选 |
| V2 | 同 B0 | 收盘 < BBI × (1 − 1.0σᵢ)，连续 2 日 | 候选 |
| F1 | 同 B0 | 收盘 < BBI × (1 − 0.5σ_med)，连续 2 日 | 归因对照：所有票下移同样幅度 |
| F2 | 同 B0 | 收盘 < BBI × (1 − 1.0σ_med)，连续 2 日 | 归因对照 |

- 止损范围 [7%, 10%]（owner 2026-12-15）：与 live 的 −7% 减仓线、−10% 止损线对齐，单笔亏损不超过现行。🔄 原拟 [5%, 20%]（宽度中性：高波动票放宽到 20%），owner 认为太宽——单票 20% 仓位时 −20% 止损约亏总权益 4%。因此 S 只检验「低波动票止损收紧」，**不检验高波动票放宽止损**；「高波动票要更多空间」只由 V1 / V2（BBI 跌破线下移）检验，R50 兑现里 BBI 跌破出场（约 7.6 万笔）也远多于止损出场（约 2.7 万笔）。
- 候选 3 条（m = 3）；F1 / F2 只作归因，不当候选。
- 「站上 BBI 才开始看跌破」「双中大阳分批」「−7% 减仓」等其余规则全部同 B0。

### 读数口径（写死）

- 主量：margin（`criteria_kit._weighted_margin` 同口径），臂 − B0 的 Δmargin，簇配对（簇 = 同票连续信号，`criteria_kit.cluster_ids`）。
- 描述：按 σᵢ 三分位拆开的 Δmargin；60 根口径的 σ 三分位同样拆一遍（与第一轮描述读数对照，不进判据）；≥+20% 笔数；大亏（≤ −10%）率；出场原因分布；平均持有天数；50bp 副成本下的 Δ（`cost_sensitivity`）。

### 判据（拟，跑数前写死）

- **C1 样本**：两窗各自，臂的已实现交易所属信号簇 ≥30（`criteria_kit.MIN_CLUSTERS`）。不过 ⇒ untested。
- **C2 双窗为正**：两窗各自 Δmargin 的簇稳健 95% 下界 > 0（`margin_delta_bounds`，v0.501 口径）。
- **C3 稳定、右尾与归因**：挖掘 B 2022~2025 逐年稳定（`criteria_kit.yearly_stability`）；≥+20% 笔数 ≥ B0 的 0.8 倍；V1 / V2 另须两窗 Δmargin 点估计都高于对应的 F1 / F2。
- **C4 选择效应**：随机臂 N = 200——把 σᵢ 在同一窗的信号之间随机打乱后按同一公式重放（整簇抽签，`criteria_kit.cluster_draw`，同簇同签），波动分布不变、只断开「宽度跟着自己的波动走」；
  池 = 随机臂 Δmargin（两窗合并口径），候选 Δmargin > `criteria_kit.batch_threshold(pool, m=3)`。
- **结局**：四态 `verdict_four_state`；candidate 冻结配置（含 σ_med），由 owner 发令新开批次读判定段 2017~2021 一次。

### 功效（跑数前估）

- 按 R47 参照格的信号簇数（A 74,790 / B 114,305）作有效样本、胜率 0.44、配对 ρ = 0.75（`power_mde`，k = 2.8；SE 为下界）：Δmargin 的 MDE 约 A 0.36~0.72pp、B 0.29~0.58pp（deff 1~4）。
- 合理效应：R47 的 15 个保本 / 移动止损格相对参照差 0.1~1.7pp，出场改动的效应量级在 1pp 上下，本设计能分辨。
- 按 σ 三分位拆开后每组样本约三分之一，MDE 约放大 1.7 倍，只作描述。

### 窗口与批次纪律（写死）

- 挖掘段不过批次门、不登记 `window_usage`；判定段只在候选冻结、owner 发令后读一次（新开批次，过闸即写 claim）。
- 判定段已被 R54 读过一次，本单元若进判定段是第二次读；判读时如实写明。

### 写死的风险注记（判读时逐条核对）

1. 臂与参数（σ 窗 120 根、止损夹 [7%, 10%]、0.5 / 1.0 倍）在跑数前写死，跑后不改；修改走预注册修订。
6. S 臂的平均止损比现行紧（一半的票不变、一半收紧），它的读数混着「整体收紧」的效应；R44 固定宽度扫描可作参照。
2. 本单元的动机来自挖掘段描述读数（快照 1000 只），挖掘段读数与动机同源，不独立；独立检验只有判定段。
3. 放宽 BBI 跌破会拿得更久，也会在转弱时多回吐；必须同时看大亏率与出场原因，不能只看 margin。
4. 幸存者偏差（R14）：2021 后无退市股，高波动小盘在挖掘 B 偏乐观。
5. 实盘执行：σᵢ 与跌破线要能在 1800 / 1700 报告里算出、写进持仓计划，否则即使过线也不能上 live；工具里用同一实现。

### 工程落点（✅ v0.689）

- `backtest_factors.simulate_b1_trade` 增 `bbi_exit_band`（跌破判定线 = BBI × (1 − band)，落在两者之间算未跌破、连破计数清零；缺省 0 = 现行逐位不变，钉测）。改 `backtest_factors` 会换重放备忘目录。
- 研究终端 `research/vol_exit_study.py`：信号与 R52 同口径（`evaluate_trades` + `j_low_gate`，不需要 V0 分）；每个信号预算止损档 7.00~10.00（0.25 步，13 档）与跌破下移档 0~8%（0.25 个百分点步，33 档）的交易结果，各臂与 C4 随机臂按 σ 换算档号后查表（真实臂与随机臂同一四舍五入口径；超 8% 夹到 8%）；任一档段末未平或买不到 ⇒ 该信号所有臂同剔；不足 120 根的信号剔除并计数。
- 判据件：`criteria_kit.margin_delta_bounds` / `yearly_stability` / `cluster_draw` / `assemble_c4_pool` / `batch_threshold` / `verdict_four_state`；窗口 `mining_violation` + `entry_deadline`；`resolve_count` + `check_reach`；`provenance.build`；副成本平移 50bp。
- 钉测 `tests/test_vol_exit_study.py`：BBI 下移推迟跌破、0 档逐位不变；档位映射；C4 零假设两连测（同簇同 σ、同簇随机效应）、真效应哨兵（收益在「下移 = 自身 σ」处最高 ⇒ V2 过 C4 且好于 F2）、回归哨兵（逐信号独立抽 σ ⇒ 零假设误判）；段末 / 无 σ 剔除、空结果护栏、判定段拒读、入口登记。`result_digest.SPECS` r57 + 真实产物零缺失用例。
- 开发机快照冒烟（200 票，10 进程）：端到端 94 秒；σ_med 2.7%，不足 120 根剔除约 5%，段末同剔约 4%~9%。

### 回填区（跑数摘要）

<!-- digest:results/R57/r57_v1.json -->
**跑数摘要** `r57_v1`（kind=r57，产物 `_vol_exit__r57_v1.json` sha256 `11245638e36df225`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `arms.S.C1` | true |
| `arms.S.C2` | false |
| `arms.S.C3` | false |
| `arms.S.beats_fixed_twin` | null |
| `arms.S.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": 7.139831424871068e-05, "state": "confirmed_pass", "threshold": 0.0006273143564975436} |
| `arms.S.merged_delta` | 0.0015924526848417608 |
| `arms.S.tail_ok` | true |
| `arms.S.verdict` | "falsified" |
| `arms.S.windows` | {"mining_a": {"delta": 0.00036312950875244665, "hi": 0.0011510843548176552, "lo": -0.00046840116226064125, "margin": 0.06614608617666451, "margin_b0": 0.06578295666791206, "mean_ret": 1.0677, "n_big": 10362, "n_big_b0": 10483, "n_clusters": 64746, "n_trades": 174064, "p_loss": 0.1479, "p_loss_b0": 0.1884}, "mining_b": {"delta": 0.002177135296719035, "hi": 0.0027368682833049385, "lo": 0.0016166148347329864, "margin": 0.045120423225279316, "margin_b0": 0.04294328792856028, "mean_ret": 0.704, "n_big": 23221, "n_big_b0": 23411, "n_clusters": 100277, "n_trades": 375834, "p_loss": 0.1478, "p_loss_b0": 0.1943}} |
| `arms.S.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.005781160658392532, "judged": true, "lo": -0.008048433873801056, "n_clusters": 20018, "point": -0.006967612957401725, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.001945960567066176, "judged": true, "lo": -0.005002687771710276, "n_clusters": 32539, "point": -0.0034802092225221792, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": 0.005512373507044879, "judged": true, "lo": 0.003689536922740583, "n_clusters": 23907, "point": 0.004634077102344869, "same_direction": true, "significantly_reversed": false}, "2025": {"hi": 7.148632925619872e-05, "judged": true, "lo": -0.0015214317906219132, "n_clusters": 10132, "point": -0.0007031454974345541, "same_direction": false, "significantly_reversed": false}}} |
| `arms.V1.C1` | true |
| `arms.V1.C2` | false |
| `arms.V1.C3` | false |
| `arms.V1.beats_fixed_twin` | true |
| `arms.V1.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.008438713639022932, "state": "confirmed_pass", "threshold": -0.00733945938500824} |
| `arms.V1.merged_delta` | -0.004705558298825074 |
| `arms.V1.tail_ok` | true |
| `arms.V1.verdict` | "falsified" |
| `arms.V1.windows` | {"mining_a": {"delta": 0.013166764113077656, "hi": 0.017552652565611997, "lo": 0.008343589940020475, "margin": 0.07894972078098972, "margin_b0": 0.06578295666791206, "mean_ret": 1.7461, "n_big": 14568, "n_big_b0": 10483, "n_clusters": 64746, "n_trades": 174064, "p_loss": 0.205, "p_loss_b0": 0.1884}, "mining_b": {"delta": -0.01433889772698188, "hi": -0.011898759099299676, "lo": -0.016547168538612378, "margin": 0.0286043902015784, "margin_b0": 0.04294328792856028, "mean_ret": 0.5701, "n_big": 30097, "n_big_b0": 23411, "n_clusters": 100277, "n_trades": 375834, "p_loss": 0.2094, "p_loss_b0": 0.1943}} |
| `arms.V1.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.012162391866296557, "judged": true, "lo": -0.024308872552610057, "n_clusters": 20018, "point": -0.01864941554305466, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.013058412326526124, "judged": true, "lo": -0.025547431229260474, "n_clusters": 32539, "point": -0.019051041471474017, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.004978534119316665, "judged": true, "lo": -0.011677304105234342, "n_clusters": 23907, "point": -0.008463513062299755, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.034120028612183204, "judged": true, "lo": -0.05503055720878365, "n_clusters": 10132, "point": -0.04475076553784768, "same_direction": false, "significantly_reversed": true}}} |
| `arms.V2.C1` | true |
| `arms.V2.C2` | false |
| `arms.V2.C3` | false |
| `arms.V2.beats_fixed_twin` | true |
| `arms.V2.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.014612919687462977, "state": "confirmed_fail", "threshold": -0.012805874305754361} |
| `arms.V2.merged_delta` | -0.01367272627158489 |
| `arms.V2.tail_ok` | true |
| `arms.V2.verdict` | "falsified" |
| `arms.V2.windows` | {"mining_a": {"delta": 0.029369110348016453, "hi": 0.03614366464898567, "lo": 0.02237244560301885, "margin": 0.09515206701592852, "margin_b0": 0.06578295666791206, "mean_ret": 3.0953, "n_big": 20193, "n_big_b0": 10483, "n_clusters": 64746, "n_trades": 174064, "p_loss": 0.2657, "p_loss_b0": 0.1884}, "mining_b": {"delta": -0.0401714063960007, "hi": -0.03636492557407467, "lo": -0.043329908353023056, "margin": 0.0027718815325595836, "margin_b0": 0.04294328792856028, "mean_ret": 0.0714, "n_big": 36030, "n_big_b0": 23411, "n_clusters": 100277, "n_trades": 375834, "p_loss": 0.2809, "p_loss_b0": 0.1943}} |
| `arms.V2.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.06092675774165204, "judged": true, "lo": -0.07699485398654365, "n_clusters": 20018, "point": -0.0690030312050195, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.021275133511791604, "judged": true, "lo": -0.03694056605652245, "n_clusters": 32539, "point": -0.02876596994453756, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.03470646777383579, "judged": true, "lo": -0.04495866212149889, "n_clusters": 23907, "point": -0.03970996075673294, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.05966263730271696, "judged": true, "lo": -0.08551254845201506, "n_clusters": 10132, "point": -0.07211595303695062, "same_direction": false, "significantly_reversed": true}}} |
| `controls` | {"F1": {"mining_a": {"delta": 0.007919292441603665, "hi": 0.012436928949968515, "lo": 0.0036575223764929734, "margin": 0.07370224910951573, "margin_b0": 0.06578295666791206, "mean_ret": 1.5727, "n_big": 14106, "n_big_b0": 10483, "n_clusters": 64746, "n_trades": 174064, "p_loss": 0.2003, "p_loss_b0": 0.1884}, "mining_b": {"delta": -0.01495889564716002, "hi": -0.012784067849055211, "lo": -0.017167216999864048, "margin": 0.02798439228140026, "margin_b0": 0.04294328792856028, "mean_ret": 0.545, "n_big": 29253, "n_big_b0": 23411, "n_clusters": 100277, "n_trades": 375834, "p_loss": 0.2052, "p_loss_b0": 0.1943}}, "F2": {"mining_a": {"delta": 0.021429808754400953, "hi": 0.028391006399251517, "lo": 0.014213611539260313, "margin": 0.08721276542231302, "margin_b0": 0.06578295666791206, "mean_ret": 2.8591, "n_big": 20935, "n_big_b0": 10483, "n_clusters": 64746, "n_trades": 174064, "p_loss": 0.2708, "p_loss_b0": 0.1884}, "mining_b": {"delta": -0.04250085364865064, "hi": -0.03930668382188986, "lo": -0.04626296872983415, "margin": 0.00044243427990964257, "margin_b0": 0.04294328792856028, "mean_ret": 0.0114, "n_big": 36421, "n_big_b0": 23411, "n_clusters": 100277, "n_trades": 375834, "p_loss": 0.2747, "p_loss_b0": 0.1943}}} |
| `cost_sensitivity` | {"base_bps": 25.0, "deltas": {"F1_vs_B0_mining_a": {"base": 0.00792, "flip": false, "side": 0.01117}, "F1_vs_B0_mining_b": {"base": -0.01496, "flip": false, "side": -0.01176}, "F2_vs_B0_mining_a": {"base": 0.02143, "flip": false, "side": 0.02901}, "F2_vs_B0_mining_b": {"base": -0.0425, "flip": false, "side": -0.03579}, "S_vs_B0_mining_a": {"base": 0.00036, "flip": false, "side": 0.00018}, "S_vs_B0_mining_b": {"base": 0.00218, "flip": false, "side": 0.00197}, "V1_vs_B0_mining_a": {"base": 0.01317, "flip": false, "side": 0.01664}, "V1_vs_B0_mining_b": {"base": -0.01434, "flip": false, "side": -0.01088}, "V2_vs_B0_mining_a": {"base": 0.02937, "flip": false, "side": 0.03665}, "V2_vs_B0_mining_b": {"base": -0.04017, "flip": false, "side": -0.03346}}, "side_bps": 50.0} |
| `criteria_version` | "v0.689" |
| `desc` | {"B0": {"mining_a": {"exit_mix": {"hold_mean": 13.59, "reasons": {"bbi_exit": 141444, "stop": 32620}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 58021}, "low": {"delta": 0.0, "n": 58022}, "mid": {"delta": 0.0, "n": 58021}}, "terciles_sigma60": {"high": {"delta": 0.0, "n": 58021}, "low": {"delta": 0.0, "n": 58022}, "mid": {"delta": 0.0, "n": 58021}}}, "mining_b": {"exit_mix": {"hold_mean": 13.99, "reasons": {"bbi_exit": 303088, "stop": 72746}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 125278}, "low": {"delta": 0.0, "n": 125278}, "mid": {"delta": 0.0, "n": 125278}}, "terciles_sigma60": {"high": {"delta": 0.0, "n": 125278}, "low": {"delta": 0.0, "n": 125278}, "mid": {"delta": 0.0, "n": 125278}}}}, "F1": {"mining_a": {"exit_mix": {"hold_mean": 18.75, "reasons": {"bbi_exit": 139521, "stop": 34543}}, "terciles_sigma120": {"high": {"delta": 0.00801, "n": 58021}, "low": {"delta": 0.00429, "n": 58022}, "mid": {"delta": 0.01181, "n": 58021}}, "terciles_sigma60": {"high": {"delta": 0.00372, "n": 58021}, "low": {"delta": 0.02064, "n": 58022}, "mid": {"delta": 0.0105, "n": 58021}}}, "mining_b": {"exit_mix": {"hold_mean": 18.68, "reasons": {"bbi_exit": 299383, "stop": 76451}}, "terciles_sigma120": {"high": {"delta": -0.01402, "n": 125278}, "low": {"delta": -0.00296, "n": 125278}, "mid": {"delta": -0.01344, "n": 125278}}, "terciles_sigma60": {"high": {"delta": -0.01624, "n": 125278}, "low": {"delta": -0.00377, "n": 125278}, "mid": {"delta": -0.00879, "n": 125278}}}}, "F2": {"mining_a": {"exit_mix": {"hold_mean": 30.39, "reasons": {"bbi_exit": 127745, "stop": 46319}}, "terciles_sigma120": {"high": {"delta": 0.03169, "n": 58021}, "low": {"delta": 0.01808, "n": 58022}, "mid": {"delta": 0.01803, "n": 58021}}, "terciles_sigma60": {"high": {"delta": 0.00372, "n": 58021}, "low": {"delta": 0.05866, "n": 58022}, "mid": {"delta": 0.0216, "n": 58021}}}, "mining_b": {"exit_mix": {"hold_mean": 29.39, "reasons": {"bbi_exit": 274402, "stop": 101432}}, "terciles_sigma120": {"high": {"delta": -0.03964, "n": 125278}, "low": {"delta": -0.01654, "n": 125278}, "mid": {"delta": -0.04541, "n": 125278}}, "terciles_sigma60": {"high": {"delta": -0.0426, "n": 125278}, "low": {"delta": -0.01961, "n": 125278}, "mid": {"delta": -0.0375, "n": 125278}}}}, "S": {"mining_a": {"exit_mix": {"hold_mean": 13.06, "reasons": {"bbi_exit": 137108, "stop": 36956}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 58021}, "low": {"delta": 0.00021, "n": 58022}, "mid": {"delta": 0.00046, "n": 58021}}, "terciles_sigma60": {"high": {"delta": -0.00013, "n": 58021}, "low": {"delta": 0.00282, "n": 58022}, "mid": {"delta": -0.00193, "n": 58021}}}, "mining_b": {"exit_mix": {"hold_mean": 13.48, "reasons": {"bbi_exit": 292953, "stop": 82881}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 125278}, "low": {"delta": 0.00489, "n": 125278}, "mid": {"delta": 0.00024, "n": 125278}}, "terciles_sigma60": {"high": {"delta": -0.0, "n": 125278}, "low": {"delta": 0.00191, "n": 125278}, "mid": {"delta": 0.00338, "n": 125278}}}}, "V1": {"mining_a": {"exit_mix": {"hold_mean": 18.92, "reasons": {"bbi_exit": 138724, "stop": 35340}}, "terciles_sigma120": {"high": {"delta": 0.02013, "n": 58021}, "low": {"delta": -0.00039, "n": 58022}, "mid": {"delta": 0.01136, "n": 58021}}, "terciles_sigma60": {"high": {"delta": 0.00664, "n": 58021}, "low": {"delta": 0.0183, "n": 58022}, "mid": {"delta": 0.01795, "n": 58021}}}, "mining_b": {"exit_mix": {"hold_mean": 18.9, "reasons": {"bbi_exit": 297784, "stop": 78050}}, "terciles_sigma120": {"high": {"delta": -0.02508, "n": 125278}, "low": {"delta": 0.00087, "n": 125278}, "mid": {"delta": -0.01486, "n": 125278}}, "terciles_sigma60": {"high": {"delta": -0.02501, "n": 125278}, "low": {"delta": 0.0018, "n": 125278}, "mid": {"delta": -0.01133, "n": 125278}}}}, "V2": {"mining_a": {"exit_mix": {"hold_mean": 27.86, "reasons": {"bbi_exit": 128332, "stop": 45732}}, "terciles_sigma120": {"high": {"delta": 0.0477, "n": 58021}, "low": {"delta": 0.00619, "n": 58022}, "mid": {"delta": 0.01821, "n": 58021}}, "terciles_sigma60": {"high": {"delta": 0.00934, "n": 58021}, "low": {"delta": 0.05552, "n": 58022}, "mid": {"delta": 0.03553, "n": 58021}}}, "mining_b": {"exit_mix": {"hold_mean": 27.26, "reasons": {"bbi_exit": 271248, "stop": 104586}}, "terciles_sigma120": {"high": {"delta": -0.05874, "n": 125278}, "low": {"delta": -0.00937, "n": 125278}, "mid": {"delta": -0.04466, "n": 125278}}, "terciles_sigma60": {"high": {"delta": -0.06127, "n": 125278}, "low": {"delta": -0.01248, "n": 125278}, "mid": {"delta": -0.03369, "n": 125278}}}}} |
| `n_edge_dropped` | {"mining_a": 16569, "mining_b": 16983} |
| `n_no_sigma` | {"mining_a": 8414, "mining_b": 10130} |
| `n_signals` | {"mining_a": 174064, "mining_b": 375834} |
| `power` | {"mining_a": {"mde_pp": {"1.0": 0.39, "1.5": 0.47, "2.0": 0.55}, "n_b0": 174064, "n_clusters": 64746, "wr_b0": 0.4448}, "mining_b": {"mde_pp": {"1.0": 0.31, "1.5": 0.38, "2.0": 0.44}, "n_b0": 375834, "n_clusters": 100277, "wr_b0": 0.4237}} |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\vol_exit_study.py --warm-procs 4 --tag r57_v1" |
| `provenance.data_last_date` | "2026-06-05" |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "6a0a8f89c3" |
| `provenance.n_codes` | 5589 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "458268848aa9aeb3" |
| `sigma_bars` | 120 |
| `sigma_med` | 0.027005309868116664 |
| `stop_range` | [7.0, 10.0] |
| `verdicts` | {"S": "falsified", "V1": "falsified", "V2": "falsified"} |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
<!-- /digest -->
