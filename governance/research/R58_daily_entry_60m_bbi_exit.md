# R58 · B1 日线入场 + 60 分钟 BBI 出场（判毕）

> **家族**：交易管理 × 出场（B1 信号与入场钉死现行：信号日收盘全仓买；只改出场，改看 60 分钟 BBI）　|
> **证据等级**：L2（双挖掘窗 + 簇配对 bootstrap + 同持有长度整簇随机卖点 200 臂；判定段未读）　|
> **状态**：❌ **判毕 falsified（2026-12-17，`r58_v1`）**——N 的 C1 过、C2 / C3 不过；不进入判定段、不改 live；工具 v0.694 + v0.695 边界修复；TODO #147 闭环　|
> **依赖**：上游：R55（`r55_v1` 判否；描述读数：被放弃的信号在现行规则下平均 A −1.22% / B −1.63%，但右侧确认后再买平均让出约 3pp ⇒ owner 2026-12-17「入场点看日线，出场点看 60 分钟 BBI」）｜R41（止损锚定低点太近，判否）｜R47（保本 / 移动止损，判否）｜R57（出场放宽 A 正 B 负，判否）｜60 分钟定义 = R55 图集 8/8 校准的「上穿站稳」「受压」｜数据 = R55 的 60 分钟缓存 `m60_v1`
> 索引与主图见 [`README.md`](README.md)。

## 主题

R55 的 60 分钟确认能挑出偏好的信号（被它放弃的信号在现行规则下平均亏 1%~2%），但等确认再买，平均让出约 3 个百分点。
owner 2026-12-17 改成：**照现行在信号日收盘买，用 60 分钟 BBI 决定什么时候卖**——买入后站不稳 60 分钟 BBI 就卖；站稳之后，跌破 60 分钟 BBI 2 次就卖。
本单元把这套出场机械化，与现行出场在同一批信号、同一个买点上对比。

## 目标

1. 主问题：同一批 B1 信号、同一个买点，60 分钟 BBI 出场（N）的每笔收益是否稳定好于现行出场（两窗为正、近年逐年稳定、超出同持有长度随机卖出的选择效应）。
2. 拆解：规则 1（站不稳就卖）单独贡献多少——只加规则 1、站稳后交回现行出场的拆解臂 D1。
3. 描述：两条规则各自触发的比例、规则 1 卖出的信号在现行出场下的结果（是否躲开了亏损）、持有根数、大单（≥+20%）与大亏（≤−10%）比例、按下一根开盘成交的副读数。

## 结论

**❌ 判毕 falsified（L2，2026-12-17，`r58_v1`）。** N 在两窗都显著差于现行，不进入判定段、不改 live。

| 窗口 | 信号数 | N / B0 每信号收益均值 | N−B0［簇 95%］ |
|---|---:|---:|---:|
| 挖掘 A（2000~2016） | 195,324 | +0.1174% / +1.1299% | −1.0125pp［−1.1285，−0.9147］ |
| 挖掘 B（2022~2024） | 279,013 | +0.4275% / +1.3424% | −0.9148pp［−0.9994，−0.8228］ |

- **机械判决**：C1 过，C2 / C3 不过；2022 / 2024 显著反向，2023 为正。C4 虽 confirmed_pass（N 合并 Δ=−0.9550pp > 随机判定线 −1.2637pp，200/200 臂），但只说明随机卖更差，不能把负收益晋级。
- **规则 1 是主要负贡献之一**：阻力离场约占七成；这些信号卖出时平均已亏 A 0.9331% / B 0.9084%，而持有到现行出场的均值仅 A −0.0077% / B +0.0652%。只加规则 1 的 D1 同样双窗为负（A −0.6405pp、B −0.6922pp）。S1 / S2 也都为负，不得从描述臂另挑。
- **持有与执行**：N 平均只持有 A 7.51 / B 6.90 根 60 分钟线，站稳比例 29.4% / 28.1%；下一根开盘副读数 Δ=A −1.0226pp / B −0.9094pp，与主读数同样显著为负。两边同为一次全仓往返，50bp 平移不改变差值。
- **功效与边界**：MDE 约 A 0.158pp / B 0.133pp，负向效应远大于功效门。B 段沿用缓存止于 2024-12-31，判定段未读。
- **审计注记**：运行于 v0.695 未提交修复上，`git_dirty=true`，代码冻结 `394f41e3b3e52323`；301661 / 688827 / 688845 权息回退告警保留，未事后删样。
- **不能读成什么**：只否决本次写死的「受压即卖 + 站稳后连续两根跌破」组合，不证明任何 60 分钟出场都无效。

---

## 证据与过程

### 实验单元（写死，与 R52 / R55 同信号集）

- 信号：日 J<13 ∧ 0AMV 做多（j_low 信号，collect_all，每个信号日一笔）；入场 = 信号日收盘全仓买，成本每笔往返 25bp（50bp 副读数）。
- 参照 B0：`plan_rules_replay.LIVE_PARAMS`（收盘 −10% 止损、站上 BBI 后日线连续 2 日跌破清仓、双中大阳分批）。
- 60 分钟线：R55 的缓存 `m60_v1`（未复权，读取时按同日日线因子复权；BBI 在整段 60 分钟序列上连续算）。
- 窗口：挖掘 A 2000-01-01~2016-12-31；挖掘 B 2022-01-01~2024-12-31（`m60_v1` 拼接比对未过，B 止于 2024，沿用、不重建）。只收沪深个股。判定段只在本单元出 candidate 后走 `judgment_batch` 读一次。
- 剔除同 R55（所有臂同剔、计数入产物）：没有 60 分钟线、信号日前不足 80 根、路径缺日、走到段末未平。

### 规则定义（owner 2026-12-17 口径；coder 拟的解读标「拟」）

| 环节 | owner 口径 | 解读 / 参数 |
|---|---|---|
| 入场 | 入场点看日线 | 信号日收盘全仓买（同 B0） |
| 观察 | — | 信号日次日第 1 根 60 分钟线起逐根看（T+1：最早次日卖） |
| 站稳 | — | 同 R55：上一根收盘 ≤ BBI、本根收盘 > BBI（上穿），且下一根收盘 ≥ BBI ⇒ 站稳（R55 图集 8/8 已校准） |
| 规则 1 | 买入之后无法站稳 BBI 则卖掉；Q1 owner 2026-12-17：买入后如果 60 分钟 BBI 成为阻力位就卖 | 站稳前出现 **1 次**受压 ⇒ 确认受压的那根收盘卖。受压 = 最高 ≥ BBI × 0.99、收盘 < BBI，且下一根收盘更低；或上穿后下一根收盘跌回 BBI 下方（同 R55 定义，每根最多记一次）。不设 10 天超时（owner 未要求，−10% 止损兜底）。买入时已在 BBI 上方的，规则不变：先跌到 BBI 下方、再受阻才算阻力 |
| 规则 2 | 上穿 BBI 之后如果 2 次跌破 60 分钟 BBI 则卖；Q2 owner「a」 | 站稳之后，连续 2 根 60 分钟收盘 < BBI ⇒ 第 2 根收盘卖（同日线「BBI 两日跌破」的计法） |
| 其余出场 | Q3 owner「a」 | 保留 −10% 止损（60 分钟收盘 ≤ 买入价 × 0.9 ⇒ 卖）；去掉日线 BBI 两日跌破与双中大阳分批，其余全部交给 60 分钟规则 |
| 卖后 | — | 不再买回（本单元只比出场） |

成交价：触发那根 60 分钟收盘（主读数，偏乐观）；副读数用下一根开盘。

### 待定解读的定稿（2026-12-17）

- 🔄 Q1 草案两档「(a) 受压 2 次或 10 天没站稳 / (b) 上穿后第一次跌回就卖」都没被选：owner 改为「60 分钟 BBI 成为阻力位就卖」⇒ 受压 1 次即卖（两种受压形态都算，含 (b) 的情形），不设超时；「收盘跌破信号日最低价就卖」不加。原 (a)「受压 2 次」留作描述臂 S1。
- Q2 = (a) 连续 2 根；(b) 累计 2 次留作描述臂 S2。
- Q3 = (a) 保留 −10% 止损，去掉日线 BBI 两日跌破与双中大阳分批。
- 买入价 = 信号日日线收盘（前复权，与 B0 同一个价）；60 分钟价按同日日线因子换算到同一基准。

### 臂（2026-12-17 定稿）

- **B0 现行**：见上。
- **N 主臂（唯一候选，m=1）**：规则 1（受压 1 次）+ 规则 2（连续 2 根）+ −10% 止损。
- **S1 / S2（只描述）**：S1 = 受压累计 2 次才卖；S2 = 站稳后累计跌破 2 次（中间站回也算）才卖；其余同 N。
- **D1 拆解臂（只描述）**：现行出场 + 规则 1：站稳前一旦受压就卖，站稳后或现行出场先触发则按现行（D1 的止损归现行出场）。同一天两者都触发按规则 1；规则 1 卖出前现行已分批止盈的那一半照现行结算。N − D1 ≈ 规则 2 + 60 分钟止损替换现行出场的贡献。
- N 不过时不得改从描述臂里挑。

### 读数口径（2026-12-17 定稿）

- 主量：每个信号的收益率（%，全仓 1 份，扣成本），N − B0 逐信号配对均值差，簇 bootstrap 95% 区间（`criteria_kit.paired_mean_bounds`，簇 = `criteria_kit.cluster_ids`）。所有信号都买，不存在放弃记 0。
- 副量：margin（`criteria_kit` 口径）；50bp 成本；下一根开盘成交。
- 描述（N）：规则 1 / 规则 2 / 止损的离场占比；规则 1 卖出的信号在 B0 与 N 下的平均收益；持有根数（均值、中位、超过 240 根的比例）；站稳比例；买入时已在 BBI 上方的比例；D1 由规则 1 提前卖的比例；大单（≥+20%）、大亏（≤−10%）比例。

### 判据（2026-12-17 定稿，`CRITERIA_VERSION = v0.694`）

- **C1**：两窗各自簇数 ≥30（`criteria_kit.MIN_CLUSTERS`）；不过 ⇒ untested。
- **C2**：两窗各自 mean(N − B0) 的簇 bootstrap 95% 下界 >0。
- **C3**：挖掘 B 2022~2024 逐年稳定（`criteria_kit.yearly_stability`，零线 0）。
- **C4**：随机卖点 200 臂（`assemble_c4_pool`，上限 10×）：每簇从 N 的逐信号「持有根数」里整簇抽一个签（`criteria_kit.cluster_draw`），同一买点持有到第 h 根收盘卖（60 分钟收盘先触到 −10% 止损则按止损那根）；
  随机表最长 240 根（= 段末 90 天隔离带约 60 个交易日），N 持有更久的签截断到 240 根（比例写进产物）；路径遇缺日之后按缺日前最后一根收盘计；
  过门 = 两窗簇各 ≥30；池值 = 两窗合并 mean(随机臂 − B0)；判定线 `batch_threshold(pool, m=1)`，N 两窗合并 Δ 高于判定线 ⇒ confirmed_pass。检验的是「按 60 分钟 BBI 卖」是否好于「持有同样长短、随便哪根卖」。
- 四态 `criteria_kit.verdict_four_state`；candidate 才进判定段；不过不改 live。

### 功效（跑数前估）

- 信号集同 R55：`r55_v1` 剔除后 A 175,276 / B 261,840（估，R58 剔除口径相同，数量接近）。R55 主量的簇 bootstrap 标准误 A 0.071pp / B 0.040pp、MDE（2.8 × se）A 0.20pp / B 0.11pp；R58 所有信号都参与，标准误估计同量级。样本不是瓶颈。

### 写死的风险注记

1. 先验偏负：R41、R47 判否；R55 被放弃信号的「躲开亏损」是相对持有到现行出场而言，提前卖掉要先吃掉卖出前已经发生的那段下跌，净效果未知。
2. R57 显示出场宽窄的效果在 A / B 方向相反；本单元如果只在一窗为正，不能按「近年更重要」单窗晋级。
3. 按 60 分钟收盘成交偏乐观（盘中执行），副读数用下一根开盘；R55 里两种成交只差 ≤0.06pp，仍照报。
4. 北交所、2025 年以后的数据不在本单元；幸存者偏差同 R14。

### 工程落点（✅ v0.694）

- `research/daily_entry_60m_exit_study.py`：复用 `right_side_60m_study.prepare`（复权映射与缺日）、`seg_ranges`（B 段末取缓存 manifest）；出场引擎 `exit_60m`、随机卖点表 `random_path`；缓存沿用 `m60_v1`（源码摘要不变，不用重建）。命令见 runbook「R58」。
- 跑前 review（v0.695）：下一根开盘副读数在下一根缺日 / 交易日不连续时同样抛 `_Gap`；只影响副读数，主读数与判据不变。

### 回填区（跑数摘要）

<!-- digest:results/R58/r58_v1.json -->
**跑数摘要** `r58_v1`（kind=r58，产物 `_daily_entry_60m__r58_v1.json` sha256 `2cf6bff8019a5c61`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `arms.D1.C1` | true |
| `arms.D1.C2` | false |
| `arms.D1.C3` | false |
| `arms.D1.merged_delta` | -0.6708748186230508 |
| `arms.D1.role` | "descriptive" |
| `arms.D1.windows` | {"mining_a": {"delta": -0.6404825821924524, "hi": -0.5676547166880679, "lo": -0.73387302169163, "margin": 0.05930614041599663, "margin_b0": 0.07208341020007686, "margin_delta": -0.012777269784080225, "margin_hi": -0.007331412987219085, "margin_lo": -0.018479446886423192, "mean": 0.4894, "mean_b0": 1.1299, "n_clusters": 71486, "n_signals": 195324, "p_big": 0.0247, "p_bigloss": 0.0361, "se": 0.044781704585051464}, "mining_b": {"delta": -0.6921510071467761, "hi": -0.6175231134612288, "lo": -0.7669057084477489, "margin": 0.08052283034337426, "margin_b0": 0.08687867992598769, "margin_delta": -0.0063558495826134265, "margin_hi": -0.002381882900425436, "margin_lo": -0.009997024834750358, "mean": 0.6502, "mean_b0": 1.3424, "n_clusters": 72910, "n_signals": 279013, "p_big": 0.0311, "p_bigloss": 0.0281, "se": 0.038137472549678766}} |
| `arms.D1.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.2249724179118389, "judged": true, "lo": -1.4359121179302965, "n_clusters": 20812, "point": -1.329056378478879, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 0.786319509704428, "judged": true, "lo": 0.6361822940810167, "n_clusters": 33160, "point": 0.7199095535022586, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -3.205364586997367, "judged": true, "lo": -3.7006448612572274, "n_clusters": 19100, "point": -3.438838848179541, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.N.C1` | true |
| `arms.N.C2` | false |
| `arms.N.C3` | false |
| `arms.N.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 1, "pool_n": 200, "state": "confirmed_pass", "threshold": -1.2636560904585894} |
| `arms.N.merged_delta` | -0.9550453781474747 |
| `arms.N.role` | "candidate" |
| `arms.N.verdict` | "falsified" |
| `arms.N.windows` | {"mining_a": {"delta": -1.0125057003490157, "hi": -0.9146916593798281, "lo": -1.1284903554121701, "margin": 0.022350813355370924, "margin_b0": 0.07208341020007686, "margin_delta": -0.049732596844705934, "margin_hi": -0.037578401948525054, "margin_lo": -0.05985115964261499, "mean": 0.1174, "mean_b0": 1.1299, "n_clusters": 71486, "n_signals": 195324, "p_big": 0.0083, "p_bigloss": 0.0143, "se": 0.05651601176424667}, "mining_b": {"delta": -0.9148200840798372, "hi": -0.8227677329319749, "lo": -0.99941671601081, "margin": 0.07615442199436351, "margin_b0": 0.08687867992598769, "margin_delta": -0.010724257931624182, "margin_hi": -0.005490500249683699, "margin_lo": -0.01601201791035637, "mean": 0.4275, "mean_b0": 1.3424, "n_clusters": 72910, "n_signals": 279013, "p_big": 0.0184, "p_bigloss": 0.0098, "se": 0.04735815833842465}} |
| `arms.N.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.4592295481267006, "judged": true, "lo": -1.71380016079371, "n_clusters": 20812, "point": -1.5860880629700143, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 1.0178952409838158, "judged": true, "lo": 0.8463741130953095, "n_clusters": 33160, "point": 0.9434023691045816, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -4.448522698868561, "judged": true, "lo": -5.061230865585998, "n_clusters": 19100, "point": -4.738671034457761, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.S1.C1` | true |
| `arms.S1.C2` | false |
| `arms.S1.C3` | false |
| `arms.S1.merged_delta` | -0.808986556900329 |
| `arms.S1.role` | "descriptive" |
| `arms.S1.windows` | {"mining_a": {"delta": -0.9022632595076786, "hi": -0.7999164934235168, "lo": -1.0215170387892378, "margin": 0.03419753204848197, "margin_b0": 0.07208341020007686, "margin_delta": -0.03788587815159489, "margin_hi": -0.026317955556108635, "margin_lo": -0.04737586337703218, "mean": 0.2277, "mean_b0": 1.1299, "n_clusters": 71486, "n_signals": 195324, "p_big": 0.0119, "p_bigloss": 0.0262, "se": 0.05668004920297437}, "mining_b": {"delta": -0.7436878838633093, "hi": -0.6707429558953172, "lo": -0.8332792022724435, "margin": 0.08714261422006969, "margin_b0": 0.08687867992598769, "margin_delta": 0.0002639342940820022, "margin_hi": 0.004513318604307358, "margin_lo": -0.005886831424931998, "mean": 0.5987, "mean_b0": 1.3424, "n_clusters": 72910, "n_signals": 279013, "p_big": 0.0229, "p_bigloss": 0.0145, "se": 0.04306537536784626}} |
| `arms.S1.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.1658417521265552, "judged": true, "lo": -1.4108817815501211, "n_clusters": 20812, "point": -1.2824175604790702, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 0.9648205190095499, "judged": true, "lo": 0.796896159583628, "n_clusters": 33160, "point": 0.8911305011626773, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -3.9136376005630167, "judged": true, "lo": -4.484525483830168, "n_clusters": 19100, "point": -4.17283227468631, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.S2.C1` | true |
| `arms.S2.C2` | false |
| `arms.S2.C3` | false |
| `arms.S2.merged_delta` | -0.8779964091491708 |
| `arms.S2.role` | "descriptive" |
| `arms.S2.windows` | {"mining_a": {"delta": -0.9791216220554213, "hi": -0.8646022038006822, "lo": -1.0887305290791456, "margin": 0.025251692088779865, "margin_b0": 0.07208341020007686, "margin_delta": -0.046831718111296994, "margin_hi": -0.03894456421626651, "margin_lo": -0.055777263831158164, "mean": 0.1508, "mean_b0": 1.1299, "n_clusters": 71486, "n_signals": 195324, "p_big": 0.0106, "p_bigloss": 0.0244, "se": 0.05808632458013587}, "mining_b": {"delta": -0.8072033597726168, "hi": -0.7376417686915349, "lo": -0.8906089307482866, "margin": 0.08267019506246326, "margin_b0": 0.08687867992598769, "margin_delta": -0.004208484863524431, "margin_hi": 0.0005044553953351032, "margin_lo": -0.00935543670964888, "mean": 0.5352, "mean_b0": 1.3424, "n_clusters": 72910, "n_signals": 279013, "p_big": 0.0223, "p_bigloss": 0.0159, "se": 0.040793128902889914}} |
| `arms.S2.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.3375781429994278, "judged": true, "lo": -1.5894336934471875, "n_clusters": 20812, "point": -1.4580774627855166, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 0.9925956789838044, "judged": true, "lo": 0.8197395613193615, "n_clusters": 33160, "point": 0.914190558954995, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -4.0510851638032195, "judged": true, "lo": -4.626542260696032, "n_clusters": 19100, "point": -4.313072227397949, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `cache` | {"built_at": "2026-12-16T19:11:11.677288+08:00", "code_sha": "d751956f38cbca97", "splice": {"cover_rate": 0.0, "match_rate": 0.98453, "n_agree": 401312, "n_compared": 407616, "n_cover_base": 5117, "n_covered": 0, "pass": false, "rule": "比对根数 ≥10000 且 OHLC 差 ≤0.0101 的一致率 ≥0.99，且 2024-12 有 WDZ 数据的个股中 lc5 首日 ≤20250102 的比例 ≥0.9"}} |
| `cost_sensitivity` | {"base_bps": 25.0, "deltas": {"D1_vs_B0_mining_a": {"base": -0.64048, "flip": false, "side": -0.64048}, "D1_vs_B0_mining_b": {"base": -0.69215, "flip": false, "side": -0.69215}, "N_vs_B0_mining_a": {"base": -1.01251, "flip": false, "side": -1.01251}, "N_vs_B0_mining_b": {"base": -0.91482, "flip": false, "side": -0.91482}, "S1_vs_B0_mining_a": {"base": -0.90226, "flip": false, "side": -0.90226}, "S1_vs_B0_mining_b": {"base": -0.74369, "flip": false, "side": -0.74369}, "S2_vs_B0_mining_a": {"base": -0.97912, "flip": false, "side": -0.97912}, "S2_vs_B0_mining_b": {"base": -0.8072, "flip": false, "side": -0.8072}}, "side_bps": 50.0} |
| `criteria_version` | "v0.694" |
| `describe_N` | {"mining_a": {"d1_rule1_share": 0.6959, "exit_reasons": {"bbi2": 57352, "resist": 135307, "stop": 2665}, "hold_mean": 7.5076, "hold_median": 4.0, "next_open_delta_vs_b0": -1.0226, "resist_b0_mean": -0.0077, "resist_n_mean": -0.9331, "share_above_at_buy": 0.1351, "share_over_hcap": 0.0, "share_stood": 0.294}, "mining_b": {"d1_rule1_share": 0.7102, "exit_reasons": {"bbi2": 78489, "resist": 197826, "stop": 2698}, "hold_mean": 6.8984, "hold_median": 3.0, "next_open_delta_vs_b0": -0.9094, "resist_b0_mean": 0.0652, "resist_n_mean": -0.9084, "share_above_at_buy": 0.0901, "share_over_hcap": 0.0, "share_stood": 0.2814}} |
| `drops` | {"mining_a.b0_unfilled": 0, "mining_a.edge": 170, "mining_a.gap": 1052, "mining_a.no_minute": 2482, "mining_a.no_warm": 19, "mining_b.b0_unfilled": 0, "mining_b.edge": 7, "mining_b.gap": 0, "mining_b.no_minute": 462, "mining_b.no_warm": 0} |
| `h_cap` | 240 |
| `n_codes_excluded_bj` | 360 |
| `n_signals` | {"mining_a": 195324, "mining_b": 279013} |
| `power` | {"mining_a": {"mde_pp": 0.1582, "n_signals": 195324, "se_pp": 0.0565}, "mining_b": {"mde_pp": 0.1326, "n_signals": 279013, "se_pp": 0.0474}} |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\daily_entry_60m_exit_study.py --warm-procs 4 --tag r58_v1" |
| `provenance.data_last_date` | "2024-09-30" |
| `provenance.git_dirty` | true |
| `provenance.git_sha` | "97abee8d8a" |
| `provenance.n_codes` | 5589 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "458268848aa9aeb3" |
| `segments` | {"mining_a": ["2000-01-01", "2016-12-31"], "mining_b": ["2022-01-01", "2024-12-31"]} |
| `verdicts` | {"N": "falsified"} |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
<!-- /digest -->
