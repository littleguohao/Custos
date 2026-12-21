# 每日选股 Screening 链工作流

日期：2026-07-21
状态：已重建（v1，确定性脚本，LLM 不参与判断）

## 链路

```
全A股(~5500)
  → [1] 公式初筛  src/custos/pipeline/screening/formula_screen.py
        TQ formula_process_mul_xg 批量跑注册公式 → data/screening/{date}_formula_hits.json
  → [2] 充实+模式识别  src/custos/pipeline/screening/enrich_candidates.py
        本地日线算 BBI/日J/量比/20日相对强度；硬排除 → data/screening/{date}_candidates_enriched.json
  → [3] 板块过滤+打分  src/custos/pipeline/screening/score_candidates.py
        sector_state + 0AMV 共振矩阵打分分层 A/B/C/D → data/stock_pool/{date}_stock_pool.json
  → [4] 渲染备选表格  src/custos/pipeline/screening/candidate_table.py
        → artifacts/reports/daily/{date}/{date}_1800_candidate_table.md（日报证据层；2026-08-12 起按日期目录归档；2026-08-29 起文件名带 18:00 时点标记）
```

运行时点：18:00 独立链 `run_1800.py`，与两份日报（0905 / 1700）完全分离（🔄 1445 报告 v0.612 停用）。
它在 17:00 盘后复盘链之后运行，消费其产出的当日 `sector_state.json`、
`risk_decision.json` 和已刷新的 EOD K线。四个阶段全部 best-effort：
TdxW 未运行或任一阶段失败时整链干净降级（status=unavailable / partial），
不报错、run log 记为 `degraded`。

## 各段规则要点

### [1] 公式初筛

- 公式注册表：`governance/contracts/SCREEN_FORMULA_REGISTRY.json`。**只能引用客户端
  已存在的公式名**（系统公式或用户预建公式），不能跑任意表达式（实测
  ErrorId=9）。当前启用：KDJ_J_LOW（用户自建 `J小于13`，B1 回调型初筛，
  2026-07-22 接入；同日用户决策停用 UPN_3/MA_BUY 等非 B1 动量/趋势公式）。
- **自选池通道**（`manual_pools`）：用户在通达信客户端手工维护的备选池，经
  `src/custos/pipeline/screening/manual_pools.py` 读取 `T0002/blocknew/*.blk`
  （本地文件，TdxW 离线也可用），以 `category=manual_pool` 伪公式条目与公式命中并集进入 [2]。
  当前启用老登（`POOL_LAODENG`）、科技（`POOL_KEJI`）、医药（`POOL_YIYAO`）三池（v0.581），
  旧震荡池不再启用。池子增删股票只需在客户端操作，次日自动生效；新增池子在注册表
  `manual_pools` 加一条（block_name 为客户端板块中文名）。
- 股票池：全 A 含北交所（2026-09-19 v0.257 owner 拍板放开；exclude_bj 开关关闭；ST、上市天数在 [2] 过滤）。v0.610 起个股 / 交易所识别统一走 `code_utils.is_ashare_stock` / `market_of`，880 / 881 板块指数不得按 8 前缀误放；689 CDR 维持原排除口径。
- 单公式超时 15s；连续 2 个公式失败熔断，剩余标记 `circuit_open_skipped`。
- 命中判定：返回的按股按日 0/1 序列，最后一个元素（最新交易日）为 '1'。
- **注意**：`formula_get_all` 已两次打挂 TQ 服务（2026-07-20 / 07-22），
  禁止使用；核对公式名用 `formula_process_mul_xg` 小参数试跑（ErrorId=9
  为安全报错）。

### [2] 充实 + 模式识别

确定性指标（本地 vipdoc 日线）：BBI=(MA3+MA6+MA12+MA24)/4 与偏离、
日 J(KDJ 9,3,3)、量比（当日量/前5日均量）与 20 日量分位、20 日相对强度
（个股20日涨幅 − 上证指数999999 20日涨幅）。🔄 原「建议止损位（近10日最低价）」v0.528 起退出 live（owner 2026-11-16：live 止损以买入价固定 7% 为准）。

模式标签（每个标签的实际数值随 candidates 落盘）：

| 标签 | 规则 |
|---|---|
| bbi_above | 收盘价 >= BBI |
| j_low | 日 J < 13 |
| volume_contraction | 量比 <= 50% 且 20 日量分位 <= 10% |
| reversal_k_candidate | j_low + volume_contraction + 涨跌幅∈[-2%,+2%] + 振幅<=7%（四项同时） |
| relative_strength_strong | 20 日相对强度 >= +3pp |

硬排除：名称含 ST、停牌（无当日 K 线）、上市不足 60 天、risk_decision
高优先级股、北交所。已持仓股打 `is_holding` 标记但不剔除。

**J<13 硬门槛**（2026-07-22 用户决策，`universe.j_low_required` 默认 true）：
全通道候选（公式与自选池一视同仁）必须日 J<13，J 不可计算视同不满足；
在 J<13 基础上用 `perfect_b1_fit`（0-8 梯度：J 深度/回踩贴线/缩量程度/
MACD 零轴上/DKS 上行，阈值见 enrich 顶部待回测常量）给贴合度分，
越符合 good_b1 完美图形分数越高。

板块归属（候选侧）：**人工主题映射链已废弃**（v0.156，owner 拍板 2026-08-28：
板块归属全部去掉人工判断、唯一逻辑=走势贴合 60 日日收益相关）。原「miscinfo
概念标签 × 各主题 `semantic_tags` 双向子串匹配 + 880 成分股反查兜底」
（`build_stock_theme_map`，主题定义来自已删除的 `sector_code_map.json`）
整段移除。候选落盘的 `theme_id`/`sector`/`sector_source` 契约键保留但恒为
空/「未知」；「板块」展示列以 TDX 官方细分行业（881xxx，`industry` 字段）
为准。miscinfo 概念标签数据源（原 `concept_tags.py`）已整体删除（v0.157，
owner 拍板：无在链消费方）。

### [3] 个股量价分层 + 板块提示

**2026-07-23 重构（用户决策）**：分层 A/B/C/D 由**个股自身**定夺，**板块不再封顶**
——很多强势个股不跟原板块走，仅因板块弱把走势好的个股打到 D 得不偿失。

**v0.529（owner 2026-11-16，TODO #124）起分层改为 B1 规则判定**，原「技术结构 × 资金意图」矩阵已撤（🔄 下方矩阵仅留档）：

- **状态 `b1_status`**（`score_candidates._b1_status`，候选表「状态」列）：
  可买 = 0AMV 做多 ∧ 日 J<13 ∧ QSX>DKX ∧ 无风控否决；待0AMV做多 = 日 J<13 ∧ QSX>DKX ∧ 无否决，仅缺 0AMV；
  观察价位 = 其他日 J<13 ∧ 无否决（含 QSX≤DKX，无论 0AMV 状态）；受限 = B1 点但被风控否决；其余 `-`。
  🔄 v0.529 原先把所有「J<13 + 无否决 + 0AMV 非做多」都放进等待区，QSX≤DKX 也混入；v0.697（owner 2026-12-17）改为 QSX>DKX 才进等待区。
- **bucket**：base = A（J<13 ∧ QSX>DKX）/ B（J<13）/ D（非 B1 点），再经风控封顶（只降不升）；next_step 由 bucket 定。
- 技术分（`technical_score`，八段累加，权重在 registry `scoring.weights`）**不进分层**，只作展示与同状态内排序；**未校准**（R19 / R42 证排序无效）。

🔄 已失效的旧矩阵（v0.528 及以前，勿照做）：base bucket ＝ 技术结构 × 资金意图（均为个股维度）：

| 技术结构\资金意图 | 强 | 中 | 弱 |
|---|---|---|---|
| 强 | A | B | C |
| 中 | B | C | D |
| 弱 | C | D | D |

- （旧）技术结构 = `technical_score` 分级（强>=60 / 中30-59 / 弱<30）。v0.529 起不再用于分层。

  ⚠️ **v0.50（2026-08-13，#37 阶段 A，owner 拍板）：s_shape 已移出分层**。
  此前 `technical_score` 主路径是 S**（阈值 65/40，与 patterns 路径的 60/30 两套
  口径并存）；R2 已证 S_shape 无 alpha（见下「2026-07-23 全市场回测结论」）
  ⇒ 现统一为 patterns 累加单一路径（60/30）。s_shape 降为**展示/证据列**：
  s_star/suggestion 仍随候选落盘、candidate_table 有 S** 列，但不驱动分层/
  排序/可见性。s_shape.py 的因子实现与校准说明保留备查（见下），定性为
  描述性排序辅助。

  > `S_shape(0-100)` = 压缩/收敛(0-20) + 枢轴邻近/突破(0-15) + 量(20/60日&斜率)(0-20)
  > + 口袋妖怪(0-15) + 上方套牢供给(0-10) + 均线结构(0-10) + 事件风险(0-10，个股新闻未接入→中性占位)；
  > `S**` = clamp(S_shape + Δ催化(0-10) − P惩罚(放量阴线 −15/−10/−5，前高近则减半), 0, 100)。
  > （v0.50 起仅为展示列口径，不再参与分层。）

  > **2026-07-23 全市场回测结论**：`--universe-local` 全市场样本(覆盖率~100%)下，突破式 S_shape 及其
  > 反转(invert)在 J<13 短周期**均无稳定 alpha**(门槛扫描平坦、胜率~47%)；小样本的"60-70甜点区/invert胜出"
  > 主要是幸存者偏差。故 **S_shape 定性为描述性排序辅助，不作买入 alpha**；`s_reversal` 仅回测对照、不上线。
  > 真正的边际在**纪律正确性**(N型/0AMV/止损/修复确认/仓位) 与**正交数据维度**，而非继续磨量价打分。

- **正交因子（方向A，非量价形态）**：
  - **流动性**（`enrich.check_liquidity`）：近 20 日均成交额(亿元)。低于 `LIQUIDITY_FLOOR_YI` 打
    `low_liquidity`；是否封顶 C 由 `scoring.cap_rules.liquidity_floor` 控制(默认关，仅 flag)。
  - **资金流向**（`enrich.load_fund_flow`/`fund_flow_of`，读 `collect_fund_flow` 的
    `{date}_fund_flow_rank.json`）：个股在主力净流入榜且净流入为正 → 计入
    `capital_intent`(资金意图轴，正交于量价)；板块净流入自 v0.80 起仅展示、不再计分。文件缺失干净降级。
    **多日累计**：`fund_flow.cumulative_days`(默认1)>1 时累加最近N个每日快照的主力净流入(单日噪声大、多日更稳)。
  - **财务维度（脚手架，默认关）**：`src/custos/pipeline/screening/financials.py` 用 mootdx Affair 财务表做
    CZ §四抄底三条件代理。列名关键词自动映射(`auto_colmap`)+ `registry.financials.columns` 按字段覆盖，
    `--inspect` 可验证最终映射与抽样。已校准映射：net_profit=`五、净利润`、revenue=`营业总收入(单季度)(万元)`、
    net_profit_yoy=`扣非净利润同比(%)`、roe=`加权净资产收益率`、code=行索引。`dixi_proxy` 优雅降级：
    季报期现金流量表常缺失→`real_earnings_cashflow` 需净利+现金流同为正才成立，但 `net_profit_positive`/
    `roe_positive`/`perf_surge_ge_100` 仍独立可用(需完整现金流可用年报 report_period)。
    `financials.enabled=false` 默认关，只证据层落盘、不驱动分层。
- **因子 lift 验证**（`backtest_factors.py --factor-field <名>`）：把任意数值字段(如 `c_liquidity`)按分位
  分组看前向胜率/收益，验证是否有 lift。**流动性可历史回测**；**资金流无历史存档(只有每日快照)，只能前向验证**。
- 🔄 资金意图（v0.529 起不进分层，只落盘；候选表资金意图列已删）= `capital_intent_strength`（B1点火 0，v0.636 退役；知行多头且沿短线上行、20日相对强度强、
  龙头量能、底部巨量、量能持续=主线确认、回调缩量、个股主力净流入在榜且为正各 +2；放量点火、反转K各 +1；
  ≥5 强 / ≥2 中 / 否则弱）。仅正向计"资金在进"，派发/顶背离由风控 cap 否决；实际权重以 registry 的 ci_* 为准。

**板块降为提示**（不封顶、不进总分）：

- v0.50（#37 阶段 A）：总分 = 技术分（原 0.6×技术 + 0.4×板块分 + 共振调整的
  混合公式已废）；板块分与共振度仍落盘展示（sector_heat_filter / resonance /
  score_detail），不驱动分层、排序、可见性。
- 定 trade_style：主升/修复→`波段`；震荡/分歧→`波段(谨慎)`；退潮/未知→`短线(交易性)`。

**仍保留的风控/回避硬否决**（与"板块弱"无关）：

- 0AMV 空头 → 封顶 B 且 next_step=observe_price（状态显示「待0AMV做多」）。
- **风控否决（状态 = 受限）**：主力出货 high → D；MACD 三打白骨精 → 封顶 C。🔄 冲刺波首个 B1 → 封顶 B：v0.649（owner 2026-12-03）改为只提醒（`cap_rules.sprint_wave` 关）。
- **只标记、不否决**：一波流（v0.561 起 v4：连续 / ≤10 根 / ≥50%，风险标记 `one_wave`「一波流（提醒）」；v0.555~ 的 v3 口径 🔄 停用）；🔄 疑似一波流 / 非一波流撤销：owner 2026-11-17 封顶关、只提醒，v0.665（owner 2026-12-07）起提醒也去掉（与 ①② 顶部放量阴线、一波流 v4 重复），撤销只挡掉「非一波流确认 +5」；出货 watch（v0.530，技术分 −10 照旧）；MACD 顶背离（v0.61，技术分 −8）；MACD 过度伸展；
  量能撤退（v0.60 起封顶关闭，留 `main_force_retreat_cap_disabled`）；流动性偏低（`liquidity_floor` 默认关）。
- 🔄 已删：「无止损位 → 封顶 B」（v0.528，live 止损固定买入价 −7%）；CZ 回避名单 → D（v0.80）。
- 封顶开关见 `scoring.cap_rules`。一波流提醒 v0.561 起用 v4（只作提醒，`calibration_inventory.md`）；🔄 v3、非一波流 v2、五日战法 v2 旧候选已于 v0.626 删除。技术分「非一波流确认 +5」按现行 `check_non_one_wave`。

next_step（由封顶后的 bucket 定）：A→buy_review（v0.50：原 generate_buy_plan 是虚假承诺，BuyPlan 契约已删、
无组件生成买入计划），B→observe_price，C→long_term_track，D→avoid
（0AMV 空头一律 observe_price）。打分明细（score_detail；capital_intent_level 仍落盘但不进分层）
与 trade_style 随 StockPool 落盘可复盘。

### [4] 备选表格 + 日报

- `candidate_table.py` 渲染进 `artifacts/reports/daily/{date}/`。**v0.478（owner 2026-11-03）改版**：去掉 A/B/C/D
  四个分池表与得分 Top 5，全部候选并成**一张「📋 候选总表」**。现行（v0.668）：11 列
  代码 / 名称 / 板块 / 基本面 / 市值 / 技术分 / 状态 / 触发 / 证据标记 / 研究标注 / 风险（市值 = 既有 `financials.market_cap_yi` 总市值，单位亿元，只展示）；
  **按状态排序**（可买 → 待0AMV做多 → 观察价位 → 受限 → 其余），同状态内技术分降序、同分按代码（v0.698，owner 2026-12-17）；🔄 v0.687 板块分组撤销。技术分只影响阅读顺序，R56 对「按分选取」的负证据不变；今日信号一览的名单同序；
  状态 = `b1_status`，状态栏只显示 ✅可买 / ⏳待0AMV做多 / 👀观察价位 / 🔍受限，文字含义见文末图例；风险列中文显示（v0.542，`RISK_ZH`）；
  板块列带 🔥N（近 10 日进细分行业涨幅前十次数，`hot_sectors`）；证据标记列开头显示走势（如「上涨转下跌」）（v0.561，走势三态 v4，只展示）。文末「📖 列含义」（`COLUMN_LEGEND`，钉测要求覆盖全部列）。
  bucket / next_step 仍在 StockPool 产物里计算（下游契约不变），报告不按它分组。
  其余区块：0AMV 背景、全市场 J<13（v0.702，只描述：当日初筛 `J小于13` 命中只数 / 初筛宇宙及占比、近 250 份有效产物中按占比的名次；公式有错或部分批次失败 ⇒ unavailable，`formula_screen.breadth_lines`）、⭐ 今日信号一览（可买列名单；观察价位 / 待0AMV做多只给数量与总表入口，v0.698）、🔥 热门细分行业、📌 门内提醒。
  v0.580 起撤下「🏷️ 信号标注一览」；RD / SB 只在候选总表「研究标注」列展示，不重复列命中名单。
  v0.680（owner 2026-12-10）SB 改 v2：近 40 根内有异动（量 ≥ 前 20 日均量 3 倍、涨 ≥4%），异动收盘 ≤ 前 120 根最高收盘 ×1.02、异动前 60 根收盘区间宽 ≤50%，当根 J<13；🔄 原近 60 根、涨 ≥5%、不看位置。
  v0.681（owner 2026-12-11）证据标记列加「沙漏后B1(前N根)」：近 40 根内出现过「先收敛、后放量突破」且当根 J<13（`s_shape.detect_hourglass_then_b1`），只展示；S反转保留。
- `daily_report.py` 在"主线、机会与风险"节内追加"公式选股备选池"小节，
  只读 stock_pool.json；文件缺失显示"当日未运行选股链"，不影响报告生成。
  v0.52（#37 阶段 C）：**全量 A/B 展示**（原 top-10 截断删除）+ 证据列
  （ADX25/S**/资金意图/0AMV 状态）+ 回退旧期时打**过期警示**；排序语义
  如实标注「形态分层、未校准启发式、非 alpha 排序」。

## 策略对齐（B1/CZ）

2026-07-21 起，enrich 段新增对齐 `governance/strategy/b1/01_swing_rules.md`（B1）与
`governance/strategy/cz/01_cognition_framework.md`（CZ）的确定性检测器。全部只依赖本地 vipdoc
日线 OHLCV，不引入新数据源。**所有阈值集中在 `enrich_candidates.py` 顶部常量
并标注"待回测参数"**：策略原文要求阈值可配置、实际值随候选落盘，完成样本
回测前不得视为已校准。

### B1 类标签

| 标签 | 出处 | 口径 | 阈值（待回测参数） |
|---|---|---|---|
| wave_type | B1 §四.0 | 近60日"有效启动低点→阶段高点"拉升段三分类；优先级 sprint > rally > buildup（特征冲突取保守） | buildup 段涨幅25%-50%+启动段放量长阳（≥5%且量≥前5日均×1.5）；rally 二次启动（前段摆动≥15%）+段涨幅35%-50%；sprint（v0.649 v2）上涨段内 ≥2 连板（按代码前缀限幅）+段内最大 10 日涨幅≥25%+高点前后 2 根最大量≥段前 20 日均量×2+高点≥60 日线×1.3；🔄 原「近20日≥2次涨停+顶部量≥前5日均×1.5」 |
| weekly_j / weekly_j_low | B1 §四.1 | 日线 resample(W-FRI) 成周线后算 KDJ J；J<13 为周线 B1 候选（主线口径） | J<13 |
| non_one_wave | B1 §四 | (a)上涨段单日量/段均量<2；(b)上涨段起点之后无顶部 / 次高点放量阴线（v0.592 唯一判定 `distribution.top_bear_bars`，不要求跌幅；🔄 原「跌幅>3%且量>前5日均×1.5」）；(c)回调段均量/上涨段均量<0.7。三全=confirmed；(b)反向或回调放量破位=revoked；其余 insufficient | 2.0 / top_bear_bars / 0.7 |
| repair_signals | B1 §四.2 | j_turn_up（今J>昨J且昨J<20）、volume_shrink_stop_fall（量比≤0.7且涨跌±2%内）、rs_turn_strong（5日相对强度由负转正） | 20 / 0.7 / ±2% |

### CZ 类标签

| 标签 | 出处 | 口径 | 阈值 |
|---|---|---|---|
| five_day_entry | CZ §十六 | 三条件缺一不可：收盘>MA5；连续3日放量（递增或均≥20日均量）；近7日存在单日量≥前一日×1.45 | 1.45 / 7日 |
| volume_sustain | CZ §14.6 | 近13日量峰值日：峰值日≥7日前且其后日均量≥峰值×55% → mainline_confirmed；连续3日量<峰值×55% → retreat；否则 neutral | 55% / 13日 / 3日 / 7日（待回测） |
| leader_volume | CZ §九 | 连续3日量 ≥ 前20日最低日量×1.7（🔄 v0.648 技术分归零，只留资金意图证据与研究） | 1.7 |
| base_volume | owner 2026-11-24~12-03 合并定义（底部放量） | 近 120 根最低收盘定底部（当根最低不算）；底部 L = 价位 ≤ 最低×1.1 的平台底；⭐⭐ = L 当根前后 1 根内连续 3 根放量（≥地量 1.7 倍、均量 ≥ 前 20 日均量 1.5 倍），⭐⭐⭐ = L 前后 5 根内巨量（≥250 日均量 2 倍且 ≥ 前 60 日均量 2 倍）；L 在年度区间下半部、L 前是下跌或下跌后的横盘 | 定义校准 mining_v10 16/16 |
| three_lows | CZ §九/§18.6 | 低价格（收盘自250日高点回撤≥40%）+ 低量（当日量<250日均量×30%）；第三维"低关注度"非量价可计算不输出 | 40% / 30%（待回测参数） |
| bottom_volume | CZ §14.6 | 回撤≥40% + 当日量≥250日均量×2 + 当日最低价≥前20日最低价（不再创新低） | 40% / 2倍 / 20日（待回测参数） |

数据不足 250 日 K 线时 three_lows/bottom_volume 输出 `available=false`，
不得硬算；其余检测器亦各自带 available 标记。

### MACD 十大技术（macd十大技术精讲）

`check_macd_technics`（2026-07-22 接入，阈值见 enrich 顶部 `MACD_*` 待回测常量）：

| 因子 | 口径 | 作用 |
|---|---|---|
| zone 三区间 | DIF/DEA 零轴上+红柱扩张=第一区间（+3）；红柱脱离 DIF=第二；脱离 DEA（≤0）=第三 | 打分 |
| zone1_restart | 昨日 hist≤0、今日重新扩张且 DIF>0——"3/5 浪的第一区间"（+5） | 打分 |
| bottom_divergence | 窗口内收盘摆低 L2<L1 但 DIF 低点抬高（+5，B1 修复确认） | 打分 |
| top_divergence | v0.567 起 v2：最近两波红柱，后一波股价创新高、最长红柱更短（🔄 v1 收盘摆高 + DIF 停用） | 技术分 −8，只标记 |
| three_peaks 三打白骨精 | v0.567 起 v2：最近三波红柱股价高点逐波抬高、最长红柱逐波缩短 | 封顶 C（同开关，否决） |
| overextended 乖离过大 | v0.571 起（owner 2026-11-24）：双线还在上涨，红柱滞涨或下降，且双线已超过红柱范围（DEA > 红柱）；🔄 原 \|DIF\| 分位口径停用 | 仅 risk_flag，不降档 |

背离用左右各 2 根收盘分型定位摆点（右确认，无未来函数）；浪形（3/5 浪精确计数）
与面积背离未确定性化，暂不实现。

### 打分与分层整合（score_candidates.py）

- 加分（计入技术分，factor_contrib 逐项落盘；**现值以 registry `scoring.weights` 为准**）：
  红肥绿瘦 v2 red_green +7（v0.661，owner 2026-12-07；120 根找底部、底部之后阳根 > 阴根、阳量 > 阴量、最大阴量 ≤ 最大阳量 0.75、回撤 ≥30%；🔄 取代阴阳量 volume_yy +7 / −5，两项归零；巨量阴不扣分）、底部放量 base_volume ⭐⭐ +6 / ⭐⭐⭐ +10（v0.648，owner 2026-12-03；🔄 取代 leader_volume +6、bottom_volume +10、ignition +4，三项归零）、repair_signals 每项 +4（上限 +8）、non_one_wave=confirmed +5；
  five_day_entry 0（v0.529 退出打分，owner：五日战法属持股规则）。
- 降档/否决（cap 只降不升）：
  - wave_type=sprint → 最高 B（B1 §四.0：冲刺波后首个 B1 禁买；🔄 v0.649 起默认只提醒，`cap_rules.sprint_wave` 开才封顶），
    next_step 不得 buy_review；
  - volume_sustain=retreat → 🔄 v0.60 起封顶关闭（`volume_retreat: false`），只留痕；
  - non_one_wave=revoked → 最高 C（B1 §四：撤销条件）。
- 0AMV 空头最高 B。🔄「无止损位禁 A」v0.528 起删除；共振矩阵 v0.529 起撤（改 B1 规则状态）。

### 证据列（v0.51，#37 阶段 B——只落盘+展示，不进技术分/分层/gate）

- **`adx25`**：R2:67-72「J<13 且 ADX≥25」是研究链首个跨牛熊一致改善的入场过滤
  （三窗全改善），R2 裁决「以证据层接入观察一季，勿直接进 live gate」。
  ADX 用 `indicators.dmi_arrays`（Wilder 唯一实现），J 阈同 j_low；候选带
  `adx`（数值）与 `adx25`（布尔），candidate_table 主表有 ADX25 列。
- **`s_reversal`**：`s_shape.compute_s_reversal`（买弱/反转分，与 B1「回调买入」
  同向）此前存在但 live 从不调用 ⇒ 接进证据列（候选带 `s_reversal` 字典，
  主表 S反转 列）。成本与 compute_s_shape 同阶（纯内存 O(n)），不设开关。
- **门内提醒**（v0.89，owner；取代 v0.51 的门槛外观察区）：J<13 硬门槛
  （R1 框架）**不动**；被挡的票只进 `excluded` 留痕、不再单列。候选表
  「📌 门内提醒」一节读取注册表当前启用的 `manual_pools`，列老登 / 科技 / 医药池内
  日 J≤13 的票（v0.581；旧震荡池撤销；v0.160 起**不再要求异动强**，异动判据列降级为展示信息），
  按日 J 从小到大最多前 20 只（v0.90）——仅提醒，不改分层/排序。

### 知行量价 + 出货识别（B1 §四.5 / §七.3）

来源：优质 B1 图集 + 主力出货五方式图集，落地为确定性因子（阈值待回测、实际值随候选落盘）。知行趋势线严格对齐通达信 ZSDKX。

- **知行指标**（`technical_monitor.zhixing_state`）：`QSX=EMA(EMA(C,10),10)`（白线/快）、`DKS=(MA14+MA28+MA57+MA114)/4`（黄线/慢）；多头 `QSX>DKS`，金叉=上穿当日；需 ≥114 根，否则 available=false。
- **正向因子**（`enrich`，进 `technical_score` 加分）：知行多头 `qsx_gt_dks`(+6)、放量点火 `ignition`（🔄 v0.648 归零，并入底部放量；仍作门内提醒判据）、回调缩量企稳 `pullback_shrink`（+5；v0.659 起 v2：回撤 ≥3%、回调段末 1/3 均量 ≤ 初 1/3 × 0.75、当根不放量且实体 < 4%、收盘守 DKS 或前一低点；🔄 原「回调段 / 上涨段均量 < 0.85 且守 DKS」）、复合 `b1_ignition`（=（J<13 或 反转K）+ 缩量企稳 +（近N日金叉 或 点火）；🔄 v0.636 owner 2026-12-01 退役，8→0，由 B1 健康回调组合包表达，只留给研究）、沿短线上行 `ride_above_fast`。
- **负向因子**（`enrich.detect_distribution`，出货五方式）：① 顶部天量大阴、② 次高点巨量长阴、③ 阶梯放量（v0.652 起 v2：近 120 根顶部附近连续 ≥3 根放量 / 平量阴、段均量 ≥ 段前 3 根阳线 ×0.9、放量跌破 QSX 或跌破 DKS；🔄 原「最近 5 根跌破 + 往前连阴」停用）、④ 双头双巨阴、⑤ 顶部绿肥红瘦（v0.658 起只看量：顶部 10 根阴量 > 阳量且 ≥ 之前 10 根阳线均量）、⑥ 顶部大风车（v0.658 起上下影各 ≥ 前收 2%、量 ≥ 前 60 根最大量 0.9、次日不反包）；③~⑥ 命中 ≥2 项 → `risk_level=high`（否决），1 项 → `watch`；①② v0.578 起只提醒、不抬等级。🔄 ⑤ 原「阴线实体均值 > 阳线实体均值」、⑥ 原「长上影或振幅 ≥7%、量 ≥ 20 根中位量 1.5 倍」停用。
- **打分接入**：`score_candidates` 新增 `distribution_cap`（registry `scoring.cap_rules`，默认开）——high→封 D；watch 只标记、不封顶（v0.530，技术分 −10 照旧）；关闭则仅记 `distribution_detected_cap_disabled`、不降档。
- **落盘**：候选带 `zhixing/ignition/pullback_shrink/ride_above_fast/b1_ignition/distribution`，`entry_reason` 追加"知行多头/出货信号:*"（🔄 v0.636 起不再出「知行B1点火确认」）。

### 边界声明

- **财务类规则暂缓**：CZ 的 PEG/FCF/营收增速/"真科技8条"等基本面口径因
  数据源未接入，本轮不实现，不得用量价代理冒充。
- **拉升波分类/非一波流是首个 B1 候选的辅助判断，不构成独立买点**；
  B1 买入仍需 J 低位、修复确认、止损位与市场许可同时成立（B1 §四.2）。

## 可配置项与数据一致性

所有开关集中在 `governance/contracts/SCREEN_FORMULA_REGISTRY.json`，默认值＝历史行为，
改动前同样遵循「先回测」原则。

- **`scoring.cap_rules`（封顶规则开关，默认全开）**：`sprint_wave` / `volume_retreat`
  / `non_one_wave_revoked` 三条**待回测启发式**驱动的降档规则（`cz_avoid_sector`
  已随 v0.80 板块名单机制一并移除）。
  样本回测校准前若只想「观察不降档」，可逐条置 `false`；关闭后不再降档，但仍在候选
  `risk_flags` 记录 `<rule>_detected_cap_disabled`，并把生效开关写入
  `score_detail.cap_rules`，便于前后对比。
- **`scoring.sector_score_max`（默认 100）**：`sector_state.score` 的量纲上界。
  板块分经 `normalize_sector_score` 归一化到 0–100 并 clamp（越界/缺失/负值都被
  兜底），`score_detail` 同时落盘归一化值与 `sector_score_raw`。⚠️ v0.50 起板块分
  **只作展示**（总分=技术分），该配置暂不影响总分；若上游 generator 改量纲，
  只需改此值一处。
- **`scoring.weights`（v0.84，权重外置）**：技术分八段分值与分层阈值
  （`tech_strong_fallback`=60 / `tech_mid_fallback`=30）、资金意图证据分值与
  档位阈值（`ci_*` 前缀 + `cap_strong`=5 / `cap_mid`=2）的覆盖层。
  默认值 == 现值 ⇒ 缺省行为逐字节不变；未知键忽略、默认表兜底
  （解析同 `cap_rules`，见 `score_candidates.resolve_tech_weights` 与
  `core/factors/capital_intent.resolve_capital_weights`）。
  ⚠️ 改分值 = 改分层结果，**必须先回测**（同 cap_rules 纪律）。
- **维度缺口声明**：情绪维度**无数据源，未建因子**（v0.84 起显式标注，
  见 `core/factors/__init__.py` 维度覆盖节）——不得以价格行为代理冒充。

**数据源当日一致性**：第 1 段公式初筛用 TQ 在线公式评估（`return_date=False`，命中
日期由盘后调用时点决定），第 2 段充实用本地 vipdoc 日线。二者为独立来源，故：
① 若 `formula_hits.json` 的 `date` 与目标日不符，enrich 标注 `partial` +
`formula_hits_date_mismatch`；② 每只候选一律用本地日线 `last_date==date` 二次校验，
不满足者计入 `excluded(no_today_bar)`，并落盘 `signal_date`，确保命中信号与所算指标
同为当日（契约见 enrich 输出的 `signal_date_contract`）。

## 客户端预建公式运维流程

1. 在通达信客户端"公式管理器"新建**条件选股公式**（名称即注册表 tq_name）。
2. 在 `SCREEN_FORMULA_REGISTRY.json` 添加条目：`enabled:false` 起步，
   注明 category 与 note。
3. **改公式或改参数前必须先回测**（历史信号质量验证），回测结论记录到
   `CHANGELOG.md` 或对应复盘文件。
4. 回测通过后置 `enabled:true`；次日 18:00 链自动纳入。
5. 公式连续失败会触发熔断并落盘 error，排查时先看
   `data/screening/{date}_formula_hits.json` 的 per-formula error。

当前占位：`B1_REVERSAL_K`（tq_name=TODO_CLIENT_FORMULA，enabled:false），
需在客户端预建 B1 反转K 选股公式后启用。

## 明确不做

- 不接 chief_decision.buy_actions、不生成买入计划、不改新开仓权限逻辑。（`BuyPlan` 契约实体已于 2026-08-06 删除：无生产者；买入计划的必备项清单见 `../strategy/b1/03_execution_discipline.md`。）
- 不做盘中实时选股；不接龙虎榜。
- StockPool 仅为证据层候选；A/B 池亦须经总控与风控审批。

## TQ 服务可靠性警示

`formula_process_mul_xg` 等 TQ 接口参数形态错误可能挂死 TdxW 服务端
（单线程阻塞，需重启客户端恢复，见 governance/data/TDX_LOCAL_INTERFACES.md「TQ 服务可被打挂」）。
因此：固定参数形态写入代码（formula_name/formula_arg/stock_list/stock_period/
count/dividend_type），不得随意改动；所有调用带 15s 超时与熔断。

> v0.576（owner 2026-11-24）：候选表不再显示「五日」（v0.529 已退出打分）与「撤退」；量能撤退风险标记（含「仅标记」）去掉，与 B1 放量之后回调缩量矛盾。

> v0.578（owner 2026-11-24）：出货 ①② 改为「顶部 / 次高点放量阴线」（近 60 根；阴量 > 前 3 根阳线、≥20 日均量 1.5 倍、≥ 前 60 根最大量 0.6 倍；顶部或 ≥60 日最高 0.65 的次高点；假阴真阳只在顶部区间算阴量），只提醒不受限，风险列「顶部放量阴（提醒）」、技术分 −15；风险等级只看 ③~⑥（≥2 项 high 否决、1 项 watch）。🔄 原 ①②（近 5 根大阴 / 加速）停用。
> v0.670（owner 2026-12-08）：①② 加「突破作废」——阴线与高点之后只要有一天收盘站上该高点，这根阴线不再算（技术分 −15、非一波流撤销同时生效）。J<13 抽样 ①② 45.2% → 37.1%；R36 完美 B1 被扣 5 → 2 例。

> v0.583（owner 2026-11-25）：三低 = 回撤 ≥40% + 近 5 根均量 < 250 日均量 0.4；与基本面「优」（非三无）同时成立时，候选表基本面列显示「优·三低」，只提醒、不计分。

> v0.589（owner 2026-11-25）：全项目走势判断统一由 MACD 平台 N 结构推出（v0.604 起唯一实现 = `b1_structure.check_swing_state`：近 120 根全部平台点、最高 H / 最低 L 切两段；🔄 v0.589~v0.603 的三组版 `macd_platform_structure` 已删）——候选表证据列走势、假阴真阳顶部区间、底部放量阶段底部、持仓趋势三态、持仓上升 / 下降 N 结构位都用它；走势三态 v4 两段拟合、收盘分型 N、均线斜率三态停用。
