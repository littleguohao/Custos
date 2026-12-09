# 跨策略可复用因子

> **非策略上下文**（故目录带 `_` 前缀）。因子是**判别维度**，不含完整进出场规则，
> 可被多个策略引用。注册表：[`../STRATEGY_REGISTRY.json`](../STRATEGY_REGISTRY.json) 的 `factors` 段。

| 因子 | 文件 | 状态 | 被谁用 |
|---|---|---|---|
| 通用技术走势框架 | [technical_trend.md](technical_trend.md) | ⚠️ **未接线** | 无 |

## 因子注册表全量清单（44 个，按角色分组）

> 下表是 `src/custos/core/factors/` 注册表的**人读索引**（2026-10-15 从
> `_shared/factor_exit_catalog.md` 迁入）：字段级真相以代码为准（注册表强制登记，
> `tests/test_factor_registry.py` 钉住），权重数值在
> [`../../contracts/SCREEN_FORMULA_REGISTRY.json`](../../contracts/SCREEN_FORMULA_REGISTRY.json)
> 的 `scoring.weights`。各因子在 B1 中的用法与研究状态见
> [`../b1/90_regime_overview.md`](../b1/90_regime_overview.md)。

状态词表：`status` = active（已验证可用）/ candidate（在用但未经独立回测）/ untested / needs_work（按现有证据不可用）；
`live_use` = gate（门槛/否决）/ scorer（进打分/分层）/ evidence_only（只落盘展示）/ none（不进 live）；
`stage` = release（live 链引用）/ debug。机械约束：needs_work/untested 不得与 gate/scorer 共存（注册表测试强制）。

### A. live 打分/门槛因子（驱动 1800 选股结果）

| id | 名称 | live_use | 喂哪条腿 / 用途 |
|---|---|---|---|
| `j_low_gate` | J<13 进池硬门槛 | gate | 1800 唯一进池硬门槛（执行点 enrich `_apply_j_gate`） |
| `entry_patterns` | patterns 五单项判定 | scorer | 技术分：j_low **+24**（最大单项）、volume_contraction +15、relative_strength_strong 0（v0.529 退出，改 QSX>DKX）、bbi_above +5、reversal_k_candidate +4 |
| `macd_technics` | MACD 十大技术 | scorer | 技术分：底背离 +8、水上 +7、zone1_restart +5、红柱增长 +5、周月红柱 +5、zone1 +3、**顶背离 −8**；cap：三打白骨精封顶 C |
| `volume_detectors` | 量能三件套 | scorer | 技术分：底部放量 base_volume ⭐⭐ +6 / ⭐⭐⭐ +10（v0.648；🔄 bottom_volume / leader_volume 归零，只留资金意图证据）；volume_sustain 主线确认（retreat 留痕，v0.60 起不封顶） |
| `b1_structure` | B1 结构检测器族 | scorer | 技术分：five_day_entry 0（v0.529 退出）、repair 每项 +4（上限 +8）、non_one_wave confirmed +5；non_one_wave revoked 只标记（owner 2026-11-17 封顶关）；liquidity 仅 flag；🔄 止损参考位 `_stop_ref` v0.528 退出 live |
| `ignition` | 点火族 | scorer | 技术分：pullback_shrink +5（v0.659 起回调缩量 v2）；ignition v0.648 归零（并入底部放量）、b1_ignition v0.636 退役（0，只留给研究）；资金意图证据；门内提醒判据（v0.89 起） |
| `weekly_j` | 周线 J 状态 | scorer | 技术分：weekly_j_low +5（周日共振） |
| `capital_intent` | 资金意图强度 | scorer | 🔄 **v0.529 起不再进分层**（分层改 B1 规则：J<13 ∧ QSX>DKX，owner 2026-11-16），只落盘展示；原为分层第二轴：10 条正向证据（ci_* 分值见 registry），≥5 强 / ≥2 中 / 否则弱 |
| `distribution` | 主力出货五方式 | gate | 技术分：watch **−10** / high **−20**；hits≥2 封 high；high 否决（D）、watch 只标记（v0.530）；与 wave_type 同为 active 唯二 |
| `wave_type` | 前置拉升波分类 | gate | 冲刺波 v2（v0.649 定义校准 16/16）只提醒；`cap_rules.sprint_wave` 开时封顶 B（🔄 原「冲刺波首个 B1 禁止买入」） |
| `holding_price_volume` | 持仓量价判定 | gate | 持仓链：放量中大阴（P1 减仓）、BBI 上方两根中大阳（P2 止盈）、缩量小阴 / 反转 K 候选（P3 观察）；v0.675 自 technical_monitor 迁入（TODO #136，判定逐位不变），不进 1800 技术分 |

配套（非因子注册但影响结果）：技术分组合器与分层矩阵在 `pipeline/screening/score_candidates.py`
（scorer 的家）；组合奖 `b1_healthy_pullback_pack` +9；趋势腿 adx>60 +5；红肥绿瘦 v2 `red_green` +7（v0.661，`bottom_patterns.detect_red_green`；🔄 阴阳量 volume_yy +7/−5 归零，
`bull_bear_volume` 只落盘）；cap 编排 `apply_risk_downgrades`（出货 high / 三打白骨精 + 0AMV 空头→B；冲刺波 v0.649 起只提醒；
🔄 无止损位→B v0.528 删）。分层与状态见 `SCREENING_WORKFLOW.md` [3]（v0.529 B1 规则）。

### B. live 证据层因子（落盘展示，不进分不进分层）

| id | 名称 | 备注 |
|---|---|---|
| `fundamentals` | 基本面（CZ 三条件代理 + 品质档） | 四面共振基本面腿、🐂 展示 |
| `qsx_resonance` | QSX / DKX 共振 v2（六要素 + 跌破未收复排除态） | R23：计数零筛选价值、排除态是全部边际；`signal_labels` 观察标签 |
| `bottom_patterns` | W 底 / 红肥绿瘦 | 🔄 v0.661 起 scorer：红肥绿瘦 v2（`detect_red_green`）喂技术分 +7；W 底、旧红肥绿瘦只落盘 |
| `rsi_state` | RSI 状态（H3） | 研究打分参考 |
| `main_rally_factor` | 主升始发点（H4） | 原文两处矛盾，双口径由回测判定 |
| `b1_dual_factor` | B1 双轴（长期结构 × 短期回调） | 需 ≥120 根（DKS=MA114） |
| `b2_surge_factor` | B2 异动 / 底部异动 | — |
| `platform_pullback` | 平台突破回踩 | — |
| `perfect_b1_fit` | 「完美 B1」指纹拟合度 | v0.50 停加分，贴合列展示 |
| `s_shape` | S 形态综合分（S**） | R2 证伪无 alpha，展示列（v0.50 移出分层） |

### C. 对照 / 研究调试（不进 live）

| id | 名称 | status | 为什么不在 live（证据出处） |
|---|---|---|---|
| `sector_phase` | 板块相位（880 MACD） | active | R4 未复现，降证据层（v0.50）；v0.529 owner 去掉板块相位，live 不再加载（v0.626 登记改 debug / none），研究 backtest_factors / tail_feature_study 仍用 |
| `baseline` | 对照基线：任何 as-of 日都判「可买」 | active | **必须保留**——所有进场信号的对照臂（R1） |
| `kdj_j` | 当日 KDJ 的 J 值（纯特征） | needs_work | 同号率仅 50%，不稳定（R3） |
| `low_vol` | 低波动因子（low-vol anomaly） | needs_work | 三窗对照 rally22/ytd26 跑输、无跨窗稳健性 ⇒ 不再研究（R2 第 16 条，v0.70） |
| `momentum` | 动量因子（12-1 类） | needs_work | 三窗对照 rally22/bull2425 垫底、无跨窗稳健性 ⇒ 不再研究（R2 第 16 条，v0.70） |
| `alpha_pvcorr` | Alpha#6 类：价量负相关 | needs_work | 三窗对照仅 bull2425 跑赢、无跨窗稳健性 ⇒ 不再研究（R2 第 16 条，v0.70） |
| `alpha101` | Alpha#101：进场 K 日内实体强度 | needs_work | 判别层过线但净值终审未过；2025 窗明确输（R2） |
| `mcap` | 小市值选择器 | needs_work | 判别层过线、净值终审惨败；止损把下跌端对称兑现（R2） |
| `reversal_quality` | 反转K 成色分（0–4） | needs_work | 稳健负预测；口径已与 live 默认值一致（对称 ±2%），刻意不跟随 env（R2） |
| `reversal_quality_inv` | 反转成色**反向**选择器 | needs_work | 样本内大胜、含退市跨年翻转；归因未分离（R2） |
| `b1_pullback_fit` | 买弱指纹 | needs_work | recall 100% 但期望 −0.42%/笔，劣于无差别进场 +0.96%（R2） |
| `sector_mainstream` | 主线板块族密度 | candidate | 准确的「窗口主线指纹」（归因工具），但「跟随主流」机械规则不成立（R2）；主线指纹节 v0.80 删除后 live 无引用，研究侧 `aggregate` 保留 |

**QN 批（骑牛登山体系，v0.194，8 个，全部 untested / none / debug）**：
规则出处与转译口径见 [`../qn/10_factor_implementations.md`](../qn/10_factor_implementations.md)，
盈利验证走 R31 预注册（跑数前）——过线前一律不得进 live。

| id | 名称 | 入场转译 |
|---|---|---|
| `qn_ma25_state` | MA25 多空分界 | 线上缩量阴线 |
| `qn_volume_surge_cut` | 倍量切起爆K线 | 阳线倍量×2 上穿 MA5/MA10 |
| `qn_three_red` | 三线红（日/周/月 MACD） | 三线全红当日 |
| `qn_macd_bar_shift` | 买小绿/卖小红 | 绿柱连缩+不破前低 |
| `qn_kdj_neg_day` | KDJ J 负值计数 | 第 3/5 天或 KD20 金叉（⚠️ 与 B1 J<13 不同口径） |
| `qn_adx_extreme` | DMI ADX≥60 极端位 | 极端位+MACD 底背离 |
| `qn_box_target` | 1.3 系数箱体目标位 | 研究约定转译（半格×1.15 上方、未进目标区） |
| `qn_ma144_launch` | 日线翻倍四要素 | 144 上翘+回踩±10%+MACD 水上+过左风 |
| `qn_ma_converge` | 均线收拢发散（v0.195 第二批） | 四线粘合后首次放量向上发散 |
| `qn_bullish_engulf` | 阳包阴/单阳包（v0.195 第二批） | 实体包覆前阴+上穿 MA5/MA10+量略大 |
| `qn_weekly180_setup` | 180 周线大悬空（v0.195 第二批） | 四要素全中（低频大波段，需 ~900 根日 K） |
| `qn_shrink_limit_up` | 缩量涨停板（v0.195 第二批） | 涨停+缩量 0.5~0.7×+前序放量阴+贴均线 |

⚠️ 没有 "falsified" 这一档是刻意的（owner：不要随便证伪）——needs_work = 「按现有证据
不可用，但证据本身待重跑」。

## 概念唯一实现（v0.596，owner 2026-11-25「同一件事不要搞好几套实现」）

同一个形态概念全项目只有一份实现，其余地方只许调用。登记表与钉测在 `tests/test_concept_single_source.py`：
名字像这些概念的新函数、写死的涨停阈值、indicators.py 之外的 EMA / MACD 都会让测试变红；原始阴阳比较、原始量比分母只减不增。

| 概念 | 唯一实现 | 口径 |
|---|---|---|
| MACD 平台点 | `b1_structure.macd_platform_segments` | owner 通达信公式：红柱段内阴线最高开盘 = 平台顶 H，绿柱段内阴线最低收盘 = 平台底 L |
| 走势三态 | `b1_structure.check_swing_state` | v0.604：近 120 根全部平台点（`platform_window`），在最高 H 或最低 L 处切两段（每段 ≥4 点），每段首尾 H、L 都抬高 = 上涨、都降低 = 下跌、其余 = 横盘；两段不同 ⇒「X 转 Y」。v0.609 短末段例外：切点后不足 4 点、但最后一个点是窗口最低 L / 最高 H ⇒ 后段算下跌 / 上涨 |
| 上涨段 / 回调段 | `b1_structure.rally_segment` | 最近平台顶 H 与前一平台底 L；H 之后 = 回调段 |
| 价格区间 | `b1_structure.price_zone` | 走势三态最后一段上涨 = 顶部；有下跌段 = 底部 |
| 顶部 / 次高点放量阴线 | `distribution.top_bear_bars` | owner 11-24 校准；高点 = 平台顶所在红柱段最高价；v0.670 起之后收盘站上高点即作废 |
| MACD 背离 / 三打白骨精 | `macd_technics.macd_divergence_v2_arrays` | 绿柱和绿柱比、红柱和红柱比，同组多波峰按波 |
| 涨停 | `code_utils.is_limit_up` | 收盘 = 涨停价或涨幅在 限幅 ± 0.2% |
| 涨跌停幅度 | `code_utils.price_limit_pct` | 按代码前缀：主板 10、创业 / 科创 20、北交所 30 |
| K 线阴阳 | `indicators.candle_side` | 假阴真阳底部算阳、顶部算阴；一字板按前收；假阳真阴暂按阳 |
| 大阴线 | `indicators.is_big_bear` | v0.618：阴线且跌幅 ≥ 4%（round-2），所有板块一样（owner 2026-11-30）；持仓放量大阴、S 形态放量大阴惩罚共用 |
| 交易日 | `runtime_guards.trading_day_status` | 人工覆盖 > 官方年度安排 > 通达信缓存 > 周末 > unknown（fail-closed）；v0.620 周报改用 |
| 收盘均线 MA | `indicators.ma` | `close.rolling(n).mean()`；v0.621 起因子 / 持仓趋势统一调用 |
| 涨跌幅 | `indicators.pct_change` | `digits=None` 不舍入、`default` 给前收为 0 的兜底（v0.621） |
| K 线实体 / 实体幅度 / 上影线 | `indicators.candle_body` / `body_pct` / `upper_shadow` | 实体 = 收开差的绝对值；实体幅度 = 收 / 开 − 1 的绝对值 × 100；上影 = 高 − max(收, 开) |
| 上穿 / 下穿 | `indicators.cross_up` / `cross_down` | 前一根 ≤（≥）、当根 >（<）；第二参数可为序列或阈值。KDJ 金叉死叉、J 负值计数、周线 180 突破、资金占比穿越共用（v0.622） |
| 去后缀裸码 / 6 位代码 | `code_utils.bare_code` / `code6_of` | 裸码 = 去空白、转大写、切后缀；6 位 = 再去 SH/SZ/BJ 前缀、纯数字 ≤6 位左补 0，空值为空串（v0.622 取代各处手写 split / zfill；台账去 .0 仍用 clean_code） |
| 台账每日快照 / JSONL 合并写 / 读 JSON 缺省 | `paths.backup_ledger_daily` / `merge_write_jsonl` / `read_json_or` | append-only 台账首写前快照；去重原子写；缺失损坏返回默认值（v0.622 周报、主题追踪也改用） |
| TDX 重建连接重试 | `net_retry.call_with_reconnect` | 第 2 次起强制新连接 |
| 逐行读 JSONL | `paths.iter_jsonl` | 跳空行；坏行宽松跳过（可回调计数）或 strict 抛错；按换行符切行，不在 U+2028 处断记录（v0.624） |
| 读 JSON | `paths.read_json_strict` / `read_json` / `read_json_or` | 缺失 / 损坏：抛 / 抛（关键输入）；默认 / 抛（读-改-写的累积文件）；默认 / 默认（旁路、展示、缓存）。编码一律 utf-8-sig（v0.625） |
| 写 JSON | `paths.write_json` / `write_json_atomic` | allow_nan=False，NaN 当场报错；表格来源（持仓、已清仓、持仓板块映射、选股充实里的财务表字段）传 nan_as_null 写成 null（v0.625） |
| 写 JSONL | `paths.append_jsonl` / `write_jsonl_atomic` | 追加 / 整份重写（tmp + replace）；allow_nan=False，行尾一律 \n，追加时整批序列化成功才写（v0.627） |
| 数据文件路径 | `paths.positions_file` / `amv_ledger_file` / `calendar_cache_file`、`CALENDAR_FILE`；`master_ledger_file` / `position_confirmations_file` / `position_plans_file` / `plan_shadow_ledger_file`（v0.674） | 持仓快照、0AMV 台账、交易日历、成交主台账、交易日确认、持仓计划、影子台账的文件名只在 paths 定义；参数是装文件的目录，测试改道与周 / 月报 base 注入照传（v0.627） |
| 按 base 取根目录 | `paths.data_dir(base)` / `artifacts_dir(base)`、`trade_counterfactual_dir` | 收盘复盘（周 / 月报、holdout 月报、操作反事实）注入 base 时取根目录；base 是项目根 ⇒ 用 paths 当前的 DATA / ARTIFACTS（快照改道跟随），close_review 包禁拼 `"data"` / `"artifacts"`（v0.674，TODO #137） |
| 0AMV 台账 confirmed 读取 | `amv_context.ledger_confirmed` | 非 superseded、同日取 recorded_at 最晚；研究 `_amv_ledger_records` 委托它（v0.627） |
| 0AMV 当日分区 / 粘滞转移 | `amv_state.daily_zone` / `sticky_state` | 当日 >4% 做多、<-2.3% 空头、其余中性；粘滞转移只在做多 / 空头区切换。live 状态机、台账重放、周 / 月报、研究重放共用（v0.628） |
| 财联社限流识别 | `kimiwork_data.cls_rate_limited` | code=26 / 「访问频率限制」；采集退避与报告缺数提示共用（v0.634） |
| RSS 采集日志路径 | `paths.rss_collection_log_file` | rss_collector 写、0905 / 1700 读财联社采集状态（v0.634） |
| 投资账本数值校验 | `tzzb_trades.finite_number` | 账本字段必须是有限数（可选正数），否则报错（v0.621） |
| OHLCV 数组 | `factors/_util.ohlcv_arrays` | 收 / 高 / 低 / 量四列 numpy 数组（v0.624） |
| 表格 NaN ⇒ null | `paths.json_nan_to_none` | 只给表格来源的记录用（v0.625） |
| 北京时区 / 当前时刻 | `paths.CN_TZ` / `cn_now` | 不再各写 ZoneInfo / 固定 +08:00 / 取本机时区（v0.624） |
| stage 末行 / 跑 stage 记日志 | `pipeline_kit.last_line` / `run_and_log` | runner 1700 / 1800 共用；run_and_log 接收各 runner 的 _stage（v0.624） |
| 定点小数文本 | `fmt.num_text` / `signed_num_text` | 缺失 / 非有限值渲染「待确认」（v0.624 持仓 BBI 文案改用） |
| 板块名称表（不可用 ⇒ 空） | `tq_sector.load_sector_names_or_empty` | 选股板块榜与收盘复盘兜底榜共用（v0.624） |
| 量比 | `indicators.vol_ratio` / `vol_ma_prev` | 量 / 前 5 日均量（不含当根） |
| MACD / EMA | `indicators.macd_series` / `ema` | 中式 ×2 柱 |
| A 股个股 / 交易所识别 | `code_utils.is_ashare_stock` / `market_of` | 显式后缀优先；880 / 881 裸码为板块指数，不按 8 前缀误放 BJ；689 CDR 维持选股宇宙排除口径 |
| 港股持仓识别 / 展示代码 | `code_utils.is_hk_position` / `hk_display_code` | 显式 market 优先；否则 .HK 后缀、5 位码、`HK_LEDGER_CODES` 代码 + 名称；持仓行与成交行同一判定，`is_a_share_position` 先排除港股（v0.635） |
| 可空有限数值解析 | `code_utils.fnum` | 失败 / NaN / ±inf ⇒ None；合法 0.0 保留，行情 `to_float` 只作兼容包装 |
| 最新 TQ 板块映射读取 | `local_tdx.tq_sector.latest_tq_sector_map` | 最新文件选择 + 读取单源；选股容错 / 主题严格两种异常策略由 `strict` 显式保留 |
| 数值权重覆盖 | `pipeline_kit.resolve_numeric_weights` | 未知键忽略、非数值默认兜底 + WARN；技术分与资金意图各持独立去重集合 |
| 东财分页完整性 | `eastmoney_pagination.page_done` | pages 优先、count 兜底、双缺抛 FetchIncomplete；两个采集模块保留原参数顺序门面 |

## 新增因子

放一份 `lower_snake.md`（因子无阅读顺序，故**不编号**），在注册表 `factors` 段登记
`used_by`。若某因子被验证后要进 live，应由主策略的规则文档**转译**并回测，
不要让代码直接读因子文档。
