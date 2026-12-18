# R55 · B1 右侧入场（60 分钟 BBI 站稳）+ 底仓 / 加仓两段出场（判毕）

> **家族**：交易管理 × 入场时点 × 出场（B1 信号已定，改「什么时候进、仓位分两半怎么出」）　|
> **证据等级**：L2（双挖掘窗 + 簇配对 bootstrap + M 整簇随机延后 200 臂；判定段未读）　|
> **状态**：❌ **判毕 falsified（2026-12-16，`r55_v1`）**——M 的 C1 过、C2 / C3 不过；不进入判定段、不改 live；工具 `minute60_cache` + `right_side_60m_study`（v0.693）　|
> **依赖**：上游：owner 2026-12-11 整体 review 问答（「赢家拿不住」、改右侧、底仓 + 60 分钟加减仓）｜R52（日线版「等条件再进」：开发机 200 票摸底 W1~W4 两窗皆负，全量在第二批第 3 步）｜R47（保本止损从多少浮盈启动）｜R41 / R44（止损锚定低点太近、止损宽度寻优均判否）｜N 型结构 = `b1_structure.macd_platform_segments`（全项目唯一定义）｜数据：WDZ 历史五分钟线（`datasource/local_tdx/wdz_history.py`，v0.690）+ vipdoc fzline `.lc5`（`data_coverage_probe --minute`，v0.684）
> 索引与主图见 [`README.md`](README.md)。

## 主题

现行 B1 在日线 J<13 当根收盘买入，偏左侧：不少信号买入后还会继续下跌；赢家又常被「BBI 两日收盘跌破」提前清掉（2026-12-08 赢家分析：完美 B1 的赢家只拿到涨幅的 5%~9%，样本是事后挑的，数字偏悲观）。
owner 2026-12-11 提出改成偏右侧：J<13 之后先观察，60 分钟级别站稳 BBI 再进；仓位拆成两半，底仓按日线 N 型结构慢出，另一半按 60 分钟 KDJ / BBI 加减。
本单元把这套规则机械化，与现行「J<13 当根进 + 现行出场」在同一批信号上对比。

## 目标

1. 主问题：同一批 B1 信号，新规则（右侧入场 + 两段出场）每个信号的资金收益，是否稳定好于现行（两窗为正、近年逐年稳定、超出随机延后 / 随机放弃的选择效应）。
2. 拆解：入场改右侧、出场改两段各贡献多少（2×2：入场 {当根, 右侧} × 出场 {现行, 两段}）。
3. 描述：参与率（多少信号最终进场）、等待根数分布、被放弃的信号在现行规则下的结果（放弃是否躲开了亏损）、加仓次数、≥+20% 的笔数与拿到涨幅的比例、单信号最大回撤。

## 结论

**❌ 判毕 falsified（L2，2026-12-16，`r55_v1`）。**

| 窗口 | 信号数 | M 参与率 | M / B0 每信号收益均值 | M−B0［簇 95%］ |
|---|---:|---:|---:|---:|
| 挖掘 A（2000~2016） | 175,276 | 36.56% | 0.6326% / 0.6344% | −0.0019pp［−0.1394，+0.1383］ |
| 挖掘 B（2022~2024） | 261,840 | 34.09% | −0.1335% / +0.0322% | −0.1658pp［−0.2421，−0.0852］ |

- **机械判决**：C1 过；C2 双窗下界 >0 不过（A 跨 0、B 全负）；C3 不过（2022 / 2024 显著反向，2023 为正）；C4 虽 confirmed_pass（M 合并 Δ=−0.1000pp > 随机判定线 −0.1789pp，200/200 臂），但不能越过双窗 C2 与逐年 C3。
- **成本与执行**：50bp 下 A 转为 +0.1522pp、B 仍为 −0.0038pp，不构成双窗稳定优势；🔄 原写「下一根开盘副读数相对 B0 更差（A −2.1853pp、B −3.6281pp）」是误读（2026-12-17 开发机 review）：这两个数只算 M 进场的信号；同口径的收盘成交 Δ 按产物均值推算为 A −2.13pp、B −3.64pp，两种成交方式相差 ≤0.06pp，成交价不是 M 输的原因。拆解臂与敏感臂也只作描述，不能另挑为正的一窗晋级。
- 🔄 **段末剔除偏差审计修订注记（2026-12-18，`r55_audit_cap200`，见 `edge_drop_audit.md`）**：下面这条描述里「放弃避开偏亏信号、C4 过线来自这一点」大半来自段末同剔——恢复被剔信号后，被放弃信号在 B0 下只亏 A −0.60% / B −0.26%（原 −1.22% / −1.63%），C4 由 confirmed_pass 转 confirmed_fail，M − B0 变为 A −0.41pp / B −1.31pp。判决不变（falsified），勿再把「60 分钟确认能挑出好信号」当证据引用。
- **描述（2026-12-17 开发机 review，按产物均值推算，不作判据）**：被放弃的信号在 B0 下平均 A −1.22% / B −1.63%，放弃确实避开了偏亏的信号；C4 过线也来自这一点（随机臂按同参与率随机挑簇，会挑进 M 避开的信号）。但 M 进场的那部分信号在 B0 下平均 +3.86% / +3.25%，同一批信号改在右侧确认日收盘进、用现行出场（D1）只剩 +0.91% / +0.27%，M 为 +1.73% / −0.39%：平均只等 3~4 根 60 分钟线（不到一个交易日），就让出约 3pp。出场一侧，两段出场相对现行在 A 好、B 差（D2 − B0：A +0.79pp、B −0.51pp），与 R57 放宽出场臂的 A 正 B 负同向。M 的离场 76%~79% 是盈转亏（有浮盈就启动保本）。
- **剔除与运行**：所有臂同剔；A 段 gap 9,166（约 4.6%）、edge 12,104（约 6.1%），B 段 edge 17,180（约 6.1%）。`r55_v1` 运行时 `git_dirty=true`（缓存源码摘要与代码一致）。
- **功效与数据边界**：MDE 约 A 0.198pp / B 0.111pp。拼接比对一致率 98.453% <99%，lc5 覆盖率 0 <90%，按预注册 B 止于 2024-12-31，未调阈值；判定段未读、不改 live。
- **审计注记**：301661 / 688827 / 688845 权息取数失败后按未复权回退，保留为局限；未事后删样或改口径。
- **不能读成什么**：只否决本次写死的「60 分钟右侧确认 + 两段出场」M，不证明其他分钟线规则无效；C4 过线也不等于绝对收益为正。

已有的相关读数偏负面（2026-12-14 更新）：
- R52 全量（`r52_v1`，falsified）：日线版「等条件再进」四臂两窗全负，Δmargin 区间都在 0 以下（A −1.75~−2.68pp、B −2.59~−8.56pp）；等待后进场普遍更差。
- R47 全量（`r47_scan`，falsified）：保本止损三档（浮盈 5% / 8% / 12% 启动）与移动止损都不如现行出场；浮盈 5% 就启动保本时 margin 5.71pp → 5.13pp、胜率 43.6% → 35.5%。
  本单元「有浮盈就算盈转亏」的启动门比 5% 更紧，主臂已照 owner 口径跑完，浮盈 ≥3% 启动作对照臂。
本单元实际读数未支持 60 分钟入场确认和两段仓位，live 不改。

---

## 证据与过程

### 数据与探针进度（2026-12-16，校准与数据准备；正式策略结果见「结论」）

- 历史源：2000~2024 共 152 个 WDZ 文件已完成 SH600000 全量解析，合计 284,524 根五分钟记录；2025~2026 可衔接现有 TDX 最近 700 天数据。WDZ 与当前 TDX 并非完全同版本，保留独立来源，不覆盖、不混写。汇总见 `artifacts/logs/wdz_r55_readiness.json`。
- 多只沪深股票与除权钉测通过：贵州茅台 2025-06-26、中国平安 2025-06-30 的原始价格与 TDX 一致，现有前复权公式可复用；2015~2016 的集中缺口已核实为真实停牌，不当作随机文件损坏。见 `artifacts/logs/wdz_ex_dividend_validation.json`。
- 只读加载器已落地：`datasource/local_tdx/wdz_history.py`（纯 Python、按需点名证券、密钥只从显式文件读取，不执行厂商转换程序、不写回 WDZ / TDX）。
- 校准探针已落地：`research/minute60_probe.py`，只读挖掘 A / B，按标准 5 分钟标签合成 60 分钟，复用现有前复权、`bbi_series` / `kdj_series`。本探针不读判定段，不算收益，不启动 R55 回测。
- 首批图集：6 个月、6 只标的，17,232 根 5 分钟 → 1,436 根 60 分钟，成立与参数边界各 4 例。见 `artifacts/reports/calibration/minute60__r55_calib_v1/index.html` 与 `governance/research/results/R55/r55_calib_v1_report.md`。
- owner 2026-12-16 复核结论：8 个案例全部为「对」，标签已写入 `artifacts/reports/calibration/minute60__r55_calib_v1/labels.csv`。这只确认形态识别与既定口径一致，不构成收益或晋级证据。
- 2026-12-16 开发机 review（v0.691）：加载器原先在块头非法时静默停止、跳过段不校验段长，文件中段损坏会返回部分数据而不报错，已改为报错；v256 小文件对未点名证券的 KeyError 已修。
- 二次 review 修复（v0.692）：真实尾标是末块起始偏移，不是必须全零；现有 165 个文件均符合该关系。加载器现严格校验尾标、拒绝块内非零残段，并在文件名月份非法时跳过；真实 2024-02 文件已复核为 76 块 / SH600000 720 根，与旧解析一致。
- 覆盖普查（`wdz_cov_v1`，2026-12-16）：165/165 文件成功，`errors=[]`。挖掘 A 17/17 个完整年度，占 vipdoc 比例 99.65%~99.90%；判定段 5/5 个完整年度，比例 98.26%~100%；挖掘 B 有 2022~2025 四年，2022~2024 为完整年度，2025 仅 6 月一个文件，比例 93.87%~96.73%。比例分母含北交所，而文件名范围为 SHSZ；2020 后缺失示例以 BJ 为主，功效估算须另拆市场，不把该比例直接当沪深覆盖率。
- 🔄 「下一步：基于覆盖读数写死窗口、判据和功效」已完成，见下节（2026-12-16 定稿）。

### 数据与窗口（2026-12-16 定稿；owner「1 b 没有是因为在通达信上有」「2 可以」「3 可以」）

- **挖掘 A**：2000-01-01~2016-12-31，60 分钟线全部来自 WDZ。
- **挖掘 B**：2022-01-01~2026-09-04。2022~2024 来自 WDZ；2025-01-01~2026-09-04 来自通达信 `.lc5`（WDZ 只有 2025-06，其余在通达信上）。拼接前先比对重叠期（lc5 首日起的 WDZ 2024 年与 2025-06）：两边都是 12 根 5 分钟线合成的 60 分钟根，OHLC 四价差都 ≤0.0101 元记一致；**一致率 ≥99%、比对根数 ≥10,000、且 2024-12 有 WDZ 数据的个股中 lc5 首日 ≤2025-01-02 的比例 ≥90%** ⇒ 拼接；任一不满足 ⇒ 挖掘 B 止于 2024-12-31（C3 只剩 2022~2024 三年），不再另调口径。比对结果写进缓存 manifest，研究工具按 manifest 自动取 B 段末，不人工选择。
- **不碰判定段与 holdout**：覆盖月份与 2017-01~2021-12 相交的 WDZ 文件不打开（60 分钟线不做段前预热，B 段开头约 20 个交易日的信号因预热不足剔除）；`.lc5` 读入即截掉 2026-09-05 及以后。判定段 2017~2021 只在本单元出 candidate 后走 `judgment_batch` 攒批只读一次。
- **宇宙**：规则构造全量个股中的沪深个股；北交所没有 60 分钟数据，不进 R55，结论只适用于沪深。
- **剔除（所有臂同剔，保配对，计数入产物 `drops`）**：没有 60 分钟线（含改过代码的票，如 601607 / 001872 / 001914 / 601360 的旧代码期，不做新旧代码映射）⇒ `no_minute`；信号日收盘前不足 80 根 60 分钟线 ⇒ `no_warm`；路径上缺交易日或某日不足 4 根 ⇒ `gap`；任何一臂（含 39 档随机进场）走到段末未平 ⇒ `edge`。不足 12 根 5 分钟线的 60 分钟根照常使用，数量记入缓存 manifest。
- **复权**：缓存存未复权 60 分钟根；读取时乘同日日线因子（前复权收盘 / 未复权收盘），与日线 N 型前低、止损价同一基准；BBI / KDJ 在整段 60 分钟序列上连续计算。


### 规则定义（owner 2026-12-11 口径；coder 的解读标「解读」，定稿前 owner 复核）

信号集：日线 J<13 ∧ 0AMV 做多（与 R52 同口径的 j_low 信号；「0AMV 做多」为解读，沿用 B1 现行前提）。
60 分钟 K 线由 5 分钟线合成（A 股每日 4 根：10:30 / 11:30 / 14:00 / 15:00），按日线前复权因子换算成前复权；BBI、KDJ 用 `indicators` 的同一实现，在 60 分钟序列上计算。

| 环节 | owner 口径 | 解读 / 参数（coder 拟） |
|---|---|---|
| 观察 | J<13 之后开始看 | 信号日收盘起逐根看 60 分钟线；不要求日线 J 先拐头（owner 第 1 条只看 60 分钟上穿） |
| 入场 | 上穿 60 分钟 BBI，同时第二根不再跌破 | 上穿 = 前一根收盘 ≤ BBI、本根收盘 > BBI；不再跌破 = 下一根收盘 ≥ BBI；在这第二根收盘买入**底仓 1/2** |
| 放弃 | 站不上 BBI，或每次涨到 BBI 附近就下跌 | 受压一次 = 60 分钟最高价 ≥ BBI × 0.99、收盘 < BBI，且下一根收盘更低；上穿后第二根收盘跌回 BBI 下方也算一次。累计受压 2 次 ⇒ 放弃本信号。另外两条（解读）：收盘跌破信号日以来最低价 ⇒ 放弃；信号日后 10 个交易日（40 根）仍没进场 ⇒ 放弃（回测必须有上限） |
| 止损（全仓） | 盈转亏，或亏损到 7%~10% | 盈转亏 = 持仓后任一 60 分钟收盘高于成本（有浮盈就算），之后 60 分钟收盘回到成本下方 ⇒ 全部离场。亏损线 7% 与 10% 各作一档，到线全清 |
| 底仓 1/2 离场 | 跌破 N 型结构前低 | 日线收盘跌破最近一个已完成的日线 MACD 平台底（`macd_platform_segments` 的 L，非进行中）；新的平台底完成后，止损位随之更新。解读：入场时最近已完成平台底若高于入场价，先用信号日以来最低价，等出现低于入场价的平台底再换 |
| 另 1/2 加仓 | 60 分钟 J 低位开始反弹就加（不做日内 T） | 持有底仓时，60 分钟 J < 13 且本根 J > 上一根 J ⇒ 本根收盘加仓 1/2。「是否要求底仓先盈利」owner 答「不一定」⇒ 不限 / 底仓浮盈时才加，两档对照 |
| 另 1/2 离场 | J 高位跌破 60 分钟 BBI 2 根离场 | 加仓后 60 分钟 J 曾 > 80，之后连续 2 根 60 分钟收盘低于 BBI ⇒ 卖出加仓那 1/2；底仓还在时可以按上条再加 |
| 底仓清掉时 | — | 加仓那 1/2 一并清掉 |

仓位口径：每个信号分配 1 份资金，底仓、加仓各 0.5 份；没加仓的时段，那 0.5 份收益记 0。
成本：每次买卖往返 25bp（与 R52 同），50bp 作副读数。成交价：触发那根 60 分钟收盘（偏乐观）；副读数用下一根开盘。

**定稿补充解读（2026-12-16，已写进工具并用于 `r55_v1`；后续改动须走预注册修订）**：

1. 上穿只认观察开始后的根（信号日次日第 1 根起），最早在次日第 2 根进场；等待根数 = 进场根 − 次日第 1 根，取值 1~39。
2. 每根最多记一次受压；上穿后跌回 BBI 下方的那根已记一次，不再作「触及 BBI 收在下方」的受压候选。
3. 信号日以来最低价 = 信号日日线最低价与此后各根 60 分钟最低价的滚动最小（不含当根）。
4. 成本 = 底仓买入价，加仓不改（v0.682「补仓不动止损」同口径）；盈转亏与亏损线都按它算，二者都按 60 分钟收盘判。
5. T+1：买入当日不卖。全仓止损触发时，当天刚买的加仓半份顺延到下一交易日第一根卖；加仓卖出条件在加仓当日只计数、不卖。同一根卖了加仓不再当根加。
6. 平台底「已完成」= 平台段末根之后第 2 个交易日起才可用（次根 MACD 变号，前一日收盘已知）；底仓离场只在每日第 4 根（15:00）按日线收盘判。
7. 不设持有上限，走到段末未平的信号按上节剔除。

### 对照臂（2026-12-16 定稿）

- **B0 现行**：信号日收盘全仓买入，出场 `plan_rules_replay.LIVE_PARAMS`（与 R47 / R52 参照格相同）。
- **M 主臂（唯一候选）**：上表全部规则，亏损线 7%，加仓不限。
- **拆解臂（只描述）**：D1 = 右侧入场 + 现行出场（进场价用确认日的**日线收盘**，日线引擎只能按日收盘进，近似）；D2 = 信号日收盘进底仓 + 两段出场。与 B0、M 合成 2×2：入场 {当根, 右侧} × 出场 {现行, 两段}。
- **敏感臂（只描述）**：S1 亏损线 10%；S2 加仓要求底仓浮盈；S3 盈转亏改为浮盈 ≥3% 才启动（只用来看门槛的代价：「有浮盈就算」时，持仓后任意一根 60 分钟收盘高于成本就启动保本，估计会被正常波动频繁触发）。
- 🔄 草案「臂数随判据定稿」：定稿只判 M（m=1）。敏感臂与拆解臂在草案里就是对照用途，不作候选；M 不过时不得改从敏感臂里挑。

### 读数口径（2026-12-16 定稿）

主量：每个信号的资金收益率（%，按 1 份资金，被放弃的信号记 0；每半份往返扣 12.5bp），臂 − B0 逐信号配对的均值差，簇 bootstrap 95% 区间（`criteria_kit.paired_mean_bounds`，簇 = `criteria_kit.cluster_ids`）。
副量：margin（`criteria_kit` 口径，只算进场的信号）；50bp 成本下的 Δ 与是否翻号；M 按下一根开盘成交的 Δ。
描述（M）：放弃原因（受压 / 新低 / 超时）、等待根数、被放弃信号在 B0 下的收益、加仓次数、持有根数、MFE / MAE（按 60 分钟收盘）、底仓拿到 MFE 的比例（中位数）、离场原因分布。

### 窗口与判据（2026-12-16 定稿，`CRITERIA_VERSION = v0.693`）

- 分钟线首日早于 2017（覆盖普查 `wdz_cov_v1`）⇒ 走第一支：挖掘 A + 挖掘 B 双窗判 M；出 candidate 后判定段 2017~2021 走 `judgment_batch` 攒批、只读一次。🔄 草案第二支（只有 2022 以后 ⇒ holdout 前向跟踪）不适用。
- **C1**：两窗各自，M 进场信号的簇数 ≥30（`criteria_kit.MIN_CLUSTERS`）；不过 ⇒ untested。
- **C2**：两窗各自，mean(M − B0) 的簇 bootstrap 95% 下界 >0。
- **C3**：挖掘 B 逐年（2022~2025，`criteria_kit.yearly_stability`，零线 0）：可判年同向比例 ≥0.75，且无一年 95% 上界 <0。B 段止于 2024 时 2025 缺年不判。
- **C4**：随机臂 200 条（`assemble_c4_pool`，上限 10×）：每簇从 M 的逐信号「等待根数 / 放弃」里整簇抽一个签（`criteria_kit.cluster_draw`），抽到 w ⇒ 次日第 1 根起第 w 根收盘进底仓、其余规则同 M，抽到放弃 ⇒ 0；
  过门 = 两窗参与簇各 ≥30；池值 = 两窗合并 mean(随机臂 − B0)。判定线 `batch_threshold(pool, m=1)`；池 <50 ⇒ provisional，空池 ⇒ indeterminate；M 两窗合并 mean(M − B0) > 判定线 ⇒ confirmed_pass。
  这条随机臂与 M 同出场、同参与率、同等待分布，只把「在哪一根进」换成随机，检验的是 60 分钟确认本身有没有信息。
- 四态：`criteria_kit.verdict_four_state`。candidate 才进判定段；不过不改 live。

### 功效（2026-12-16 定稿）

- 样本不是瓶颈。R52 全宇宙同口径信号：挖掘 A 186,644 / B 360,635（B 到 2026-09-04）；W2 臂进场簇 A 69,866 / B 101,314。沪深 60 分钟覆盖 ≈ 日线在市个股的 99.7%~100%（`wdz_cov_v1`，缺的是改过代码的 2~3 只与北交所），B 段若止于 2024 约剩 80%（按 R52 逐年簇数估）。
- 量级参照：R52 各臂 Δmargin 的 95% 区间半宽 A 0.3~0.85pp、B 0.1~0.5pp ⇒ MDE（≈1.43 × 半宽）A 约 0.4~1.2pp、B 约 0.2~0.7pp（估，margin 口径）。主量（资金收益率均值差）的标准误与 MDE（2.8 × se）由工具 `power` 块按实际读数报告。

### 写死的风险注记

1. 规则和参数多（受压门 0.99 / 2 次、等待 10 天、J 13 / 80、亏损线 7% / 10%），全部在跑数前写死，不在读数后调；任何修改走预注册修订。
2. 按 60 分钟收盘成交在实盘做不到完全一致（盘中执行），主读数偏乐观，副读数用下一根开盘。
3. 「站稳 BBI」「BBI 压力」是形态定义；首批 60 分钟图集的成立与参数边界共 8 例已获 owner 全部确认（2026-12-16），但样本只用于口径校准。
4. 分钟线不复权，前复权换算若出错，会在除权日附近制造假突破；工具要有除权日钉测。
5. 先验偏负（R52 日线等待臂全负、R47 保本启动越早越差）：主臂若过线，判读时须单独说明 60 分钟确认与两段仓位各自贡献（拆解臂），不能只报合成结果。
6. 幸存者偏差同 R14（2021 后无退市股），绝对读数只作相对比较。WDZ 每年多出 100~350 只日线没有的票（估大多是退市股），信号从日线出，这些票进不来。
7. 北交所不进本单元；结论不外推到北交所。
8. 挖掘 B 的 2025-01~2026-09-04 换成通达信 `.lc5`，与 WDZ 不同来源；拼接比对不过就不拼，不事后放宽比对标准。
9. D1 的进场价是确认日日线收盘，不是确认那根 60 分钟收盘；D1 只作拆解描述，不作判据。

### 工程落点

- 分钟线读取：`datasource/local_tdx/wdz_history.py`（WDZ 只读按需加载）与现有 vipdoc `.lc5`；统一合成 60 分钟 + 前复权；
- 校准工具：`research/minute60_probe.py`，首批成立与参数边界图集已出，owner 已确认 8/8；
- 🔄 「后续研究工具：窗口 / 判据 / 功效写死后再实现」已完成（v0.693），见下两条。
- 60 分钟缓存：`research/minute60_cache.py`（v0.693）：WDZ + lc5 → `artifacts/cache/minute60/<段>/<证券>.npz` + `manifest.json`（拼接比对结果、源码摘要；源码变了研究工具拒用旧缓存）。分钟公共件 `datasource/local_tdx/minute_bars.py`（时段划分、向量化合成、lc5 读取），WDZ 增加逐段列式解码 `iter_wdz_sections`。
- 研究终端：`research/right_side_60m_study.py`（v0.693），命令见 runbook「R55」。
- 覆盖普查：`research/wdz_coverage.py`（v0.691）。
- 回测工具须处理（2026-12-16 review，探针按月取样无害、回测会出错；v0.693 已全部落实：1 = 整段连续序列 + 80 根预热门，2 = 同日日线因子，3 = 记数不剔除（见「数据与窗口」），4 = 缓存一次解全量、缺票只剔该信号，5 = 拼接比对门 + lc5 截 holdout）：
  1. 跨月连续加载并留预热：BBI 要 24 根 60 分钟线（约 6 个交易日），KDJ 递推也要预热；按月切断会让每月前几天的指标失真。
  2. 前复权基准与日线一致：`apply_qfq` 以样本最后一根为 1.0，按月复权等于基准在当月月底；日线 N 型前低、止损价与 60 分钟价格要用同一基准。
  3. 缺根门：一根 60 分钟线不足 12 根 5 分钟线时要标记或剔除（`to_60m` 已记 `bars_5m`，但没检查）。
  4. 全宇宙读取：每个文件一次解出全部所需证券；点名证券某月无记录（新股、整月停牌）不能打断整批。
  5. WDZ 与 TDX 拼接段要做重叠期价格核对，前向 holdout（≥2026-09-05）一律截掉。

### 回填区（跑数摘要）

<!-- digest:results/R55/r55_v1.json -->
**跑数摘要** `r55_v1`（kind=r55，产物 `_right_side_60m__r55_v1.json` sha256 `659878b16108acd4`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `arms.D1.C1` | true |
| `arms.D1.C2` | false |
| `arms.D1.C3` | false |
| `arms.D1.merged_delta` | -0.08556305780290195 |
| `arms.D1.role` | "descriptive" |
| `arms.D1.windows` | {"mining_a": {"delta": -0.30075650350427535, "hi": -0.2071533674111434, "lo": -0.3999852934979796, "margin": 0.056899085699343155, "margin_b0": 0.04196194819818544, "margin_delta": 0.014937137501157716, "margin_hi": 0.02070794259104248, "margin_lo": 0.008895116289284605, "mean": 0.3337, "mean_b0": 0.6344, "n_clusters_part": 42256, "n_part": 64074, "n_signals": 175276, "p_big": 0.057, "participation": 0.3656, "se": 0.04893528651315254}, "mining_b": {"delta": 0.058487684592278065, "hi": 0.12170650115994652, "lo": -0.009228285295451066, "margin": 0.020179969891933103, "margin_b0": 0.0024286828586800313, "margin_delta": 0.01775128703325307, "margin_hi": 0.02220485207135659, "margin_lo": 0.012787085965085581, "mean": 0.0907, "mean_b0": 0.0322, "n_clusters_part": 53917, "n_part": 89263, "n_signals": 261840, "p_big": 0.0449, "participation": 0.3409, "se": 0.03128699766801923}} |
| `arms.D1.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.3612679316157725, "judged": true, "lo": -1.5543756209552342, "n_clusters": 17146, "point": -1.4641668602656264, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 0.9417652748679416, "judged": true, "lo": 0.7934137429411805, "n_clusters": 26465, "point": 0.869523566107738, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": 0.05374516881179864, "judged": true, "lo": -0.3375631334572974, "n_clusters": 10363, "point": -0.13346148359982116, "same_direction": false, "significantly_reversed": false}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.D2.C1` | true |
| `arms.D2.C2` | false |
| `arms.D2.C3` | false |
| `arms.D2.merged_delta` | 0.009387913189223584 |
| `arms.D2.role` | "descriptive" |
| `arms.D2.windows` | {"mining_a": {"delta": 0.7874424093331849, "hi": 0.9304251054173585, "lo": 0.6569592383008128, "margin": 0.06609682651700563, "margin_b0": 0.04196194819818544, "margin_delta": 0.02413487831882019, "margin_hi": 0.03230652675520646, "margin_lo": 0.016439258037612123, "mean": 1.4219, "mean_b0": 0.6344, "n_clusters_part": 65089, "n_part": 175276, "n_signals": 175276, "p_big": 0.0334, "participation": 1.0, "se": 0.0710080193207294}, "mining_b": {"delta": -0.5114426698619869, "hi": -0.43791113296975165, "lo": -0.5892828681345393, "margin": -0.055902559079086436, "margin_b0": 0.0024286828586800313, "margin_delta": -0.05833124193776647, "margin_hi": -0.05180355378781244, "margin_lo": -0.06535718824986866, "mean": -0.4792, "mean_b0": 0.0322, "n_clusters_part": 68947, "n_part": 261840, "n_signals": 261840, "p_big": 0.0121, "participation": 1.0, "se": 0.037052774017093344}} |
| `arms.D2.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.902999746072583, "judged": true, "lo": -2.1489565877743178, "n_clusters": 20566, "point": -2.0341307919229084, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 0.6022121013767529, "judged": true, "lo": 0.42303717770759625, "n_clusters": 33050, "point": 0.5124619965770096, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -1.1589369616393783, "judged": true, "lo": -1.6626034102712848, "n_clusters": 15493, "point": -1.4159433316289314, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.M.C1` | true |
| `arms.M.C2` | false |
| `arms.M.C3` | false |
| `arms.M.c4` | {"evaluated": 200, "gate_pass_rate": 1.0, "m": 1, "pool_n": 200, "state": "confirmed_pass", "threshold": -0.1789301103485958} |
| `arms.M.merged_delta` | -0.10003299325443264 |
| `arms.M.role` | "candidate" |
| `arms.M.verdict` | "falsified" |
| `arms.M.windows` | {"mining_a": {"delta": -0.0018564332868333982, "hi": 0.13825369295016351, "lo": -0.1393953066978605, "margin": 0.06491303472364907, "margin_b0": 0.04196194819818544, "margin_delta": 0.022951086525463626, "margin_hi": 0.03190223401794779, "margin_lo": 0.014129901284213996, "mean": 0.6326, "mean_b0": 0.6344, "n_clusters_part": 42256, "n_part": 64074, "n_signals": 175276, "p_big": 0.0366, "participation": 0.3656, "se": 0.07070736554147998}, "mining_b": {"delta": -0.16575249648113952, "hi": -0.08519910032236253, "lo": -0.24209654012711734, "margin": -0.03651702950343512, "margin_b0": 0.0024286828586800313, "margin_delta": -0.03894571236211515, "margin_hi": -0.03239000146305698, "margin_lo": -0.04610815428503939, "mean": -0.1335, "mean_b0": 0.0322, "n_clusters_part": 53917, "n_part": 89263, "n_signals": 261840, "p_big": 0.0143, "participation": 0.3409, "se": 0.03964503495039508}} |
| `arms.M.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.8626396639531304, "judged": true, "lo": -2.1148991290048156, "n_clusters": 17146, "point": -1.9932069991423131, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 1.1938387517370688, "judged": true, "lo": 1.0039190810534186, "n_clusters": 26465, "point": 1.0997830776253186, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -1.1188209371958653, "judged": true, "lo": -1.6197072184876502, "n_clusters": 10363, "point": -1.3741345196557024, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.S1.C1` | true |
| `arms.S1.C2` | false |
| `arms.S1.C3` | false |
| `arms.S1.merged_delta` | -0.09307276388189391 |
| `arms.S1.role` | "descriptive" |
| `arms.S1.windows` | {"mining_a": {"delta": 0.012442153678041884, "hi": 0.14628454909418717, "lo": -0.1209860583460545, "margin": 0.06795072336119296, "margin_b0": 0.04196194819818544, "margin_delta": 0.025988775163007516, "margin_hi": 0.034287922334158595, "margin_lo": 0.018012399986786387, "mean": 0.6469, "mean_b0": 0.6344, "n_clusters_part": 42256, "n_part": 64074, "n_signals": 175276, "p_big": 0.0371, "participation": 0.3656, "se": 0.06763280296019485}, "mining_b": {"delta": -0.1637045722008494, "hi": -0.09202301150287329, "lo": -0.2409591654591277, "margin": -0.0367748110624314, "margin_b0": 0.0024286828586800313, "margin_delta": -0.03920349392111143, "margin_hi": -0.032220470824568394, "margin_lo": -0.047255578451915324, "mean": -0.1315, "mean_b0": 0.0322, "n_clusters_part": 53917, "n_part": 89263, "n_signals": 261840, "p_big": 0.0147, "participation": 0.3409, "se": 0.038726847550760696}} |
| `arms.S1.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.8385944706157644, "judged": true, "lo": -2.08728965159393, "n_clusters": 17146, "point": -1.967531024817976, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 1.1839168438044478, "judged": true, "lo": 0.9966606987224856, "n_clusters": 26465, "point": 1.091831131347654, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -1.1280654303617685, "judged": true, "lo": -1.622539356758218, "n_clusters": 10363, "point": -1.377763357921718, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.S2.C1` | true |
| `arms.S2.C2` | false |
| `arms.S2.C3` | false |
| `arms.S2.merged_delta` | -0.09248746542158638 |
| `arms.S2.role` | "descriptive" |
| `arms.S2.windows` | {"mining_a": {"delta": 0.004071769578247173, "hi": 0.13976234684480032, "lo": -0.1261296474378398, "margin": 0.054383368061504914, "margin_b0": 0.04196194819818544, "margin_delta": 0.012421419863319474, "margin_hi": 0.020434795668315183, "margin_lo": 0.004359027278402694, "mean": 0.6385, "mean_b0": 0.6344, "n_clusters_part": 42256, "n_part": 64074, "n_signals": 175276, "p_big": 0.0363, "participation": 0.3656, "se": 0.06866188724544449}, "mining_b": {"delta": -0.15712432943713334, "hi": -0.08032352533130455, "lo": -0.23527324319306225, "margin": -0.02762256306801464, "margin_b0": 0.0024286828586800313, "margin_delta": -0.03005124592669467, "margin_hi": -0.023416128245779516, "margin_lo": -0.037041456971245626, "mean": -0.1249, "mean_b0": 0.0322, "n_clusters_part": 53917, "n_part": 89263, "n_signals": 261840, "p_big": 0.0138, "participation": 0.3409, "se": 0.040321354700938006}} |
| `arms.S2.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.857075511089871, "judged": true, "lo": -2.1096446803614493, "n_clusters": 17146, "point": -1.9884729826152343, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 1.2063930096687303, "judged": true, "lo": 1.0159671661292176, "n_clusters": 26465, "point": 1.1136687686250448, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -1.1240050549073632, "judged": true, "lo": -1.6251545770359952, "n_clusters": 10363, "point": -1.3766538538863498, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `arms.S3.C1` | true |
| `arms.S3.C2` | false |
| `arms.S3.C3` | false |
| `arms.S3.merged_delta` | -0.12183705121810379 |
| `arms.S3.role` | "descriptive" |
| `arms.S3.windows` | {"mining_a": {"delta": 0.2391992225299353, "hi": 0.373777845217175, "lo": 0.10239760468074363, "margin": 0.09405971436415352, "margin_b0": 0.04196194819818544, "margin_delta": 0.052097766165968076, "margin_hi": 0.06119916012683292, "margin_lo": 0.04274787266350488, "mean": 0.8736, "mean_b0": 0.6344, "n_clusters_part": 42256, "n_part": 64074, "n_signals": 175276, "p_big": 0.0569, "participation": 0.3656, "se": 0.07061562168644502}, "mining_b": {"delta": -0.36351515203333945, "hi": -0.2846977354916805, "lo": -0.44088824967078083, "margin": -0.08010293981083919, "margin_b0": 0.0024286828586800313, "margin_delta": -0.08253162266951922, "margin_hi": -0.07506124654677662, "margin_lo": -0.09039519148195647, "mean": -0.3313, "mean_b0": 0.0322, "n_clusters_part": 53917, "n_part": 89263, "n_signals": 261840, "p_big": 0.0218, "participation": 0.3409, "se": 0.04054181053547997}} |
| `arms.S3.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 3, "ok": false, "reversed_years": [2022, 2024], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -1.9540579213794853, "judged": true, "lo": -2.201231421712706, "n_clusters": 17146, "point": -2.0824715401632483, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": 0.8995793051739779, "judged": true, "lo": 0.7112387902410702, "n_clusters": 26465, "point": 0.8094345522869381, "same_direction": true, "significantly_reversed": false}, "2024": {"hi": -1.1951914915268325, "judged": true, "lo": -1.6836740133017833, "n_clusters": 10363, "point": -1.441739415906621, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": null, "judged": false, "lo": null, "n_clusters": 0, "point": null, "same_direction": null, "significantly_reversed": false}}} |
| `cache` | {"built_at": "2026-12-16T19:11:11.677288+08:00", "code_sha": "d751956f38cbca97", "splice": {"cover_rate": 0.0, "match_rate": 0.98453, "n_agree": 401312, "n_compared": 407616, "n_cover_base": 5117, "n_covered": 0, "pass": false, "rule": "比对根数 ≥10000 且 OHLC 差 ≤0.0101 的一致率 ≥0.99，且 2024-12 有 WDZ 数据的个股中 lc5 首日 ≤20250102 的比例 ≥0.9"}} |
| `cost_sensitivity` | {"base_bps": 25.0, "deltas": {"D1_vs_B0_mining_a": {"base": -0.30076, "flip": false, "side": -0.14215}, "D1_vs_B0_mining_b": {"base": 0.05849, "flip": false, "side": 0.22326}, "D2_vs_B0_mining_a": {"base": 0.78744, "flip": false, "side": 0.74749}, "D2_vs_B0_mining_b": {"base": -0.51144, "flip": false, "side": -0.53852}, "M_vs_B0_mining_a": {"base": -0.00186, "flip": true, "side": 0.1522}, "M_vs_B0_mining_b": {"base": -0.16575, "flip": false, "side": -0.00375}, "S1_vs_B0_mining_a": {"base": 0.01244, "flip": false, "side": 0.16461}, "S1_vs_B0_mining_b": {"base": -0.1637, "flip": false, "side": -0.00378}, "S2_vs_B0_mining_a": {"base": 0.00407, "flip": false, "side": 0.16288}, "S2_vs_B0_mining_b": {"base": -0.15712, "flip": true, "side": 0.01181}, "S3_vs_B0_mining_a": {"base": 0.2392, "flip": false, "side": 0.34571}, "S3_vs_B0_mining_b": {"base": -0.36352, "flip": false, "side": -0.24244}}, "side_bps": 50.0} |
| `criteria_version` | "v0.693" |
| `describe_M` | {"mining_a": {"abandoned_b0_mean": -1.2224, "adds_mean": 1.0996, "capture_median": -0.2667, "exit_reasons": {"loss": 4394, "n_low": 9283, "profit_to_loss": 50397}, "hold_bars_mean": 47.4442, "mae_mean": -0.0189, "mfe_mean": 0.1151, "next_open_delta_vs_b0_entered": -2.1853, "outcomes": {"entry": 64074, "new_low": 62916, "pressure": 48168, "timeout": 118}, "wait_mean": 3.7517}, "mining_b": {"abandoned_b0_mean": -1.6324, "adds_mean": 1.065, "capture_median": -0.2569, "exit_reasons": {"loss": 6046, "n_low": 15217, "profit_to_loss": 68000}, "hold_bars_mean": 44.2686, "mae_mean": -0.0189, "mfe_mean": 0.0697, "next_open_delta_vs_b0_entered": -3.6281, "outcomes": {"entry": 89263, "new_low": 100571, "pressure": 71866, "timeout": 140}, "wait_mean": 3.0648}} |
| `drops` | {"mining_a.b0_unfilled": 0, "mining_a.edge": 12104, "mining_a.gap": 9166, "mining_a.no_minute": 2482, "mining_a.no_warm": 19, "mining_b.b0_unfilled": 0, "mining_b.edge": 17180, "mining_b.gap": 0, "mining_b.no_minute": 462, "mining_b.no_warm": 0} |
| `n_codes_excluded_bj` | 360 |
| `n_signals` | {"mining_a": 175276, "mining_b": 261840} |
| `power` | {"mining_a": {"mde_pp": 0.198, "n_signals": 175276, "se_pp": 0.0707}, "mining_b": {"mde_pp": 0.111, "n_signals": 261840, "se_pp": 0.0396}} |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\right_side_60m_study.py --warm-procs 4 --tag r55_v1" |
| `provenance.data_last_date` | "2024-09-30" |
| `provenance.git_dirty` | true |
| `provenance.git_sha` | "9e8d159f3b" |
| `provenance.n_codes` | 5589 |
| `provenance.universe_rule` | "ashare_full_asof" |
| `provenance.universe_sha256` | "458268848aa9aeb3" |
| `segments` | {"mining_a": ["2000-01-01", "2016-12-31"], "mining_b": ["2022-01-01", "2024-12-31"]} |
| `verdicts` | {"M": "falsified"} |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
<!-- /digest -->


<!-- digest:results/R55/m60_v1.json -->
**跑数摘要** `m60_v1`（kind=minute60_cache，产物 `minute60_cache__m60_v1.json` sha256 `b6ba8f9f730c9265`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `code_sha` | "d751956f38cbca97" |
| `generated_at` | "2026-12-16T19:11:11.677288+08:00" |
| `n_files` | {"mining_a": 56, "mining_b": 37} |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\minute60_cache.py --wdz-root artifacts/cache/wdz_history --sky-file artifacts/cache/wdz_converter/modern_bundle/wdz_session_sky.local.txt --tdx-root E:\\new_tdx64 --procs 4 --tag m60_v1" |
| `provenance.data_last_date` | "2024-12-31" |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "9e8d159f3b" |
| `provenance.n_codes` | null |
| `provenance.universe_rule` | null |
| `provenance.universe_sha256` | null |
| `segments` | {"mining_a": {"lc5": false, "n_bars": 27439909, "n_short_bars": 441709, "n_symbols": 3210, "range": [20000101, 20161231]}, "mining_b": {"lc5": false, "n_bars": 14352828, "n_short_bars": 0, "n_symbols": 5259, "range": [20220101, 20241231]}} |
| `skipped_files` | [] |
| `splice` | {"cover_rate": 0.0, "match_rate": 0.98453, "n_agree": 401312, "n_compared": 407616, "n_cover_base": 5117, "n_covered": 0, "pass": false, "rule": "比对根数 ≥10000 且 OHLC 差 ≤0.0101 的一致率 ≥0.99，且 2024-12 有 WDZ 数据的个股中 lc5 首日 ≤20250102 的比例 ≥0.9"} |
<!-- /digest -->


<!-- digest:results/R55/wdz_cov_v1.json -->
**跑数摘要** `wdz_cov_v1`（kind=wdz_coverage，产物 `wdz_coverage__wdz_cov_v1.json` sha256 `302f2723b6187145`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `errors` | [] |
| `generated_at` | "2026-12-16T15:32:05.508578+08:00" |
| `holdout_month` | "202609" |
| `n_files` | 165 |
| `n_scanned` | 165 |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\wdz_coverage.py --wdz-root artifacts/cache/wdz_history --sky-file artifacts/cache/wdz_converter/modern_bundle/wdz_session_sky.local.txt --tdx-root E:\\new_tdx64 --tag wdz_cov_v1" |
| `provenance.data_last_date` | "2025-06-30" |
| `provenance.git_dirty` | false |
| `provenance.git_sha` | "e4817ab7a7" |
| `provenance.n_codes` | null |
| `provenance.universe_rule` | null |
| `provenance.universe_sha256` | null |
| `segments` | {"judgment": {"full_years": 5, "n_wdz_max": 4618, "n_wdz_min": 3465, "ratio_max": 1.0, "ratio_min": 0.9826, "years_total": 5, "years_with_data": 5}, "mining_a": {"full_years": 17, "n_wdz_max": 3033, "n_wdz_min": 1060, "ratio_max": 0.999, "ratio_min": 0.9965, "years_total": 17, "years_with_data": 17}, "mining_b": {"full_years": 3, "n_wdz_max": 5169, "n_wdz_min": 4946, "ratio_max": 0.9673, "ratio_min": 0.9387, "years_total": 5, "years_with_data": 4}} |
| `yearly` | [{"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 862, "n_vipdoc": 865, "n_wdz": 1060, "n_wdz_only": 198, "ratio": 0.9965, "year": 2000}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 934, "n_vipdoc": 937, "n_wdz": 1144, "n_wdz_only": 210, "ratio": 0.9968, "year": 2001}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 998, "n_vipdoc": 1001, "n_wdz": 1211, "n_wdz_only": 213, "ratio": 0.997, "year": 2002}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1061, "n_vipdoc": 1064, "n_wdz": 1415, "n_wdz_only": 354, "ratio": 0.9972, "year": 2003}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1154, "n_vipdoc": 1157, "n_wdz": 1416, "n_wdz_only": 262, "ratio": 0.9974, "year": 2004}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1168, "n_vipdoc": 1171, "n_wdz": 1365, "n_wdz_only": 197, "ratio": 0.9974, "year": 2005}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1229, "n_vipdoc": 1232, "n_wdz": 1418, "n_wdz_only": 189, "ratio": 0.9976, "year": 2006}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1341, "n_vipdoc": 1344, "n_wdz": 1516, "n_wdz_only": 175, "ratio": 0.9978, "year": 2007}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1407, "n_vipdoc": 1410, "n_wdz": 1576, "n_wdz_only": 169, "ratio": 0.9979, "year": 2008}, {"missing_examples": ["SH601607", "SZ001872", "SZ001914"], "months": 12, "n_both": 1500, "n_vipdoc": 1503, "n_wdz": 1679, "n_wdz_only": 179, "ratio": 0.998, "year": 2009}, {"missing_examples": ["SZ001872", "SZ001914"], "months": 12, "n_both": 1820, "n_vipdoc": 1822, "n_wdz": 2020, "n_wdz_only": 200, "ratio": 0.9989, "year": 2010}, {"missing_examples": ["SZ001872", "SZ001914"], "months": 12, "n_both": 2086, "n_vipdoc": 2088, "n_wdz": 2301, "n_wdz_only": 215, "ratio": 0.999, "year": 2011}, {"missing_examples": ["SH601360", "SZ001872", "SZ001914"], "months": 12, "n_both": 2228, "n_vipdoc": 2231, "n_wdz": 2456, "n_wdz_only": 228, "ratio": 0.9987, "year": 2012}, {"missing_examples": ["SH601360", "SZ001872", "SZ001914"], "months": 12, "n_both": 2243, "n_vipdoc": 2246, "n_wdz": 2470, "n_wdz_only": 227, "ratio": 0.9987, "year": 2013}, {"missing_examples": ["SH601360", "SZ001872", "SZ001914"], "months": 12, "n_both": 2360, "n_vipdoc": 2363, "n_wdz": 2592, "n_wdz_only": 232, "ratio": 0.9987, "year": 2014}, {"missing_examples": ["SH601360", "SZ001872", "SZ001914"], "months": 12, "n_both": 2574, "n_vipdoc": 2577, "n_wdz": 2811, "n_wdz_only": 237, "ratio": 0.9988, "year": 2015}, {"missing_examples": ["SH601360", "SZ001872", "SZ001914"], "months": 12, "n_both": 2800, "n_vipdoc": 2803, "n_wdz": 3033, "n_wdz_only": 233, "ratio": 0.9989, "year": 2016}, {"missing_examples": ["SH601360", "SZ001872", "SZ001914"], "months": 12, "n_both": 3228, "n_vipdoc": 3231, "n_wdz": 3465, "n_wdz_only": 237, "ratio": 0.9991, "year": 2017}, {"missing_examples": ["SZ001914"], "months": 12, "n_both": 3335, "n_vipdoc": 3336, "n_wdz": 3570, "n_wdz_only": 235, "ratio": 0.9997, "year": 2018}, {"missing_examples": [], "months": 12, "n_both": 3538, "n_vipdoc": 3538, "n_wdz": 3767, "n_wdz_only": 229, "ratio": 1.0, "year": 2019}, {"missing_examples": ["BJ920000", "BJ920010", "BJ920021", "BJ920030", "BJ920047", "BJ920149", "BJ920163", "BJ920167", "BJ920184", "BJ920185"], "months": 12, "n_both": 3932, "n_vipdoc": 3970, "n_wdz": 4153, "n_wdz_only": 221, "ratio": 0.9904, "year": 2020}, {"missing_examples": ["BJ920000", "BJ920010", "BJ920021", "BJ920030", "BJ920039", "BJ920047", "BJ920077", "BJ920089", "BJ920090", "BJ920092"], "months": 12, "n_both": 4413, "n_vipdoc": 4491, "n_wdz": 4618, "n_wdz_only": 205, "ratio": 0.9826, "year": 2021}, {"missing_examples": ["BJ920000", "BJ920001", "BJ920010", "BJ920014", "BJ920021", "BJ920030", "BJ920033", "BJ920039", "BJ920046", "BJ920047"], "months": 12, "n_both": 4758, "n_vipdoc": 4919, "n_wdz": 4946, "n_wdz_only": 188, "ratio": 0.9673, "year": 2022}, {"missing_examples": ["BJ920000", "BJ920001", "BJ920006", "BJ920010", "BJ920014", "BJ920017", "BJ920021", "BJ920023", "BJ920026", "BJ920030"], "months": 12, "n_both": 4994, "n_vipdoc": 5232, "n_wdz": 5140, "n_wdz_only": 146, "ratio": 0.9545, "year": 2023}, {"missing_examples": ["BJ920000", "BJ920001", "BJ920002", "BJ920006", "BJ920008", "BJ920010", "BJ920014", "BJ920016", "BJ920017", "BJ920019"], "months": 12, "n_both": 5071, "n_vipdoc": 5332, "n_wdz": 5169, "n_wdz_only": 98, "ratio": 0.9511, "year": 2024}, {"missing_examples": ["BJ920000", "BJ920001", "BJ920002", "BJ920003", "BJ920005", "BJ920006", "BJ920007", "BJ920008", "BJ920009", "BJ920010"], "months": 1, "n_both": 5114, "n_vipdoc": 5448, "n_wdz": 5147, "n_wdz_only": 33, "ratio": 0.9387, "year": 2025}] |
<!-- /digest -->


<!-- digest:results/R55/r55_calib_v1.json -->
**跑数摘要** `r55_calib_v1`（kind=minute60_probe，产物 `minute60_probe__r55_calib_v1.json` sha256 `363757c3017832aa`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `cases` | "见子表 cases（8 行）" |
| `counts` | {"bars_5m": 17232, "bars_60m": 1436, "boundary": 4, "files": 6, "hit": 4, "symbols": 6} |
| `gallery` | "artifacts\\reports\\calibration\\minute60__r55_calib_v1\\index.html" |
| `generated_at` | "2026-12-15T23:57:10.671876+08:00" |
| `provenance.cmdline` | "C:\\Users\\gh\\.openclaw-tdxclaw\\workspace\\strategy_team\\src\\custos\\research\\minute60_probe.py --sky-file artifacts/cache/wdz_converter/modern_bundle/wdz_session_sky.local.txt --tag r55_calib_v1" |
| `provenance.data_last_date` | "2025-06-30" |
| `provenance.git_dirty` | true |
| `provenance.git_sha` | "e9ea6ecd2d" |
| `provenance.n_codes` | 6 |
| `provenance.universe_rule` | "codes_file" |
| `provenance.universe_sha256` | "2f01f395cecef008" |
| `samples` | "见子表 samples（21 行）" |

子表 `cases`：

| bbi | close | datetime | id | j | kind | next_bbi | next_close | pattern | sample | symbol |
|---|---|---|---|---|---|---|---|---|---|---|
| 18.1262 | 17.87 | "2015-06-18 14:00:00" | 1 | 11.37 | "hit" | 18.0648 | 17.73 | "BBI受压" | "2015-06" | "SH600000" |
| 8.2002 | 8.27 | "2024-06-27 11:30:00" | 2 | 80.45 | "hit" | 8.2034 | 8.22 | "上穿站稳" | "2024-06" | "SH600000" |
| 186.4865 | 187.71 | "2024-06-24 10:30:00" | 3 | 60.38 | "hit" | 186.6829 | 187.13 | "上穿站稳" | "2024-06" | "SZ300750" |
| 241.8258 | 247.56 | "2025-06-24 10:30:00" | 4 | 88.0 | "hit" | 242.5534 | 245.06 | "上穿站稳" | "2025-06" | "SZ300750" |
| 18.1751 | 18.2 | "2015-06-18 11:30:00" | 5 | 19.54 | "boundary" | 18.1262 | 17.87 | "上穿后未站稳" | "2015-06" | "SH600000" |
| 8.1776 | 8.2 | "2024-06-21 14:00:00" | 6 | 40.4 | "boundary" | 8.178 | 8.17 | "上穿后未站稳" | "2024-06" | "SH600000" |
| 189.4734 | 185.6 | "2024-06-12 15:00:00" | 7 | 9.64 | "boundary" | 189.3491 | 188.04 | "BBI受压边界" | "2024-06" | "SZ300750" |
| 247.1122 | 247.4 | "2025-06-17 11:30:00" | 8 | 35.39 | "boundary" | 247.0607 | 246.86 | "上穿后未站稳" | "2025-06" | "SZ300750" |

子表 `samples`：

| adjust | adjust_events | bars_5m | bars_60m | first | last | sample | symbol |
|---|---|---|---|---|---|---|---|
| "qfq" | 0 | 672 | 56 | "2015-06-01 09:35:00" | "2015-06-30 15:00:00" | "2015-06" | "SH600000" |
| "qfq" | 0 | 288 | 24 | "2016-02-01 09:35:00" | "2016-02-15 15:00:00" | "2016-02" | "SH600000" |
| "qfq" | 0 | 720 | 60 | "2016-03-11 09:35:00" | "2016-03-31 15:00:00" | "2016-03" | "SH600000" |
| "qfq" | 0 | 720 | 60 | "2024-02-01 09:35:00" | "2024-02-29 15:00:00" | "2024-02" | "SH600000" |
| "qfq" | 0 | 720 | 60 | "2024-02-01 09:35:00" | "2024-02-29 15:00:00" | "2024-02" | "SH600036" |
| "qfq" | 0 | 720 | 60 | "2024-02-01 09:35:00" | "2024-02-29 15:00:00" | "2024-02" | "SH600519" |
| "qfq" | 0 | 720 | 60 | "2024-02-01 09:35:00" | "2024-02-29 15:00:00" | "2024-02" | "SH601318" |
| "qfq" | 0 | 720 | 60 | "2024-02-01 09:35:00" | "2024-02-29 15:00:00" | "2024-02" | "SZ000001" |
| "qfq" | 0 | 720 | 60 | "2024-02-01 09:35:00" | "2024-02-29 15:00:00" | "2024-02" | "SZ300750" |
| "qfq" | 0 | 912 | 76 | "2024-06-03 09:35:00" | "2024-06-28 15:00:00" | "2024-06" | "SH600000" |
| "qfq" | 0 | 912 | 76 | "2024-06-03 09:35:00" | "2024-06-28 15:00:00" | "2024-06" | "SH600036" |
| "qfq" | 1 | 912 | 76 | "2024-06-03 09:35:00" | "2024-06-28 15:00:00" | "2024-06" | "SH600519" |
| "qfq" | 0 | 912 | 76 | "2024-06-03 09:35:00" | "2024-06-28 15:00:00" | "2024-06" | "SH601318" |
| "qfq" | 0 | 912 | 76 | "2024-06-03 09:35:00" | "2024-06-28 15:00:00" | "2024-06" | "SZ000001" |
| "qfq" | 0 | 912 | 76 | "2024-06-03 09:35:00" | "2024-06-28 15:00:00" | "2024-06" | "SZ300750" |
| "qfq" | 0 | 960 | 80 | "2025-06-03 09:35:00" | "2025-06-30 15:00:00" | "2025-06" | "SH600000" |
| "qfq" | 0 | 960 | 80 | "2025-06-03 09:35:00" | "2025-06-30 15:00:00" | "2025-06" | "SH600036" |
| "qfq" | 1 | 960 | 80 | "2025-06-03 09:35:00" | "2025-06-30 15:00:00" | "2025-06" | "SH600519" |
| "qfq" | 1 | 960 | 80 | "2025-06-03 09:35:00" | "2025-06-30 15:00:00" | "2025-06" | "SH601318" |
| "qfq" | 0 | 960 | 80 | "2025-06-03 09:35:00" | "2025-06-30 15:00:00" | "2025-06" | "SZ000001" |
| "qfq" | 0 | 960 | 80 | "2025-06-03 09:35:00" | "2025-06-30 15:00:00" | "2025-06" | "SZ300750" |
<!-- /digest -->
