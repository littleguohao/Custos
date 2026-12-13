# R52 · owner 批语入场规则：等条件出现再进 / 风险过滤 vs 当根进（判毕）

> **家族**：交易管理 × 入场时点（B1 信号已定，只改「什么时候进 / 进不进」）　|
> **证据等级**：L2（双挖掘窗 + 簇配对区间 + 每臂 200 条整簇随机臂；判定段未读）　|
> **状态**：❌ **判毕 falsified（2026-12-13，`r52_v1`）**——8 臂全部 falsified，0 candidate；不进入判定段、不改 live；工具 v0.536 / 实现与判据 v0.545；第二批第 3 步完成（TODO #129）　|
> **依赖**：上游：owner 买点批语复盘（`calibration_inventory.md` 第 6 条，141 条描述性读数：等底分型 / 等绿柱缩短在样本里改善了 20 日表现）｜条件定义单一来源 `research/remark_rules.py`（v0.517）｜判据件 `criteria_kit`（v0.501 质量门 + 近年逐年稳定）｜出场 `plan_rules_replay.LIVE_PARAMS`（与 R47 同）｜约束：R11 / R14｜判据纪律：R12、research README「研究纪律」
> 索引与主图见 [`README.md`](README.md)。

## 主题

owner 看 B1 点时的习惯写法是「现在不买，等 X 出现再考虑，等不到就不买」以及「看到 Y 就不买」。141 条批语复盘显示部分写法
（等底分型、等绿柱缩短）在小样本里改善了 20 日表现。本单元把这些写法机械化，放到挖掘段全部 B1 信号上检验：
**同一批信号，按批语规则改进场时点 / 过滤，交易质量是否稳定好于「当根就进」**。

## 目标

对 8 条规则（臂）各自回答：相对现行「J<13 当根收盘进」，Δmargin 是否两窗为正、近年逐年稳定、且超出「同等比例随机等待 / 随机放弃」的选择效应。

## 结论

**❌ 判毕 falsified（L2，2026-12-13，`r52_v1`）。**

- **机械判决**：8 臂 C1 全过、C2 全不过，全部 falsified；0 candidate，不进入判定段。每臂 C4 均实跑 200 条整簇随机臂。
- **实质读数**：W1~W4 两窗 Δmargin 及 95% 区间全部为负，等待更差；F2 / F3 仅 B 窗为正、A 窗为负。
  F3 虽过 C3 与 C4，合并 Δ=+0.60pp，但 A 窗 −0.39pp（区间跨 0），不能越过双窗 C2。50bp 成本副读数 16 个臂×窗均未翻号。
- **不能读成什么**：①小样本批语复盘与挖掘段重合，不能叠加成独立证据；②F3 的 B 窗改善不等于全样本可用；
  ③本单元只否决写死的 20 根等待与四类过滤口径，不证明其他入场机制必然无效；④不改 live。

| 臂 | A：Δmargin［95% 区间］/ 参与率 | B：Δmargin［95% 区间］/ 参与率 | 结局 |
|---|---|---|---|
| W1 等绿柱缩短 | −2.44pp［−3.07，−1.79］/ 96.4% | −4.17pp［−4.44，−3.90］/ 95.7% | ❌ falsified |
| W2 等底分型 | −1.75pp［−2.45，−1.20］/ 99.9% | −2.59pp［−2.82，−2.40］/ 99.9% | ❌ falsified |
| W3 等双线回 0 轴附近 | −2.64pp［−3.64，−1.80］/ 67.5% | −8.56pp［−9.16，−8.01］/ 63.7% | ❌ falsified |
| W4 等企稳 | −2.68pp［−3.29，−2.07］/ 99.8% | −4.50pp［−4.80，−4.20］/ 99.3% | ❌ falsified |
| F1 过滤放量下跌 | −1.09pp［−1.77，−0.56］/ 75.3% | −1.74pp［−2.04，−1.46］/ 68.9% | ❌ falsified |
| F2 过滤绿柱增大 | −0.29pp［−1.17，+0.50］/ 26.9% | +0.43pp［−0.06，+0.93］/ 29.9% | ❌ falsified |
| F3 过滤刚死叉 | −0.39pp［−1.02，+0.19］/ 62.1% | +0.93pp［+0.73，+1.13］/ 71.0% | ❌ falsified |
| F4 过滤双线离 0 轴远 | −1.92pp［−2.83，−0.94］/ 41.4% | −5.88pp［−6.49，−5.26］/ 38.7% | ❌ falsified |

---

## 证据与过程

### 实验单元（写死）

- **信号集**：B1 现行交易集同口径——日 J<13 ∧ 0AMV 做多（`exit_campaign.warm_v0_signals` 的 j_low 信号），collect_all（每个信号日一笔）。
- **窗口**：只读挖掘 A（2000~2016）、挖掘 B（2022~2026-09-04）；`load_window.mining_violation` 校验；段末隔离带 `clip_entries`；
  前向窗（等待 20 根 + 持有）越过段末的信号整笔剔除（两臂同剔，保配对）。判定段 / holdout 不读。
- **出场**：`plan_rules_replay.LIVE_PARAMS`（与 R47 参照格同），成本 25bp；所有臂同一出场。
- **参照臂 B0**：信号日收盘进场。
- **等待臂 W1~W4**：从信号日次根起 20 根内找首个满足条件的 bar（`remark_rules.WAIT_COND` 的 `w_green_shrink` / `w_fractal` /
  `w_zero` / `w_stable`，判定只读 ≤ 当根），在该 bar 收盘进场；20 根内未出现 ⇒ **放弃**（不交易）。
- **过滤臂 F1~F4**：信号日当根满足风险状态（`remark_rules.STATE_CHECK` 的 `s_vol_down` / `s_green_grow` / `s_dead_cross` /
  `s_far_zero`）⇒ 放弃，否则同 B0 当根进场。
- 0 轴远近按 owner 2026-11-13 指正口径：相对 MACD 120 根摆幅 20%（与价格无关）。

### 读数口径（写死）

- 主量：**margin**（胜率 − 盈亏平衡胜率，`criteria_kit._weighted_margin` 同口径），逐窗计；臂 − B0 的 Δmargin 用
  `criteria_kit.margin_delta_bounds`（按信号簇配对 bootstrap，n_boot=400，簇 = `cluster_ids` max_gap=5）。
- 描述：参与率（臂交易数 / B0 交易数）、等待天数分布、放弃样本在 B0 下的收益（放弃是否躲开亏损）、期望、≥+20% 笔数。

### 功效（跑数前回填）

估：挖掘段 B1 信号 A 段约数万、B 段约数万笔（以 R47 参照格交易数为准，跑数前从生产机 / 快照回填实际簇数）。
等待臂参与率由 141 条复盘估（W1 100%、W2 100%、W3 0%~20%、W4 100%，估）——W3 参与率极低时 C1 可能不过 ⇒ untested。

### 判据（跑数前写死；v0.501 质量门口径）

- **C1 样本**：两窗各自，臂的已实现交易所属信号簇数 ≥ 30（`criteria_kit.MIN_CLUSTERS`）；不过 ⇒ untested。
- **C2 方向**：两窗各自 Δmargin 的 95% 下界 > 0。
- **C3 近年稳定**：挖掘 B 的 2022~2025 逐年 Δmargin 用 `criteria_kit.yearly_stability(null=0)`（可判年同向 ≥ 3/4、任何一年 95% 上界 < 0 即不过）；
  不过 ⇒ 结局最高 provisional。
- **C4 选择效应**：随机臂 N=200（过门臂数，重抽上限 10×N），每臂对同一信号集做与该臂**同参与率**的随机放弃，
  等待臂另按该臂实际等待天数分布随机延后进场；池 = 随机臂 Δmargin（两窗合并口径），候选 Δmargin > 多重比较阈值
  `criteria_kit.batch_threshold(pool, m=8)`（8 臂同批）。
- **结局**：`criteria_kit.verdict_four_state`；C1~C4 全过 = candidate ⇒ 入第二批判定段只读一次；判定段过线后才谈 live
  （改 live 进场时点是语义变更，另行拍板）。

### 写死的风险注记（判读时逐条核对）

1. 等待臂的进场价与 B0 不同，止损 / 止盈基准随之移动——Δmargin 同时含「更好的进场价」和「不同的出场路径」，只报合成效应。
2. 141 条复盘是本单元的灵感来源，属于已看过的数据；那 141 个信号若落在挖掘段，本单元读数会部分重合（描述性，不另剔除），
   判读时不得把复盘结论当作独立证据叠加。
3. 等待 20 根是 owner 批语复盘时写死的窗口，本单元不搜索窗口长度（搜索即另立单元）。

### 定稿修订（v0.536，实现时，跑数前；判据实质不放松）

- 每个信号一次性预算延后 0~20 根进场的交易结果（同一出场、同一截断），所有臂与 C4 随机臂只查表——随机臂的延后天数从该臂实际等待天数分布抽，不回退到 0。
- C4 池值 = 两窗合并 Δmargin 点估计（`criteria_kit._weighted_margin` 同口径）；C4_MIN_POOL = 50（池未满 ⇒ provisional）。

### 定稿修订二（v0.545，review 发现实现与预注册不符，跑数前修正；判据实质不放松）

- **C4 按簇抽样**：原实现逐笔独立抽放弃 / 延后，丢了簇结构（同股相邻信号不同签），低估随机波动、C4 门槛失真。
  改为 `criteria_kit.cluster_draw` 整簇抽签——每簇从该臂逐信号延后分布（含放弃）抽一个签，同簇同签；参与率与等待天数分布同该臂。
- **C4 过门与凑满**：原实现直接循环 N 次。改为 `criteria_kit.assemble_c4_pool`：过门 = 随机臂两窗各自已实现簇数 ≥ 30（同 C1），
  过门臂凑满 200、上限 10×200；报 evaluated 与过门率。
- **段末同剔**：原实现只让等待臂丢交易、B0 保留。改为信号的任一延后档（0~20 根）越过段末 / 隔离带或段末未平 ⇒ 整笔剔除、所有臂同剔；报 `n_edge_dropped`。
- **合入清单补齐**：逐股加载前 `check_reach`；成本副读数（`cost_sensitivity.shift_cost`，主 25bp / 副 50bp，报 Δ 是否翻号，副读数不入判据）；
  功效 `power_mde`（k=2.8、配对 ρ=0.75、deff 1 / 1.5 / 2）按每窗 B0 实际交易数与胜率出 Δmargin MDE，随结果落盘，**判读前先看 MDE**。

### 抽样摸底（2026-11-17，开发机快照 200 票，tag `r52_smoke200`；**描述性，不入批、不改判据**）

信号 A 6,979 / B 14,732；B0 margin A +0.091 / B +0.054。8 臂两窗 Δmargin 点估计均 ≤ +0.03，W1~W4 两窗皆为负（等待后进场反而更差，A −0.02~−0.04、B −0.01~−0.05），
只有 F2（过滤绿柱增大）两窗为正但区间跨 0。正式读数以生产机全量为准。
🔄 该摸底的 C4 列按旧实现（逐笔独立随机、未凑满）算出，已失效，勿引用（v0.545 修订二）；Δmargin 点估计不受影响，但未做段末同剔。

### 工程落点（✅ v0.536）

工具 `research/remark_entry_study.py`：逐票进程并行（`--warm-procs`）、j_low gate 同口径信号、`simulate_b1_trade` 重放、
`remark_rules` 条件、`criteria_kit` 判据件；零假设校准两连测 + 回归哨兵；`result_digest` 登记。

### 回填区（跑数摘要）

<!-- digest:results/R52/r52_v1.json -->
**跑数摘要** `r52_v1`（kind=r52，产物 `_remark_entry__r52_v1.json` sha256 `c57b06935baae448`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `arms.F1.C1` | true |
| `arms.F1.C2` | false |
| `arms.F1.C3` | false |
| `arms.F1.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_fail", "threshold": 0.0035371743868621297} |
| `arms.F1.merged_delta` | -0.015844126432544403 |
| `arms.F1.verdict` | "falsified" |
| `arms.F1.windows` | {"mining_a": {"delta": -0.010881155828708078, "hi": -0.005592968706113572, "lo": -0.017723974617687478, "margin": 0.05576744801153549, "margin_b0": 0.06664860384024357, "mean_ret": 0.869, "n_clusters": 57781, "n_trades": 140494, "p_big": 0.0573, "participation": 0.7527}, "mining_b": {"delta": -0.017418814543366246, "hi": -0.014622858080376767, "lo": -0.020439151389065314, "margin": 0.08501795942264834, "margin_b0": 0.10243677396601458, "mean_ret": 1.227, "n_clusters": 78901, "n_trades": 248397, "p_big": 0.0609, "participation": 0.6888}} |
| `arms.F1.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.027921916975022137, "judged": true, "lo": -0.039790858889986555, "n_clusters": 17010, "point": -0.03380976256138152, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.00874513011052446, "judged": true, "lo": -0.0218902150293427, "n_clusters": 26711, "point": -0.01475601167525703, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": 0.008287510571683402, "judged": true, "lo": -0.003412188253303348, "n_clusters": 19431, "point": 0.002630860075525321, "same_direction": true, "significantly_reversed": false}, "2025": {"hi": -0.06735314781793017, "judged": true, "lo": -0.08605290192407455, "n_clusters": 8115, "point": -0.07568153368390629, "same_direction": false, "significantly_reversed": true}}} |
| `arms.F2.C1` | true |
| `arms.F2.C2` | false |
| `arms.F2.C3` | false |
| `arms.F2.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_fail", "threshold": 0.011893630338723593} |
| `arms.F2.merged_delta` | 0.00255171473459026 |
| `arms.F2.verdict` | "falsified" |
| `arms.F2.windows` | {"mining_a": {"delta": -0.0028511973576216265, "hi": 0.005043930357373828, "lo": -0.011666568137136978, "margin": 0.06379740648262194, "margin_b0": 0.06664860384024357, "mean_ret": 1.03, "n_clusters": 33148, "n_trades": 50135, "p_big": 0.0615, "participation": 0.2686}, "mining_b": {"delta": 0.004252144956144732, "hi": 0.009301392415942692, "lo": -0.0005590742246237538, "margin": 0.10668891892215931, "margin_b0": 0.10243677396601458, "mean_ret": 1.591, "n_clusters": 57016, "n_trades": 107913, "p_big": 0.0667, "participation": 0.2992}} |
| `arms.F2.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2023, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": 0.026468306955324126, "judged": true, "lo": 0.008018587845017352, "n_clusters": 12286, "point": 0.01691804745896852, "same_direction": true, "significantly_reversed": false}, "2023": {"hi": -0.00635665248344597, "judged": true, "lo": -0.024049540620584016, "n_clusters": 20116, "point": -0.01498898030660778, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": 0.006348481215099926, "judged": true, "lo": -0.01020277305242684, "n_clusters": 14949, "point": -0.0011791040017120613, "same_direction": false, "significantly_reversed": false}, "2025": {"hi": -0.04611443262838358, "judged": true, "lo": -0.09033977421914242, "n_clusters": 3865, "point": -0.06805910271326265, "same_direction": false, "significantly_reversed": true}}} |
| `arms.F3.C1` | true |
| `arms.F3.C2` | false |
| `arms.F3.C3` | true |
| `arms.F3.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_pass", "threshold": 0.005793011119511582} |
| `arms.F3.merged_delta` | 0.006038140052670449 |
| `arms.F3.verdict` | "falsified" |
| `arms.F3.windows` | {"mining_a": {"delta": -0.00394419010444802, "hi": 0.00190465900718229, "lo": -0.01021465979751781, "margin": 0.06270441373579555, "margin_b0": 0.06664860384024357, "mean_ret": 1.025, "n_clusters": 52784, "n_trades": 115965, "p_big": 0.0591, "participation": 0.6213}, "mining_b": {"delta": 0.009258650883472386, "hi": 0.011340956025620328, "lo": 0.007283198609152532, "margin": 0.11169542484948697, "margin_b0": 0.10243677396601458, "mean_ret": 1.729, "n_clusters": 86251, "n_trades": 255944, "p_big": 0.0707, "participation": 0.7097}} |
| `arms.F3.yearly_b` | {"agree": 4, "evidence": "judged", "judged": 4, "ok": true, "reversed_years": [], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": 0.020778442434151567, "judged": true, "lo": 0.011941419665202766, "n_clusters": 18343, "point": 0.016136240827632875, "same_direction": true, "significantly_reversed": false}, "2023": {"hi": 0.008162451977048249, "judged": true, "lo": 0.001825753444442739, "n_clusters": 29748, "point": 0.004631158015751369, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": 0.015128226665433848, "judged": true, "lo": 0.008173876643383647, "n_clusters": 21608, "point": 0.011485955783392954, "same_direction": true, "significantly_reversed": false}, "2025": {"hi": 0.043608927661118436, "judged": true, "lo": 0.02761470090193429, "n_clusters": 9346, "point": 0.03523592191245545, "same_direction": true, "significantly_reversed": false}}} |
| `arms.F4.C1` | true |
| `arms.F4.C2` | false |
| `arms.F4.C3` | false |
| `arms.F4.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_fail", "threshold": 0.00813389866179004} |
| `arms.F4.merged_delta` | -0.04470301500428592 |
| `arms.F4.verdict` | "falsified" |
| `arms.F4.windows` | {"mining_a": {"delta": -0.01919957484980045, "hi": -0.009402064805076972, "lo": -0.02829051286980166, "margin": 0.04744902899044312, "margin_b0": 0.06664860384024357, "mean_ret": 0.716, "n_clusters": 32781, "n_trades": 77329, "p_big": 0.0519, "participation": 0.4143}, "mining_b": {"delta": -0.058846747659675014, "hi": -0.05257337423971783, "lo": -0.06485192689833062, "margin": 0.04359002630633957, "margin_b0": 0.10243677396601458, "mean_ret": 0.583, "n_clusters": 48618, "n_trades": 139543, "p_big": 0.0483, "participation": 0.3869}} |
| `arms.F4.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.05646740931332888, "judged": true, "lo": -0.07416759693930552, "n_clusters": 11371, "point": -0.06491633102294225, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.04610000095197857, "judged": true, "lo": -0.06616252033376313, "n_clusters": 18488, "point": -0.05533363476448072, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.009134552315401664, "judged": true, "lo": -0.03465159456986836, "n_clusters": 8892, "point": -0.02222625452605298, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.01985459962416305, "judged": true, "lo": -0.052647193209894, "n_clusters": 5374, "point": -0.036358040556420945, "same_direction": false, "significantly_reversed": true}}} |
| `arms.W1.C1` | true |
| `arms.W1.C2` | false |
| `arms.W1.C3` | false |
| `arms.W1.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_fail", "threshold": -0.02759868205963162} |
| `arms.W1.merged_delta` | -0.035760425205724256 |
| `arms.W1.verdict` | "falsified" |
| `arms.W1.windows` | {"mining_a": {"delta": -0.02438234904562986, "hi": -0.017895172392754965, "lo": -0.03072754702046496, "margin": 0.04226625479461371, "margin_b0": 0.06664860384024357, "mean_ret": 0.695, "n_clusters": 66214, "n_trades": 179869, "p_big": 0.0577, "participation": 0.9637}, "mining_b": {"delta": -0.04170728865396944, "hi": -0.03899954579291744, "lo": -0.04438494437904845, "margin": 0.06072948531204514, "margin_b0": 0.10243677396601458, "mean_ret": 0.902, "n_clusters": 94881, "n_trades": 345227, "p_big": 0.0603, "participation": 0.9573}} |
| `arms.W1.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.0370531134830886, "judged": true, "lo": -0.049609931738692596, "n_clusters": 19692, "point": -0.043608978362516315, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.003383876989869927, "judged": true, "lo": -0.013302755861001915, "n_clusters": 33088, "point": -0.008265372243495772, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.039943337245945405, "judged": true, "lo": -0.04915363996073964, "n_clusters": 23471, "point": -0.04447740015996432, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.04869401287055138, "judged": true, "lo": -0.06871968534517225, "n_clusters": 10573, "point": -0.05876320242003069, "same_direction": false, "significantly_reversed": true}}} |
| `arms.W2.C1` | true |
| `arms.W2.C2` | false |
| `arms.W2.C3` | false |
| `arms.W2.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_pass", "threshold": -0.028467466719344803} |
| `arms.W2.merged_delta` | -0.023087268285966578 |
| `arms.W2.verdict` | "falsified" |
| `arms.W2.windows` | {"mining_a": {"delta": -0.01754337448517429, "hi": -0.012011697610571732, "lo": -0.02450632467821463, "margin": 0.04910522935506928, "margin_b0": 0.06664860384024357, "mean_ret": 0.794, "n_clusters": 69866, "n_trades": 186521, "p_big": 0.0565, "participation": 0.9993}, "mining_b": {"delta": -0.025875688785422013, "hi": -0.024007144254574914, "lo": -0.028193889147270255, "margin": 0.07656108518059257, "margin_b0": 0.10243677396601458, "mean_ret": 1.14, "n_clusters": 101314, "n_trades": 360171, "p_big": 0.0629, "participation": 0.9987}} |
| `arms.W2.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.019182112221559196, "judged": true, "lo": -0.030361215709194624, "n_clusters": 21278, "point": -0.02457749884292898, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.002444829445234978, "judged": true, "lo": -0.011444010183378966, "n_clusters": 34156, "point": -0.006735198232207362, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.01939948098019718, "judged": true, "lo": -0.02633887501081673, "n_clusters": 25627, "point": -0.02277130395951099, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.05473044924540999, "judged": true, "lo": -0.07084529271594026, "n_clusters": 11339, "point": -0.06294815023659223, "same_direction": false, "significantly_reversed": true}}} |
| `arms.W3.C1` | true |
| `arms.W3.C2` | false |
| `arms.W3.C3` | false |
| `arms.W3.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_fail", "threshold": -0.029439559816893446} |
| `arms.W3.merged_delta` | -0.0640053643458886 |
| `arms.W3.verdict` | "falsified" |
| `arms.W3.windows` | {"mining_a": {"delta": -0.02636234287278122, "hi": -0.017980246099453177, "lo": -0.03641216313438568, "margin": 0.04028626096746235, "margin_b0": 0.06664860384024357, "mean_ret": 0.612, "n_clusters": 47829, "n_trades": 126030, "p_big": 0.0503, "participation": 0.6752}, "mining_b": {"delta": -0.08559212906536856, "hi": -0.08009759358600262, "lo": -0.09158998962318993, "margin": 0.016844644900646022, "margin_b0": 0.10243677396601458, "mean_ret": 0.228, "n_clusters": 69868, "n_trades": 229877, "p_big": 0.0453, "participation": 0.6374}} |
| `arms.W3.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.07546822384659958, "judged": true, "lo": -0.09883510313868454, "n_clusters": 16017, "point": -0.08717260230038026, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.022968553520096573, "judged": true, "lo": -0.045405923537625105, "n_clusters": 24524, "point": -0.034066847290294466, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.06179803920907379, "judged": true, "lo": -0.08698334172449947, "n_clusters": 14343, "point": -0.07401595439467223, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.11975217297743422, "judged": true, "lo": -0.15259724687695422, "n_clusters": 8475, "point": -0.13590063825754767, "same_direction": false, "significantly_reversed": true}}} |
| `arms.W4.C1` | true |
| `arms.W4.C2` | false |
| `arms.W4.C3` | false |
| `arms.W4.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 8, "pool_n": 200, "state": "confirmed_fail", "threshold": -0.038039326800332396} |
| `arms.W4.merged_delta` | -0.038647713227293545 |
| `arms.W4.verdict` | "falsified" |
| `arms.W4.windows` | {"mining_a": {"delta": -0.026767569138092917, "hi": -0.020712855614394607, "lo": -0.03291567820873697, "margin": 0.03988103470215065, "margin_b0": 0.06664860384024357, "mean_ret": 0.644, "n_clusters": 69779, "n_trades": 186203, "p_big": 0.0565, "participation": 0.9976}, "mining_b": {"delta": -0.04495775906866789, "hi": -0.04195192847679555, "lo": -0.04799912236141698, "margin": 0.05747901489734669, "margin_b0": 0.10243677396601458, "mean_ret": 0.85, "n_clusters": 101238, "n_trades": 358102, "p_big": 0.0593, "participation": 0.993}} |
| `arms.W4.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.032615296955410024, "judged": true, "lo": -0.04986978481638042, "n_clusters": 21279, "point": -0.040586026383002516, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.014980168463299626, "judged": true, "lo": -0.02793355754488815, "n_clusters": 34100, "point": -0.021265366406552744, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.036931726966170524, "judged": true, "lo": -0.046690307433237065, "n_clusters": 25618, "point": -0.042211579739204474, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.11572214170131362, "judged": true, "lo": -0.13661716604361704, "n_clusters": 11340, "point": -0.12573486122387872, "same_direction": false, "significantly_reversed": true}}} |
| `cost_sensitivity` | {"base_bps": 25.0, "deltas": {"F1_vs_B0_mining_a": {"base": -0.01088, "flip": false, "side": -0.01127}, "F1_vs_B0_mining_b": {"base": -0.01742, "flip": false, "side": -0.01822}, "F2_vs_B0_mining_a": {"base": -0.00285, "flip": false, "side": -0.00278}, "F2_vs_B0_mining_b": {"base": 0.00425, "flip": false, "side": 0.00363}, "F3_vs_B0_mining_a": {"base": -0.00394, "flip": false, "side": -0.00353}, "F3_vs_B0_mining_b": {"base": 0.00926, "flip": false, "side": 0.0095}, "F4_vs_B0_mining_a": {"base": -0.0192, "flip": false, "side": -0.01992}, "F4_vs_B0_mining_b": {"base": -0.05885, "flip": false, "side": -0.06016}, "W1_vs_B0_mining_a": {"base": -0.02438, "flip": false, "side": -0.02379}, "W1_vs_B0_mining_b": {"base": -0.04171, "flip": false, "side": -0.04163}, "W2_vs_B0_mining_a": {"base": -0.01754, "flip": false, "side": -0.01729}, "W2_vs_B0_mining_b": {"base": -0.02588, "flip": false, "side": -0.02613}, "W3_vs_B0_mining_a": {"base": -0.02636, "flip": false, "side": -0.02688}, "W3_vs_B0_mining_b": {"base": -0.08559, "flip": false, "side": -0.08614}, "W4_vs_B0_mining_a": {"base": -0.02677, "flip": false, "side": -0.02641}, "W4_vs_B0_mining_b": {"base": -0.04496, "flip": false, "side": -0.04497}}, "side_bps": 50.0} |
| `criteria_version` | "v0.545" |
| `n_edge_dropped` | {"mining_a": 12403, "mining_b": 42312} |
| `n_signals` | {"mining_a": 186644, "mining_b": 360635} |
| `power` | {"mining_a": {"mde_pp": {"1.0": 0.23, "1.5": 0.28, "2.0": 0.32}, "n_b0": 186644, "wr_b0": 0.4449}, "mining_b": {"mde_pp": {"1.0": 0.16, "1.5": 0.2, "2.0": 0.23}, "n_b0": 360635, "wr_b0": 0.4594}} |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\remark_entry_study.py --warm-procs 4 --tag r52_v1" |
| `provenance.data_last_date` | "2026-05-08" |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "6ecf24eec9" |
| `provenance.n_codes` | 5589 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "458268848aa9aeb3" |
| `verdicts` | {"F1": "falsified", "F2": "falsified", "F3": "falsified", "F4": "falsified", "W1": "falsified", "W2": "falsified", "W3": "falsified", "W4": "falsified"} |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
<!-- /digest -->
