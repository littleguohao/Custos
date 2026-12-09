# R53 · 0AMV 加「连续 2 日合计 >4%」翻多后，多出来的做多日买 B1 的交易质量（探索，已判毕）

> **家族**：择时（0AMV 状态机）× B1 交易集（被检验的变量是 0AMV 规则本身，B1 信号与出场钉死）　|
> **证据等级**：L1（生产机 `r53_v1` 探索读数；只描述，不出晋级判决）　|
> **状态**：✅ 探索判毕（2026-12-09，生产机 `r53_v1`）：下一步 = **值得验证**；工具 ✅（v0.671 实现、v0.672 补合入清单、v0.673 改探索输出）；摘要入库 `results/R53/r53_v1`，TODO #140 闭环　|
> **依赖**：上游：R4（0AMV 是主过滤器）R51（⑤ 两日型 vs 单日型：A 段等效两条都过、B 段两日型 7 次判证据不足，并写明「改状态机须另立单元叠 B1 组合读数」）R40 / R45（空头区间做多，问的是全栈 / 仓位，与本单元互补）｜状态机单源 `amv_state.sticky_state`，S1 重放同 `amv_regime_study.replay(records, "S1")`｜出场 `plan_rules_replay.LIVE_PARAMS`（与 R47 / R52 同）｜判据件 `criteria_kit`、功效 `power_mde`｜约束：R11 / R14｜判据纪律：R12、research README「研究纪律」
> 索引与主图见 [`README.md`](README.md)。

## 主题

R36 完美 B1 10 例按 v0.670 live 打分复测（2026-12-08，开发机快照）时发现：9 个 J<13 买点日的 0AMV **全是空头**，现行 1800 规则下
（0AMV 空头 ⇒ 封顶 B、观察价位）都不会标「可买」。原因在状态机：进入空头后只有**单日** 0AMV >+4% 才翻多，慢涨行情里会长期
停在空头——2025-04-16 ~ 08-15 一直是空头，同期上证 +13.1%。

R51 ⑤ 比较过把「连续 2 个交易日增量均 >0 且合计 >4%」也算翻多（S1）后，两日型翻多与单日型翻多的质量：A 段两条等效标准都过，
B 段只有 7 次两日型，判证据不足；并写明即便等效，改状态机也须另立单元叠 B1 读数。本单元就是这一步：
**S1 多出来的做多日里买 B1（按现行出场），交易质量够不够、比原做多日差多少、比随机放开同样多的空头日好不好。**

## 目标

🔄 v0.673 起只描述（原 1~3 的「是否」判决删除，见证据段「预注册修订」）：

1. 多出来的做多日（E = S0 空头 ∧ S1 做多）、原做多日（L）、仍是空头的日子（D）三组 B1 交易的 margin、期望、胜率、盈亏比、
   ≥+20% 占比、止损出局比例，以及 E − L、E − D 的段簇区间（A / B 两段各自）；
2. E 的 margin 在「随机放开同样多、同样长度的空头日」池里排第几（分位）；
3. 每年多出的做多天数 / 段数 / 交易数；R36 完美 B1 买点日在 S0 / S1 下的状态；
4. 按写死规则给「下一步」：判断不了 / 值得验证 / 不值得（只决定要不要另立验证单元）。

## 结论

✅ **探索判毕：值得验证（L1）**。A / B 两段 E 的 margin 点估计都高于 L，且随机池分位分别为 99% / 100%；但段簇区间跨 0、B 段只有 6 个 E 段，不能据此声称 S1 稳定优于 S0。只支持另立验证单元，**不改 live、不入判定段批次**。

| 问题 | 机械判决（下一步规则） | 实质读数（A / B） | 不能读成什么 |
|---|---|---|---|
| ① 三组 B1 交易质量（E / L / D） | 描述 | A margin = 14.59% / 6.71% / 3.27%（E 69,692 笔、58 段）；B = 25.98% / 5.88% / −0.56%（E 34,127 笔、6 段）。50bp 成本与 −7% 副出场下 E margin 均为正 | 探索读数，不是 S1 好于 S0 的证据；绝对量级受 R11 / R14 约束 |
| ② E − L、E − D（段簇区间） | 描述 | A：E−L +7.88pp〔−14.11,+25.76〕，E−D +11.32pp〔−9.42,+27.48〕；B：E−L +20.09pp〔−32.29,+42.55〕，E−D +26.54pp〔−23.44,+41.92〕 | A 段 E−L 的 MDE 28.33pp、B 段 53.58pp；区间跨 0 不等于「差不多」 |
| ③ E 在随机放开空头日池里的分位 | 描述 | A 99%（N=200），B 100%（N=200） | 分位高只说明两日条件挑的日子好于随机，不说明单日 4% 阈值合理 |
| ④ 下一步 | **值得验证** | A 段 E 58 段、随机池 200；A / B 的 E−L 点估计均 >−0.05 且 A 分位 ≥0.90，满足写死规则 | 「值得验证」不是晋级：改状态机须另立验证单元、过判定段批次，再由 owner 拍板 |

---

## 证据与过程

### 实验单元（写死）

- **状态序列**：0AMV 台账 confirmed 逐日增量，从台账首日起全程重放 S0（现行：单日 >+4% ⇒ 做多，单日 <−2.3% ⇒ 空头，之间粘滞）
  与 S1（S0 + 「当日与前一交易日增量均 >0 且两日合计 >4%」⇒ 做多；空头条件不变；两日须为相邻交易日、均为 confirmed）。
  口径与实现同 R51（`amv_regime_study.replay`），不另写一份。两者翻空条件相同 ⇒ S0 做多日 ⊆ S1 做多日，即 S1 做多 = L ∪ E。
- **信号**：日 J<13（`b1_thresholds.J_LOW_THRESHOLD`，与 live 同源），collect_all（每个信号日一笔）；按信号日状态分三组：
  L（S0 做多）、E（S1 做多而 S0 空头）、D（S0、S1 都是空头，只作对照描述）；N（含中性的其余日子，v0.672 单列，只报不判）。宇宙 `universe.resolve` 缺省全量。
- **出场**：`plan_rules_replay.LIVE_PARAMS`（收盘跌破 −10% 清仓、BBI 上方两根中大阳卖一半、收盘连续 2 日跌破 BBI 清仓），成本 25bp；
  三组同一出场。副读数：`LIVE_ALT_PARAMS`（−7%）与 50bp 成本（`cost_sensitivity.shift_cost`），只报，不入判据。
- **窗口**：只读挖掘 A（2000~2016）与挖掘 B（2022~2026-09-04），`load_window.mining_violation` 校验，段末隔离带 `clip_entries`；
  判定段的状态只用于把 S0 / S1 延续到挖掘 B 起点（同 R51 与 v2 段前预热，只读不报）；holdout 不读。
- **与默认研究基底的关系**：research README 的默认基底是「0AMV 做多 + J<13 钉死」；本单元**有意**把 0AMV 规则作为被检验变量，
  其余（J<13 信号、出场、成本）照默认基底钉死。

### 读数口径（写死）

- 主量：margin（胜率 − 盈亏平衡胜率，`criteria_kit._weighted_margin` 同口径），逐窗、逐组计。
- **独立单元 = 状态段**：同一段里的交易受同一段行情驱动，彼此高度相关。E 的区间按「E 段」（S1 做多而 S0 空头的连续交易日）
  整段重抽，L 按 S0 做多段整段重抽；两组不配对（ρ_pair = 0），n_boot = 2000。实现时在 `criteria_kit` 补「两组不配对、按段簇重抽的
  margin 差区间」件，工具不自写。
- 描述：每年 E 天数 / 段数 / 交易数；三组的期望、胜率、盈亏比、≥+20% 笔数、止损出局比例、持有天数中位；D 组同报（R45 问 D 组仓位，
  本单元不判 D）。

### 功效（跑数前估，跑完回填实际）

- 段数（R51 `r51_v1`）：A 段两日型翻多 58 次、多出做多日 448 天（其中 42 次所在空头段 S0 整段未翻多）；B 段两日型 7 次、多出 68 天。
  E 段数 ≈ 两日型次数。
- 交易数（估）：A ≈ 448 天 × 约 150 笔 / 天 ≈ 6.7 万；B ≈ 68 天 × 约 1000 笔 / 天 ≈ 6.8 万（开发机快照面板每日 J<13 只数折算）。
- `power_mde`（wr 0.45，ρ_pair 0，k 2.8；按段簇 deff = 1 + (m − 1)·ICC，m = 每段交易数，A ≈ 1150、B ≈ 9700）：

  | 段 | ICC 0（下界） | ICC 0.02 | ICC 0.05 |
  |---|---|---|---|
  | A | deff 1，MDE 0.008 | deff 24，MDE 0.037 | deff 58，MDE 0.058 |
  | B | deff 1，MDE 0.008 | deff 195，MDE 0.106 | deff 486，MDE 0.167 |

- 判读：A 段能检测约 0.04~0.06 的 margin 差；B 段只有约 7 段，检测不到 0.1 以下的差。因此 **B 段只作方向一致性检查，不设段数门槛**
  （R51 用「事件 ≥10」门，B 段 7 次判证据不足；owner 2026-12-08 指出少量触发不该被次数门卡死。本条是看过 R51 读数后定的，记为已知信息）。
  判定力放在 A 段 + 判定段批次。非劣界 δ = 0.05 取 A 段 MDE 中值，写死。
- 跑数时按实际段数、交易数、实测 ICC 重算 MDE 随结果落盘，**判读前先看 MDE**。
- 🔄 **开发机功效摸底（2026-12-08，v0.671 工具，描述性，不入判据）**：上面按「ICC 0.02~0.05」估的 MDE 0.04~0.06 太乐观。快照 S0 序列 + **虚构** E（S0 空头里每月 8~14 日放开，只为测功效，不是 S1）在真实 K 线上跑：A 段 E 138 段，E − L 的段簇 SE 在 120 / 1000 / 3000 只票下为 0.083 / 0.080 / 0.077，B 段 33 段 SE 约 0.12——**SE 不随票数下降**，噪声主要来自段级行情（加上盈亏比噪声，公式只算胜率）。真实 E 段 A 约 58、B 约 7，按 SE ∝ 1/√段数 推 A 段 SE ≈ 0.12、MDE ≈ 0.33（估），B 段判不了。⇒ 现判据下 C2 几乎必不过、会落 falsified，读不出「E 与 L 差不多」。按纪律（MDE 大于合理效应 ⇒ 跑数前改问法）**暂不跑**，待 owner 定：① 改为探索单元（L1），只报 E / L / D 三组读数与区间、E 在随机放开空头日池里的分位，不设 candidate；② 保留验证形态但把 A 段、判定段、holdout 的段合起来判（段数仍不足 100）；③ 换成段数更多的问法。工具的功效块已改为直接报 2.8 × 段簇 SE。

### 判据（跑数前写死）——🔄 v0.673 已删，勿照做（改为探索，见下方「预注册修订」）

- **C1 样本**：A 段 E 已实现交易所属 E 段数 ≥ 20，L 段数 ≥ 20；不过 ⇒ untested。B 段不设门槛（见功效）。
- **C2 正期望与非劣（A 段）**：E margin 的 95% 下界 > 0，且 E − L 的 95% 下界 > −0.05；不过 ⇒ falsified（A 段有功效）。
- **C3 方向（B 段）**：E margin 点估计 > 0，且 E − L 点估计 > −0.05；不过 ⇒ 结局最高 provisional（B 段功效不足，不判 falsified）。
- **C4 选择效应**：随机臂 N = 200（过门臂数，重抽上限 10×N）。每臂在同一挖掘段的 S0 空头日（不含 E）里，按 E 段的长度分布整段随机放开
  同样多的天数，取放开日的 B1 交易算 margin；过门 = 随机臂 A 段段数 ≥ 20（同 C1），`criteria_kit.assemble_c4_pool` 凑满。
  E 的 A 段 margin > 池的 q95（单候选，m = 1）。B 段随机臂只报。
- **结局**：`criteria_kit.verdict_four_state`。C1~C4 全过 = candidate ⇒ 入下一批判定段（2017~2021）只读一次，判定段按 C2 同标准判；
  判定段过线后才谈改 live（0AMV 状态机是全链主过滤器，改它是全链语义变更，owner 拍板）。

### 预注册修订（v0.673，owner 2026-12-09，跑数前；改为探索单元）

- **原因**：开发机功效摸底（见功效节）——A 段 E − L 的段簇 SE 约 0.08（虚构 E、138 段）且不随票数下降，真实 E 约 58 段推得 MDE ≈ 0.33（估），
  远大于原非劣界 0.05；原 C2 几乎必不过、会落 falsified，读不出「差不多」。按纪律（MDE 大于合理效应 ⇒ 跑数前改问法），owner 选 ①「改成探索单元」。
- **删除**：C1~C4 与四态判决（上方判据段标 🔄 保留原文）。不产候选、不入判定段批次。
- **保留**：实验单元、读数口径、段簇重抽、随机放开空头日（N = 200，上限 10×N；块与 E 段等长等数，不再设段数门）。
- **新增读数**：E − D 区间；E 的 margin 在随机池里的分位（池中小于它的比例，相等计一半）与池的 p05 / p50 / p95。
- **下一步规则（写死，描述性）**：
  - 判断不了：A 段 E 有交易的段 < 20，或 A 段随机池 < 50；
  - 值得验证：A、B 两段 E − L 点估计都 > −0.05（B 段无 E 交易则只看 A），且 A 段 E 在随机池的分位 ≥ 0.90；
  - 不值得：其余。
  「值得验证」只说明值得另立验证单元（需要更多独立行情段，如并入判定段 / holdout），不是晋级判决，也不改 live。
- 开发机合成世界校准：零假设 20 个种子 1 个「值得验证」（5%），E 日 +2pp 的 10 个种子全部「值得验证」。

### 实现修订（v0.672，review 发现，跑数前；判据不变）

- **holdout 物理截断**：0AMV 台账与上证日历在重放之前截到 2026-09-04（`DATA_END`），`run_study` 对注入日历同样调
  `load_window.forward_holdout_violation`。原实现读全量台账 / 日历，靠 as-of 查询不取未来值——结果不变但不满足「holdout 不读」。
- **中性单列 N**：原实现把「非做多且非新增做多」都归 D，中性日（台账首个越线前）也进 D 与 C4 随机池，与「随机放开 S0 空头日」不符。
  现 E 要求 S0 为空头，D = S0 与 S1 都是空头，其余归 N（只报不判、不进随机池）。挖掘段从 2000 年起，台账 1993 年起，正常不会出现中性日。
- **`--count`**：缺省走 `load_window.resolve_count`（原写死 100000）。
- **rdd 门不适用**：`strategy_grid.rdd_gate_ok` 是组合层 ret_over_dd 对事先固定参照档的相对门，服务参数网格选格；本单元无网格、无组合层读数，
  只有 S1 对 S0 的单一分组比较（同 R51 / R52），不接。

### 写死的风险注记（判读时逐条核对）

1. 立项动机来自 R36 完美 B1（事后标注的 10 例）全在 S0 空头期——这是已看过的数据，判读不得把它叠加为独立证据；完美 B1 买点日在 S1 下的状态只作描述。
2. collect_all 每个信号日一笔，同一只票连续 J<13 会重复计；段簇重抽已吸收同段相关，但绝对量级不代表实盘可得（R11 / R14）。
3. 两日条件（两日增量均 >0、合计 >4%）沿用 R51 写死，本单元不搜索阈值或天数（搜索即另立单元）。
4. 开发机快照只有生产机重放好的 S0 序列，没有逐日 0AMV 读数，S1 只能在生产机重放。开发机用论文公式自算的 0AMV（v0.154，状态逐日
   一致率 84.4%）在 2025 年几个切换日误差约 1 个点，不得用于本单元读数。
5. 本单元读的是「B1 当根收盘进 + 现行出场」；R47 / R52 若改了出场或进场时点，本单元结论不自动沿用。

### 开发机线索（2026-12-08，描述性，不入判据）

- S0（快照序列）：2025-04-16 ~ 08-15 空头（上证 +13.1%），08-18 ~ 09-03 做多，09-04 起空头。
- R51 产物里 B 段 7 次两日型翻多：2022-05-11、2022-10-13、2023-10-25、2024-01-24、2025-05-06（10 日内翻回）、2025-06-25（10 日内未翻回）、2026-08-06。
- 9 个完美 B1 买点日 S0 全为空头；S1 下 2025-06-20 仍是空头（05-06 翻多后 10 日内翻回，06-25 才再翻多），其余 8 个待生产机重放。

### 工程落点（✅ v0.671；v0.673 改探索输出：`explore` / `next_step`，删 C1~C4 与四态）

- 工具 `research/amv_two_day_b1_study.py`：S0 / S1 重放复用 `amv_regime_study.replay`；J<13 信号走 `bt.evaluate_trades`（j_low gate、collect_all、
  `LIVE_PARAMS` / `LIVE_ALT_PARAMS`、25bp），逐日汇总五项和后按段整段重抽；`criteria_kit` 新增 `margin_sums` / `margin_of_sums` / `cluster_margin_bounds`
  （不配对段簇区间）。合入清单：窗口校验、`_resolve_universe` + `provenance.build`、副成本 / 副出场读数、`check_reach`、`result_digest.SPECS["r53"]` + 零缺失用例、
  零假设两连测（段级成簇）+ 回归哨兵（`tests/test_amv_two_day_b1_study.py`）。快照模式拒跑（无逐日 0AMV 读数）。
- 生产机跑数：只读挖掘段，不登记 window_usage；入判定段批次时另走 `judgment_batch`。

### 生产机数据注记（2026-12-09，`r53_v1`）

- 全市场 5588 只，摘要 36 个字段、必需字段零缺失；A / B 段末未平仓分别剔除 543 / 18 笔。B 段入场截止于 2026-06-05（90 自然日隔离带），故本次 E 为 59 天、6 段，不与 R51 全段的 68 天、7 次混用。
- 2025-04-16 confirmed 0AMV = **−2.31%**，与该轮空头起点口径一致。
- 7 只票权息获取失败并按未复权参与：`301661`、`688827`、`688845`、`920067`、`920085`、`920309`、`920319`；明细见 `artifacts/logs/amv_two_day_b1/r53_v1.console.log`，作为本次数据限制保留。

### 回填区（跑数摘要）

<!-- digest:results/R53/r53_v1.json -->
**跑数摘要** `r53_v1`（kind=r53，产物 `_amv_two_day_b1__r53_v1.json` sha256 `b8de2ee1ad086552`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `close_margin` | 0.05 |
| `criteria_version` | "v0.673" |
| `next_step` | {"inputs": {"A_E_minus_L": 0.07881342786876333, "A_E_percentile": 0.99, "A_E_segments": 58, "A_pool_n": 200, "B_E_minus_L": 0.20094890176162417}, "rule": "判断不了 = A 段 E 有交易的段 <20 或随机池 <50；值得验证 = A、B 两段 E − L 点估计都 >-0.05（B 段无 E 交易则只看 A）且 A 段 E 在随机池分位 ≥0.9；其余 = 不值得。只说明是否值得另立验证单元，不是晋级判决", "value": "值得验证"} |
| `perfect_b1_states` | "见子表 perfect_b1_states（10 行）" |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\amv_two_day_b1_study.py --warm-procs 4 --tag r53_v1" |
| `provenance.data_last_date` | "2026-06-05" |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "3040fc5c02" |
| `provenance.n_codes` | 5588 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "0e3e403a688f37f3" |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段只用于 0AMV 状态延续、不出读数、window_usage 不登记", "window": "not_read"} |
| `windows.mining_a.E_margin_bounds` | {"hi": 0.29600550867872116, "lo": -0.05699275541156806, "n_clusters_a": 58, "n_clusters_b": null, "point": 0.14594707551854896, "se": 0.09062189140911005} |
| `windows.mining_a.E_minus_D` | {"hi": 0.2747683141287091, "lo": -0.09415315539785515, "n_clusters_a": 58, "n_clusters_b": 176, "point": 0.11324984901230484, "se": 0.09616898930574312} |
| `windows.mining_a.E_minus_L` | {"hi": 0.25762459703783663, "lo": -0.14109656030357587, "n_clusters_a": 58, "n_clusters_b": 135, "point": 0.07881342786876333, "se": 0.1011764184013157} |
| `windows.mining_a.E_minus_L_alt_exit` | {"hi": 0.24736666421098533, "lo": -0.12777884521884217, "n_clusters_a": 58, "n_clusters_b": 135, "point": 0.07973630436874746, "se": 0.09603834939176159} |
| `windows.mining_a.E_minus_L_side_cost` | {"hi": 0.25630587421982215, "lo": -0.13986843387737086, "n_clusters_a": 58, "n_clusters_b": 135, "point": 0.07778648895788404, "se": 0.10102693040407797} |
| `windows.mining_a.by_year` | {"2000": {"E_days": 40, "E_margin": -0.01570388313983251, "E_minus_L": -0.06691958610207155, "E_segments": 2, "E_trades": 3193, "L_margin": 0.05121570296223904}, "2001": {"E_days": 41, "E_margin": -0.1348332201903522, "E_minus_L": -0.09387574811792249, "E_segments": 4, "E_trades": 5107, "L_margin": -0.040957472072429724}, "2002": {"E_days": 12, "E_margin": 0.5756843442388746, "E_minus_L": 1.0136246984166724, "E_segments": 1, "E_trades": 2211, "L_margin": -0.4379403541777978}, "2003": {"E_days": 0, "E_margin": null, "E_minus_L": null, "E_segments": 0, "E_trades": 0, "L_margin": 0.02806597626165286}, "2004": {"E_days": 10, "E_margin": -0.5318446608085267, "E_minus_L": -0.38726796226430293, "E_segments": 4, "E_trades": 1842, "L_margin": -0.14457669854422373}, "2005": {"E_days": 8, "E_margin": 0.45584275141883973, "E_minus_L": 0.6262280938655231, "E_segments": 2, "E_trades": 190, "L_margin": -0.17038534244668335}, "2006": {"E_days": 30, "E_margin": 0.6446529703526523, "E_minus_L": 0.3258886378729582, "E_segments": 4, "E_trades": 2421, "L_margin": 0.31876433247969416}, "2007": {"E_days": 24, "E_margin": -0.21984791569257134, "E_minus_L": -0.8261832855073755, "E_segments": 6, "E_trades": 1713, "L_margin": 0.6063353698148042}, "2008": {"E_days": 1, "E_margin": 0.6713317350544852, "E_minus_L": 0.7877776250069362, "E_segments": 1, "E_trades": 52, "L_margin": -0.11644588995245092}, "2009": {"E_days": 50, "E_margin": 0.0913989000105373, "E_minus_L": -0.22119857828305517, "E_segments": 8, "E_trades": 2740, "L_margin": 0.31259747829359247}, "2010": {"E_days": 16, "E_margin": -0.2838127303091127, "E_minus_L": -0.32625757484696044, "E_segments": 2, "E_trades": 2619, "L_margin": 0.04244484453784775}, "2011": {"E_days": 11, "E_margin": -0.17410566744171524, "E_minus_L": 0.08787548700451103, "E_segments": 3, "E_trades": 450, "L_margin": -0.26198115444622627}, "2012": {"E_days": 27, "E_margin": -0.07861319569112213, "E_minus_L": 0.05108427920894637, "E_segments": 3, "E_trades": 6082, "L_margin": -0.1296974749000685}, "2013": {"E_days": 67, "E_margin": 0.11311802668986981, "E_minus_L": 0.18092118125023676, "E_segments": 6, "E_trades": 15712, "L_margin": -0.06780315456036695}, "2014": {"E_days": 65, "E_margin": 0.40817902684054624, "E_minus_L": 0.23034841804122475, "E_segments": 3, "E_trades": 18569, "L_margin": 0.1778306087993215}, "2015": {"E_days": 33, "E_margin": -0.038377284351787944, "E_minus_L": -0.053510325469754705, "E_segments": 7, "E_trades": 5570, "L_margin": 0.015133041117966761}, "2016": {"E_days": 13, "E_margin": -0.3580034549507749, "E_minus_L": -0.486497489753496, "E_segments": 2, "E_trades": 1221, "L_margin": 0.1284940348027211}} |
| `windows.mining_a.groups` | {"D": {"margin": 0.032697226506244126, "margin_alt_exit": 0.02905828301030472, "margin_side_cost": 0.018204112730832944, "mean_holding": 13.87, "mean_ret": 0.575, "n_days": 2031, "n_segments": 176, "n_segments_traded": 176, "n_trades": 885878, "p_big": 0.063, "payoff": 1.276, "stop_share": 0.243, "win_rate": 0.472}, "E": {"margin": 0.14594707551854896, "margin_alt_exit": 0.1460529573187549, "margin_side_cost": 0.12826189632967333, "mean_holding": 14.24, "mean_ret": 2.279, "n_days": 448, "n_segments": 58, "n_segments_traded": 58, "n_trades": 69692, "p_big": 0.0656, "payoff": 1.737, "stop_share": 0.1364, "win_rate": 0.5112}, "L": {"margin": 0.06713364764978563, "margin_alt_exit": 0.06631665295000744, "margin_side_cost": 0.050475407371789294, "mean_holding": 13.87, "mean_ret": 1.062, "n_days": 1576, "n_segments": 135, "n_segments_traded": 135, "n_trades": 198763, "p_big": 0.0577, "payoff": 1.589, "stop_share": 0.1721, "win_rate": 0.4533}, "N": {"margin": null, "margin_alt_exit": null, "margin_side_cost": null, "mean_holding": null, "mean_ret": null, "n_days": 0, "n_segments": 0, "n_segments_traded": 0, "n_trades": 0, "p_big": null, "payoff": null, "stop_share": null, "win_rate": null}} |
| `windows.mining_a.n_open_end_dropped` | 543 |
| `windows.mining_a.power` | {"close_margin": 0.05, "mde_E": 0.2537, "mde_E_minus_L": 0.2833, "mde_formula_lower_bound": {"0.0": 0.0075, "0.02": 0.0375, "0.05": 0.0586}, "n_segments": 58, "n_trades": 69692, "se_E": 0.09062189140911005, "se_E_minus_L": 0.1011764184013157, "wr": 0.5112} |
| `windows.mining_a.random_pool` | {"E_percentile": 0.99, "evaluated": 201, "gate_pass_rate": 0.9950248756218906, "pool_n": 200, "quantiles_p05_p50_p95": [-0.1079, -0.0061, 0.1071]} |
| `windows.mining_a.s0_long_not_s1` | 0 |
| `windows.mining_a.span` | ["2000-01-04", "2016-09-30"] |
| `windows.mining_b.E_margin_bounds` | {"hi": 0.3761683057136987, "lo": -0.24901880968453838, "n_clusters_a": 6, "n_clusters_b": null, "point": 0.2597836848973559, "se": 0.1734920564049261} |
| `windows.mining_b.E_minus_D` | {"hi": 0.41919726825936005, "lo": -0.23438141463272497, "n_clusters_a": 6, "n_clusters_b": 23, "point": 0.2653906616138467, "se": 0.17746115060242465} |
| `windows.mining_b.E_minus_L` | {"hi": 0.42549479692711756, "lo": -0.32289708991240296, "n_clusters_a": 6, "n_clusters_b": 21, "point": 0.20094890176162417, "se": 0.19136082166956833} |
| `windows.mining_b.E_minus_L_alt_exit` | {"hi": 0.4088291360943931, "lo": -0.3005513933749373, "n_clusters_a": 6, "n_clusters_b": 21, "point": 0.20828300536784333, "se": 0.18774090728254472} |
| `windows.mining_b.E_minus_L_side_cost` | {"hi": 0.41656702634092396, "lo": -0.3357657343171292, "n_clusters_a": 6, "n_clusters_b": 21, "point": 0.19213730029065057, "se": 0.187576734533327} |
| `windows.mining_b.by_year` | {"2022": {"E_days": 10, "E_margin": 0.06095945436961642, "E_minus_L": -0.09710540270052859, "E_segments": 2, "E_trades": 1542, "L_margin": 0.158064857070145}, "2023": {"E_days": 3, "E_margin": 0.5181199346591945, "E_minus_L": 0.6346053121933393, "E_segments": 1, "E_trades": 1603, "L_margin": -0.11648537753414473}, "2024": {"E_days": 1, "E_margin": -0.6520295486358219, "E_minus_L": -0.9324501652668409, "E_segments": 1, "E_trades": 1758, "L_margin": 0.2804206166310191}, "2025": {"E_days": 45, "E_margin": 0.35164631386515377, "E_minus_L": 0.12227228429460163, "E_segments": 2, "E_trades": 29224, "L_margin": 0.22937402957055214}, "2026": {"E_days": 0, "E_margin": null, "E_minus_L": null, "E_segments": 0, "E_trades": 0, "L_margin": -0.2013393792519721}} |
| `windows.mining_b.groups` | {"D": {"margin": -0.005606976716490797, "margin_alt_exit": -0.0122877279449628, "margin_side_cost": -0.021671377289377347, "mean_holding": 13.85, "mean_ret": -0.081, "n_days": 570, "n_segments": 23, "n_segments_traded": 23, "n_trades": 843067, "p_big": 0.0455, "payoff": 1.165, "stop_share": 0.2281, "win_rate": 0.4563}, "E": {"margin": 0.2597836848973559, "margin_alt_exit": 0.26600617692216627, "margin_side_cost": 0.23453926758250004, "mean_holding": 14.06, "mean_ret": 3.178, "n_days": 59, "n_segments": 6, "n_segments_traded": 6, "n_trades": 34127, "p_big": 0.0608, "payoff": 2.307, "stop_share": 0.0662, "win_rate": 0.5622}, "L": {"margin": 0.05883478313573176, "margin_alt_exit": 0.05772317155432294, "margin_side_cost": 0.042401967291849474, "mean_holding": 14.19, "mean_ret": 0.943, "n_days": 440, "n_segments": 21, "n_segments_traded": 21, "n_trades": 402937, "p_big": 0.0616, "payoff": 1.694, "stop_share": 0.1859, "win_rate": 0.4301}, "N": {"margin": null, "margin_alt_exit": null, "margin_side_cost": null, "mean_holding": null, "mean_ret": null, "n_days": 0, "n_segments": 0, "n_segments_traded": 0, "n_trades": 0, "p_big": null, "payoff": null, "stop_share": null, "win_rate": null}} |
| `windows.mining_b.n_open_end_dropped` | 18 |
| `windows.mining_b.power` | {"close_margin": 0.05, "mde_E": 0.4858, "mde_E_minus_L": 0.5358, "mde_formula_lower_bound": {"0.0": 0.0106, "0.02": 0.1139, "0.05": 0.1796}, "n_segments": 6, "n_trades": 34127, "se_E": 0.1734920564049261, "se_E_minus_L": 0.19136082166956833, "wr": 0.5622} |
| `windows.mining_b.random_pool` | {"E_percentile": 1.0, "evaluated": 200, "gate_pass_rate": 1.0, "pool_n": 200, "quantiles_p05_p50_p95": [-0.2515, -0.052, 0.096]} |
| `windows.mining_b.s0_long_not_s1` | 0 |
| `windows.mining_b.span` | ["2022-01-04", "2026-06-05"] |

子表 `perfect_b1_states`：

| date | S0 | S1 | code |
|---|---|---|---|
| "2025-08-01" | "空头" | "做多" | "002074" |
| "2025-09-23" | "空头" | "空头" | "002812" |
| "2025-07-11" | "空头" | "做多" | "002940" |
| "2025-07-18" | "空头" | "做多" | "300689" |
| "2025-08-01" | "空头" | "做多" | "301076" |
| "2025-07-10" | "空头" | "做多" | "600184" |
| "2025-08-06" | "空头" | "做多" | "600366" |
| "2025-07-23" | "空头" | "做多" | "600601" |
| "2025-07-31" | "空头" | "做多" | "605378" |
| "2025-06-20" | "空头" | "空头" | "688321" |
<!-- /digest -->
