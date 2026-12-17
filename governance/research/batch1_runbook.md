# 第一批判定段 · 生产机跑数手册（v0.410，2026-10-16）

> 一份文件从头跑到尾：#91 探针 → #92 基线 → 各单元挖掘段（可并行）→ 冻结 → 开批 → 判定段统一读一次。
> 命令逐字可复制；`<SEG_A_START>` 在步骤 0 后代入。每步写明「产物 / 贴回什么」。纪律与判据见
> [`README.md`](README.md)「研究纪律 · 判定段攒批协议」与各单元文档；本手册只管执行顺序。

## 公共约定

- **开工前 `git pull`**，记下 `git log -1 --oneline`（贴回时附上）；🔄 原「跑数期间不要在同一工作目录 pull」已放宽：v0.497 起经入口启动即冻结代码，跑数期间可以 pull（见下「代码冻结」）；**确认 stderr 首行有 `[code-freeze]`**，没有就是没冻结，仍勿 pull。
- 长任务一律脱钩后台（Windows：`Start-Process`；见 R36 附录 2026-09-25 教训），stdout/stderr 落文件。
- 每条命令的 stderr 里 `[TIME]` / `[MEM]` 行一起贴回（#112 加载 / 评估耗时占比）。
- **分布画像（v0.422，描述性副读数，不进判据）**：R39 / R40 / R44 / R45 命令加 `--trade-dist`，跑完多出一份摘要：
  `result_digest r39_dist|r40_dist|r44_dist|r45_dist <产物> --tag <tag>_dist --write --backfill`（回填 `results/R*_trade_dist.md`）。
  R45 的必报扩展（组合层、出场原因、不可卖笔数、空头日数）不加开关也恒报。
- **回填协议（v0.413）**：每条命令跑完立刻
  `uv run python -m custos.research result_digest <kind> <产物.json> --tag <tag> --write --backfill`，
  然后 `git add governance/research/results/ governance/research/*.md && git commit && git push`。
  - 摘要只抄产物里预注册的字段（`result_digest.SPECS`），回填块里的数字**不许手改**（守卫测试逐字比对）；
  - 生产机可在块**外**写一段判读，单元头部状态（判毕）与 TODO 闭环**不要改**，留给复核；
  - 必需字段缺失 ⇒ 工具拒写（exit 2）：先查产物是否完整，别用 `--allow-missing` 硬过。

## 提速约定（v0.466，owner 2026-10-29）

- **随机臂提前终止**（R40/R45/R44 扫描/R47/R48/R49/R50 全部终端）：不依赖随机臂池的判据已定结局 ⇒ 跳过臂阶段，stderr 打 `[early-stop]`，
  报告 C4 块记 `early_stop`；四态终端用 `criteria_kit.verdict_without_c4`（穷举 C4 四种状态结局都相同才跳），R49/R50 是「无两窗复现线索 / 对象」才跳。
  结局逐位不变；要池作描述读数时加 `--no-early-stop`（不进配置哈希）。
- **代码冻结（v0.497）**：一律经 `uv run python -m custos.research <工具>` 启动，stderr 首行打 `[code-freeze] 代码已冻结 <摘要>（HEAD ...）`；之后 pull / 改代码不影响在跑进程，
  产物 provenance 记 `code_freeze`。绕过入口直接 `-m custos.research.<工具>` 或按路径跑**不冻结**。契约 JSON 不在快照内，跑数期间仍勿改。
- **探索类先抽样摸底**：R49、R50 这类描述 / 探索单元，以及新问题初次摸底，先 `--universe-sample 1000` 跑一遍（约全量 1/5，几小时）。
  抽样读数**只作描述，不入批、不入库作结论**、不能拿来改判据；看到苗头再全量正式跑，正式读数以全量为准。
  豁免边界：摸底可以暴露**判据口径缺陷**并触发 owner 拍板的跑数前修订（如 R50 v0.477：点估计高但簇少、下界不过 → 资格改簇稳健下界），
  方向只能更严；不得用摸底读数把门槛调松（2026-11-04 补注）。
  需要判决的单元（第一批 / 第二批正式读数）一律全量。

## 第二批开发机快照冒烟（2026-11-19，v0.548，200 票 seed=42，12 核 / 10 进程；只验工具可跑 + 估耗时，读数只作描述、不入判据）

| 工具 | 本机耗时 | 结果 | 备注 |
|---|---|---|---|
| R52 `remark_entry_study` | 43 秒 | 跑通 | 已含 v0.545 C4 整簇抽签：8 臂各评估 200 次即凑满 200（过门率 100%）；段末同剔 A 472 / B 1,479 个信号；成本 50bp 无翻号 |
| R47 `--scan-protect --trade-dist` | 9.4 分 | 跑通，`[early-stop]` 生效 | 预热两段 65s + 119s |
| R49 `--r48-tag`（含 R48） | 19.5 分 | 跑通 | V0 分缓存已命中（warm 8s + 11s），冷缓存会更久 |
| R50 | 11 分 | 跑通 | 141 条 `[WARN] … 1 条缓存信号落在可发射区间外` ⇒ 每票 1 条，判断为段末最后一根信号（次日无法进场），无害 |

- 按票数线性外推（**估**，5,423 票 ≈ ×27，进程数相同）：R52 约 20 分、R47 约 4 小时、R49 约 9 小时、R50 约 5 小时；V0 分冷缓存另加打分时间（见下 v0.514 注）。实测以生产机 `[TIME]` / `[arm]` 行为准。
- 验证办法：生产机每个工具先看 stderr 第一条 `[TIME] warm` 行，与上表按 ×27 对比，偏差超过 2 倍再排查。

## 开发机快照冒烟（2026-10-30，v0.469，300 票 seed=42，12 核；只验工具可跑 + 估耗时，读数只作描述）

| 工具 | 本机耗时 | 结果 | 备注 |
|---|---|---|---|
| R47 `--scan-protect --trade-dist` | 13 分（V0 分冷启动 4 分） | 跑通，提前终止生效 | — |
| R49 `--r48-tag`（含 R48） | 32 分（V0 分已缓存，warm 1 分） | 跑通 | 主要耗时在簇置换臂 |
| R50 | 15 分（L1 全量 6.9 万 bar 冷打分 10 分） | **首跑崩溃**：并行加载分支未剔空日线票 ⇒ `KeyError: 'date'`，v0.469 修复后跑通 | 读盘复用 R49 的重放缓存 3.1 万条 |

- 按票数线性外推（**估**，5423 票 ≈ ×18）：R47 约 4 小时（提前终止时）、R49 约 10 小时、R50 约 4~5 小时；实测以生产机 `[TIME]` / `[arm]` 行为准。
- 并行起两个终端时 R50 曾一次在 `check_reach` 报「指数数据读不到」，单独重跑与 24 次并发探针均未复现；生产机并行起跑时建议错开 1 分钟。

## 步骤 0 · #91 数据覆盖探针（关键路径起点）

```bash
uv run python -m custos.research data_coverage_probe --tdx-root <通达信根> \
  --out artifacts/logs/data_coverage_probe.json
ls <通达信根>/vipdoc/bj/lday/bj88* | head    # 北交所 88 段个股 vs 880/881 指数是否撞码
```

回填：`result_digest probe artifacts/logs/data_coverage_probe.json --tag probe_v1 --write --backfill`（bj88 那行 ls 输出写在块外）。我据此回填 `SEG_A_START = max(2000-01-01, amv_ledger.date_min)` 与 R43 功效节。

## 步骤 1 · #92 基线重测

命令写死在 README「基线重测 runbook」（R11 ×2、R4 2×2×2、2012 子窗 ×4），起点按步骤 0 代入。
回填：每份产物 `result_digest baseline <产物> --tag <文件名去 .json> --write --backfill`（`timing` 块自动带上）。**第一批截止日 = 本步完成日 + 4 周**（owner 定日）。
我据此回填 R39 / R44 / R45 / R46 功效节；功效节写「untested 不跑」的单元，步骤 2 跳过。

## 步骤 2 · 挖掘段跑数（只读挖掘段，不过批次门、不入台账；彼此独立可并行，内存允许时 2~3 路）

| # | 单元 | 命令 | 摘要 kind / 复核重点 |
|---|---|---|---|
| 2a | R36 adx_gt_60 前置核对（#105；须 ≥ v0.417，产物 version 2） | 见下 ① | `r36_frozen`：`verdict`、`candidate.delta_median`、`candidate.gate_rate`、`candidate.n_taken_median`、`pool` 长度 |
| 2b | R39 ADX 预演（A 选 B 验） | 见下 ② | `r39`：`verdict`、`criteria.C1~C4` |
| 2c | R40 预演（#109） | 见下 ③ | `r40`：`verdict`、`criteria`、`pools.entry_accounting`（requested/returned 比 < 0.8 须说明） |
| 2d | R43 挖掘段 | 见下 ④ | `r43`：`style.*.dims.*.verdict` 为 candidate 的（方向, 维度, 符号）清单 + `criteria.C4` |
| 2e | R44 8 档扫描 | 见下 ⑤ | `r44_scan`：`criteria.C1~C4`、`x_star` |
| 2f | R45 预演 | 见下 ⑥ | `r45`：`verdict`、`top.exit`、`criteria.C2.beats_no_trade`、`pools.entry_accounting` |
| 2g | R46 家族配比（v0.416 主读数改选中集后恢复；须用 ≥ v0.416 代码，产物 schema v2；**加 `-j <核数>`**，v0.422 起逐位一致，串行估 >1 天） | 见下 ⑦ | `r46`：`verdict`、`criteria.C2.g_star/merged_delta/tie_seed_median_delta`、`base_equals_live` |

```bash
# ① R36（原 C4 复核报告做冻结源；v0.407 起臂读 top-N 选中子集，旧格子产物含逐笔可直接复用）
uv run python -m custos.research score_evolution_study --v0-lattice \
  --frozen-read artifacts/logs/score_evolution/r36_p3_c4review/_score_evolution__r36_p3_c4review.json \
  --mining-start 2022-01-01 --mining-end 2024-07-31 \
  --judgment-start 2022-01-01 --judgment-end 2026-09-04 --tag r36_v2_preB --jobs 4

# ② R39 预演（legacy 四参：A 选型、B 验证）
uv run python -m custos.research factor_exit_study --tag r39_v2_pre \
  --mining-start <SEG_A_START> --mining-end 2016-12-31 \
  --judgment-start 2022-01-01 --judgment-end 2026-09-04

# ⚠️ R40/R45 提速（v0.446）：耗时大头是随机臂入场的 as-of V0 打分（~30ms/bar × 母体百万级 bar）。
#   --score-workers N：母体缺分 bar 先多进程一次算完（读数与原惰性串行逐位一致，不进冻结哈希）；
#   stderr 现有 [prescore] 进度与逐臂 [arm] 行（每臂耗时 / 打分缓存量），可据此估剩余时间。
#   N 取物理核数（本机 8 路实测 4~5×）；内存 ≈ 每路一份上证指数 + 当前任务 df，量级很小。
#   v0.464：重放备忘落盘 artifacts/cache/replay_memo/（实测 ~130 B/条，全宇宙 × 1 个出场档约 2GB），R40/R45/R44/R47/R48/R49/R50/R42 共用，
#   第二次起同档直接读盘；源码改动自动换目录（旧目录可手删）；CUSTOS_REPLAY_CACHE=off 关、=<路径> 改根。
#   v0.463：不依赖池的判据已定结局（C1 不足 / 双窗 margin 非同正 / R45 未打过不交易）⇒ 跳过随机臂，stderr 打 [early-stop]；
#   结局逐位不变，--no-early-stop 强制跑满。
#   v0.461：随机臂逐笔重放备忘 --replay-memo N（默认 600 万条≈2.2GB，0=关）——同一 (票, bar, 出场档) 只重放一次，读数逐位不变；
#   [arm] 行带命中率。命中率低且内存够时可调大；命中率 h 下臂阶段约提速 1/(1−0.89h)（全命中实测 ~9×）。
#   v0.447：warm 阶段（信号日 V0 分，profile 占 warm 99%）同样走 --score-workers；且 V0 分**跨研究落盘缓存**
#   （artifacts/cache/v0_score/<源码哈希>/，键 = as-of 帧内容摘要，代码一改自动换目录）——R40/R45/R44/R47~R50
#   同票同信号日只算一次，后跑的研究大部分命中。磁盘量级：每 bar 约 50 字节。CUSTOS_V0_SCORE_CACHE=off 可关。
# ③ R40 预演（46 门 × 5 档；随机臂成簇抽样 v0.399/0.409）
#   2026-11-05 首跑失败（10-26 前旧代码进程 + 跑数中 pull ⇒ 报告阶段 ImportError，无产物）⇒ 按本命令以 v0.497+ 重跑；
#   --warm-procs 取物理核数 − 2（预热进程并行，读数逐位不变、不进配置哈希；旧 --load-workers 线程受 GIL 只吃 ~1 核）
uv run python -m custos.research bear_regime_study --tag r40_v2_pre --gates all --warm-procs <物理核数-2> --score-workers 8 \
  --mining-start <SEG_A_START> --mining-end 2016-12-31 \
  --judgment-start 2022-01-01 --judgment-end 2026-09-04

# ④ R43 挖掘段（窗口内置 A/B；需联网或预热 xdxr 缓存）
uv run python -m custos.research regime_style_study --out artifacts/logs/regime_style/r43_v1.json

# ⑤ R44 扫描（只读挖掘 A∪B）
uv run python -m custos.research plan_rules_replay --scan-widths --tag r44_scan

# ⑥ R45 预演
uv run python -m custos.research bear_regime_study --r45 --tag r45_v2_pre --load-workers 4 --score-workers 8 \
  --mining-start <SEG_A_START> --mining-end 2016-12-31 \
  --judgment-start 2022-01-01 --judgment-end 2026-09-04

# ⑦ R46（729 格 + 100 条簇级置换臂；合成估算单次组合模拟 17~85ms ⇒ 约 2~4 小时 + 收集）
uv run python -m custos.research family_lattice_study --mining-a-start <SEG_A_START> \
  --out artifacts/logs/family_lattice/r46_v1.json
```

**入批条件**：机械判决 `candidate`（R36 ① 为 Δ 中位数 > 0 且过门率 ≥ 50%）。其余结局按各单元回填归档，不入批。
我逐份判读回填，并列出入批名册（候选 id + 单元 + 冻结命令）。

## 步骤 3 · 冻结（截止日前，逐候选）

> **第一批结局（2026-11-09）**：R36/R46 撤出、R39/R40 untested、R43/R44/R45 falsified ⇒ **无候选入批，第一批空批收尾**，判定段 2017~2021 本轮未读、预算原样留给后续批次。

把**读判定段的命令**逐字定下来，末尾加 `--print-config-hash`（不读判定段交易数据；R39/R40/R44/R45 会先做一次
指数日线的到达校验，需在生产机跑）：

| 单元 | 读判定段命令（v2 缺省布局 = 不给窗口四参） |
|---|---|
| R36（不入批） | ⏹ owner 2026-10-21 撤出——不跑判定段 |
| R39（不入批） | ❌ 挖掘段预演 untested（2026-10-20）——不跑判定段 |
| R40（不入批） | ❌ 挖掘段预演 untested（2026-11-08，C1 挖掘 A n_taken=69<100）——不跑判定段 |
| R43（不入批） | ❌ 挖掘段 falsified（2026-10-20）——不跑判定段 |
| R44（不入批） | ❌ 挖掘段 falsified（2026-10-19，r44_scan）——不入批，不跑判定段 |
| R45（不入批） | ❌ 挖掘段预演 falsified（2026-10-26，r45_v2_pre）——不跑判定段 |
| R46（不入批） | ⏹ owner 2026-10-21 撤回——不跑判定段 |

回填：每个候选的 `<tool>:<hash>` 写进对应单元回填区（块外，文本即可）。`--tag/--out-dir/--jobs/count` 不进哈希，可改；其余参数（含 `--timeout`）一个都不能动。

## 步骤 4 · 开批（截止日当天，owner 发令）

```bash
uv run python -m custos.research judgment_batch open --batch-id b1 \
  --candidate <id>:<hash>:<Rxx>:<备注> [--candidate ...]
git add governance/research/judgment_batches.jsonl && git commit -m "batch b1 open" && git push
```

名册一旦开出不增不减；m = 名册人数，各终端自动读取（不可手填）。

## 步骤 5 · 判定段读数（每候选一次，过闸即消耗）

步骤 3 的命令去掉 `--print-config-hash`，加 `--batch-id b1 --candidate-id <id>`。跑完：

```bash
uv run python -m custos.research judgment_batch status --batch-id b1
git add governance/research/judgment_batches.jsonl governance/research/window_usage.jsonl
git commit -m "batch b1 reads" && git push
```

回填：R36 `r36_frozen`、R39 `r39`、R40 `r40`、R43 `r43_judgment`、R44 `r44_judgment`、R45 `r45`、R46 `r46`（各自 tag 用 `*_j`）。
崩溃 / 中断 = 该候选已消耗（claim 已写），**不要重跑**，报给我；需重读只能由 owner 开新批。

## R54 单独成批 `b1`（owner 2026-12-09「可以用」「单独成批」；v2 判定段 2017~2021 的第一次读）

> 预注册见 [`R54_amv_two_day_judgment.md`](R54_amv_two_day_judgment.md)。**只读一次**：过闸即 claim，崩溃 / 中断也算已用，重读须 owner 开新批。
> 跑之前 `git pull` 到含 v0.677 的版本；跑数期间不要改契约 JSON。

1. 冻结配置（不碰数据）：
   `uv run python -m custos.research amv_two_day_judgment_study --print-config-hash`
   输出 `amv_two_day_judgment_study:<hash>`，取冒号后的 `<hash>`。`--tag`、`--warm-procs`、`--count` 不进哈希，其余参数必须与第 3 步一致（全用缺省）。
2. 开批：
   `uv run python -m custos.research judgment_batch open --batch-id b1 --candidate r54_s1:<hash>:R54:两日翻多判定段验证`
3. 跑数（脱钩后台，stdout / stderr 落文件）：
   `uv run python -m custos.research amv_two_day_judgment_study --warm-procs <物理核数-2> --tag r54_v1 --batch-id b1 --candidate-id r54_s1`
   产物 `artifacts/logs/amv_two_day_judgment/_amv_two_day_judgment__r54_v1.json`；末行打印 Δ、判定线、C1~C3 与结局。
4. 回填并提交：
   `uv run python -m custos.research result_digest r54 artifacts/logs/amv_two_day_judgment/_amv_two_day_judgment__r54_v1.json --tag r54_v1 --write --backfill`
   `git add governance/research/results/ governance/research/*.md governance/research/window_usage.jsonl governance/research/judgment_batches.jsonl && git commit && git push`
   单元头部状态与 TODO #141 闭环留给复核。

## 第二批（前置已满足：#121 定义校准 2026-12-10 闭环）

> 🔄 原标题「第二批预告（不在第一批，第一批判定段读完后再跑）」。第一批原定候选均已撤出或在挖掘段判否；R54 单独成批 `b1` 已读完关批（2026-12-09）。
> 第二批五个单元都**只读挖掘 A∪B**，不碰判定段、不开批。跑前 `git pull`；按下面四步顺序跑，每步跑完立刻回填摘要并提交：
>
> 1. R47 浮盈保护扫描（✅ 2026-12-12 已完成 `r47_scan`，falsified）；2. R48 + R49 一条命令（✅ 2026-12-13 已完成 `r48_v1` / `r49_v1`：R48 挖掘段 candidate=`mcap_small`，R49 20 条 L1 稳健线索；判定段未读、不改 live）；3. R52 批语入场规则（✅ 2026-12-13 已完成 `r52_v1`：8 臂全 falsified，不入判定段、不改 live）；4. R50 ≥20% 波段逆向匹配（✅ 2026-12-15 已完成 `r50_v1`：唯一 L1 稳健线索 `qn_kdj_neg_day`，q95=0 已注记，不改 live）。**第二批四步全部完成。**
>
> 产物 provenance 的 `factor_versions` 应包含 v0.677 时的版本（distribution v9、b1_structure v12、holding_price_volume v7 等），即校准后的口径。

> **R52（v0.536 起同排第二批，只读挖掘段）**：`uv run python -m custos.research remark_entry_study --warm-procs <物理核数-2> --tag r52_v1`，产物 `artifacts/logs/remark_entry/_remark_entry__r52_v1.json`，回填 `result_digest r52`。

> **修订注记（v0.529，跑数前）**：live 技术分权重改动（强 RS 15→0、五日战法 8→0）⇒ 研究侧 as-of V0 技术分（`asof_technical_score`，同 live 默认权重）随之变化——第二批各单元的 V0 分 / 1800 观察线口径即 v0.529 口径，跑数前不再改；V0 分缓存会整体失效（冷缓存打分耗时见上）。

> **提速（v0.508）**：第二批四工具（R47 / R48 / R49 / R50）一律加 `--warm-procs <物理核数-2>`（替代 `--load-workers`）；开发机实测 V0 预热 300 票 6.6×、R50 100 票端到端 627s → 66s（9.5×），产物逐字段相同。🔄 **v0.514 更正**：66s 是 V0 分缓存命中的读数；冷缓存实测 482s，其中 V0 打分占 435s（90%）——第二批真瓶颈是打分，`--score-workers` 一律取 `<物理核数-2>`（估：R50 冷缓存实测约 71ms/bar/进程、每票约 490 根待打分 bar ⇒ 全宇宙 5,500 票约 2.7M bar，10 进程约 5 小时、20 进程约 2.7 小时；以 stderr `[warm-score]` / `[TIME] warm` 为准）；打分相关源码任何改动都会让缓存整体失效，跑数前勿改 `core/**`、`pipeline/screening/**`、`score_return_study.py`、契约 JSON。R50 命令同理：`swing_recall_study --tag r50_v1 --warm-procs <物理核数-2> --score-workers <物理核数-2>`。

> **判据口径（v0.501，owner 2026-11-09）**：第二批四单元资格门改簇稳健 95% 下界（底线 ≥30 簇）+ 挖掘 B 2022~2025 逐年稳定；跑数用 ≥ 该版本代码（产物 provenance `criteria_version` 应为 v0.501）。
> **顺序（owner 2026-11-04）**：R40 跑完 → **#121 定义校准**（持仓 N 结构 → `b1_thresholds` → 其余 P0 选股因子，升版后）→ 第二批 R47/R48/R49 → R50。🔄 持仓 N 结构已于 v0.619 停用删除（owner 2026-11-30「持仓只看 BBI / 均线」），这一步不再校准。
> 第二批读数对应校准后的因子版本（provenance `factor_versions` 可查），免先跑后重跑。

- **第 1 步** R47 浮盈保护扫描（只读挖掘 A∪B）：`uv run python -m custos.research plan_rules_replay --scan-protect --trade-dist --warm-procs <物理核数-2> --score-workers <物理核数-2> --tag r47_scan`，
  然后 `result_digest r47_scan <产物>/_plan_protect_scan__r47_scan.json --tag r47_scan --write --backfill`（报告自动生成）。
- **第 2 步** R48 + R49 一条命令（只读挖掘 A∪B；v0.444：R49 内部完整跑一遍 R48 含 200 臂池，同次落 R48 产物，读数与单独跑一致——**不要再单独跑 R48**，否则全宇宙加载 + 重放重复一次）：
  `uv run python -m custos.research tail_explore_study --warm-procs <物理核数-2> --score-workers <物理核数-2> --tag r49_v1 --r48-tag r48_v1`，然后两条摘要：
  `result_digest r48 artifacts/logs/tail_feature/_tail_feature__r48_v1.json --tag r48_v1 --write --backfill`；
  `result_digest r49 artifacts/logs/tail_feature/_tail_explore__r49_v1.json --tag r49_v1 --write --backfill`。
  （只要 R48 时：`tail_feature_study --warm-procs <物理核数-2> --score-workers <物理核数-2> --tag r48_v1`。）
- **第 3 步** R52 批语入场规则（只读挖掘 A∪B）：`uv run python -m custos.research remark_entry_study --warm-procs <物理核数-2> --tag r52_v1`，
  然后 `result_digest r52 artifacts/logs/remark_entry/_remark_entry__r52_v1.json --tag r52_v1 --write --backfill`。
- **第 4 步** R50 ≥20% 波段逆向匹配（最后跑，只读挖掘 A∪B）：`uv run python -m custos.research swing_recall_study --warm-procs <物理核数-2> --score-workers <物理核数-2> --tag r50_v1`，
  然后 `result_digest r50 artifacts/logs/swing_recall/_swing_recall__r50_v1.json --tag r50_v1 --write --backfill`。

## R56 组合层（owner 2026-12-14，TODO #117；只读挖掘 A∪B，不开批）

- 命令：`uv run python -m custos.research portfolio_layer_study --warm-procs <物理核数-2> --score-workers <物理核数-2> --sim-procs <物理核数-2> --tag r56_v1`，
  然后 `result_digest r56 artifacts/logs/portfolio_layer/_portfolio_layer__r56_v1.json --tag r56_v1 --write --backfill`。
- 耗时（估）：信号集与 R47 相同，V0 分缓存与重放备忘命中时约 0.5~1 小时（组合模拟 36 格 × 20 / 200 种子 + 小市值描述臂的股本读数）；缓存失效时同 R47 冷启动约 4~5 小时。以 stderr `[TIME] warm` / `[TIME] sim` 为准。
- 复核：`windows.*.cands_by_flip_day`（翻多后 3 日候选）、`grid.w5_eq_v0_c80.*.reach80_day3`（3 日到 80%）、`ordering_value`（V0 排序是否过随机池判定线）、`candidates`。
- 结果（2026-12-15，`r56_v1`）：`w8_risk_rnd_c100` / `w8_eq_rnd_c100` 两格挖掘段 candidate（L2）；V0 排序 18 格全部 C4 confirmed_fail，50bp 下两候选仍胜参照；判定段未读、live 不变，TODO #117 闭环。

## R55 WDZ 覆盖普查（owner 2026-12-16，TODO #134 / #144；只列证券、不解价格，不开批）

- 命令：`uv run python -m custos.research wdz_coverage --wdz-root <WDZ 根> --sky-file <密钥文件> --tdx-root <通达信根> --tag wdz_cov_v1`，
  然后 `result_digest wdz_coverage artifacts/logs/wdz_coverage__wdz_cov_v1.json --tag wdz_cov_v1 --write --backfill`。
- 耗时：只做解密解压和段头遍历，本次实测约 2 分钟（原估 10~30 分钟）；stderr `[wdz] k/N` 逐文件进度。
- 退出码：0 = 全部解开；1 = 有文件解不开（照常写产物，`errors` 列出文件与原因，先把 errors 发回再定是否重下文件）；2 = 0 个文件解开，不写产物。
- 复核：`yearly`（每年个股数 `n_wdz`、覆盖月数 `months`、占 vipdoc 在市个股 `ratio`、vipdoc 没有的 `n_wdz_only`）、`segments`（挖掘 A / 判定段 / 挖掘 B 各自有数据的年数与占比区间）、`errors`。
- 结果（2026-12-16，`wdz_cov_v1`）：165/165 成功、零错误；挖掘 A 17 个完整年、判定段 5 个；挖掘 B 为 2022~2024 完整年 + 2025-06。占比分母含北交所，用于功效前须另拆沪深 / 北交所。

## R55 右侧入场 + 两段出场（owner 2026-12-16 定窗口，TODO #144；只读挖掘 A∪B，不开批）

1. 建 60 分钟缓存：`uv run python -m custos.research minute60_cache --wdz-root <WDZ 根> --sky-file <密钥文件> --tdx-root <通达信根> --procs <物理核数-2> --tag m60_v1`，然后 `result_digest minute60_cache artifacts/logs/minute60_cache__m60_v1.json --tag m60_v1 --write --backfill`。
   - 耗时（估）：开发机合成文件实测解码约 1.5 微秒 / 根 5 分钟线，挖掘 A + B 约 5.5 亿根 ⇒ 并行后约 10~30 分钟；磁盘约 1~2 GB、内存峰值约 1~2 GB（都是估）。stderr `[m60] k/N` 逐文件进度。
   - 复核：`splice.pass`、`splice.match_rate`、`splice.cover_rate`、`segments.mining_b.range`（拼接不过 ⇒ 止于 20241231）、`skipped_files`（只应是跨判定段的文件）、`segments.*.n_short_bars`。
   - 比对不过时先把 `splice` 块发回，不要改阈值重跑。
2. 跑 R55：`uv run python -m custos.research right_side_60m_study --warm-procs <物理核数-2> --tag r55_v1`，然后 `result_digest r55 artifacts/logs/right_side_60m/_right_side_60m__r55_v1.json --tag r55_v1 --write --backfill`。
   - 耗时（估）：开发机合成数据每个信号约 3.5 毫秒（含 39 档随机进场重放），信号量同 R52 ⇒ 约 1~2 小时，主要看日线加载。stderr `[R55] k/N` 进度。
   - 缓存与代码必须同一版本：源码变了会报「须重建」，先重跑第 1 步。
   - 复核：`segments`、`cache.splice`、`drops`（no_minute / no_warm / gap / edge）、`arms.M.windows`、`arms.M.c4`、`verdicts`、`describe_M`、`cost_sensitivity`、`power`。
   - 结果（2026-12-16，`r55_v1`）：M falsified（L2）；A Δ=−0.0019pp（区间跨 0），B Δ=−0.1658pp（区间全负），C2 / C3 不过；C4 confirmed_pass 不能越过双窗门。拼接未过 ⇒ B 止于 2024；判定段未读、不改 live，TODO #144 闭环。

## 段末剔除偏差审计（owner 2026-12-17，TODO #148；只作描述，不替代判决）

- R57 已在开发机快照全宇宙跑完（见 `edge_drop_audit.md`），生产机不用再跑。
- R55：`uv run python -m custos.research right_side_60m_study --warm-procs <物理核数-2> --max-hold 200 --keep-open-end --tag r55_audit_cap200`，然后 `result_digest r55 artifacts/logs/right_side_60m/_right_side_60m__r55_audit_cap200.json --tag r55_audit_cap200 --write --backfill --doc edge_drop_audit.md`（回填到审计文档，不写进 R55 单元文档）。
- 耗时（估）同 `r55_v1`；缓存沿用 `m60_v1`（缓存相关源码没改）。
- 复核：`audit`、`n_signals`（应接近 R58 的 A 195,324 / B 279,013）、`drops.*.edge`（应接近 0）、`arms.*.windows`、`describe_M.exit_reasons`（`open_end` / `time` 笔数）。
- 结果（2026-12-17，`r55_audit_cap200`）：A/B 信号恢复至 187,641 / 279,020，B 段 B0 均值由 +0.03% 回到 +1.344%；M 双窗更差、C4 转为 fail，判否不变。详见 `edge_drop_audit.md`；下一步 owner 定新单元默认口径。

## R58 日线入场 + 60 分钟 BBI 出场（owner 2026-12-17，TODO #147；只读挖掘 A∪B，不开批）

- 命令：`uv run python -m custos.research daily_entry_60m_exit_study --warm-procs <物理核数-2> --tag r58_v1`，然后 `result_digest r58 artifacts/logs/daily_entry_60m/_daily_entry_60m__r58_v1.json --tag r58_v1 --write --backfill`。
- 前提：R55 的 60 分钟缓存 `artifacts/cache/minute60/`（`m60_v1`）还在；缓存相关源码没改，不用重建。报「须重建」时先按「R55」第 1 步重建。
- 耗时（估）：日线加载同 R55，逐信号 60 分钟出场 4 条 + 240 根随机卖点表，约 1~2 小时。stderr `[R58] k/N` 进度。
- 复核：`segments`（B 应止于 2024-12-31）、`drops`、`arms.N.windows`、`arms.N.c4`、`verdicts`、`describe_N`（离场原因、规则 1 卖出信号在 B0 下的收益、`share_over_hcap`）、`power`。
- 结果（2026-12-17，`r58_v1`）：N falsified（L2）；A Δ=−1.0125pp、B Δ=−0.9148pp，区间均全负；C4 confirmed_pass 不能抵消绝对收益与双窗门。规则 1 单独拆解 D1 也为负；判定段未读、不改 live，TODO #147 闭环。

## R57 出场按波动缩放（owner 2026-12-15，TODO #146；只读挖掘 A∪B，不开批）

- 命令：`uv run python -m custos.research vol_exit_study --warm-procs <物理核数-2> --tag r57_v1`，
  然后 `result_digest r57 artifacts/logs/vol_exit/_vol_exit__r57_v1.json --tag r57_v1 --write --backfill`。
- 耗时（估）：不需要 V0 分；开发机 200 票端到端 94 秒（10 进程）⇒ 全宇宙约 1 小时（逐信号 46 档重放 + 200 随机臂查表）。以 stderr `[R57] k/N` 进度为准。
- 复核：`sigma_med`、`n_no_sigma`（不足 120 根）、`n_edge_dropped`、`arms.*.c4`、`arms.V1/V2.beats_fixed_twin`、`desc.*.*.terciles_sigma120`、`desc.*.*.exit_mix`。
- 结果（2026-12-16，`r57_v1`）：S / V1 / V2 全 falsified（L2），C2 / C3 全不过；V1 / V2 虽优于固定宽度对照，B 段仍每年全负；50bp 无翻号。不入判定段、不改 live，TODO #146 闭环。

