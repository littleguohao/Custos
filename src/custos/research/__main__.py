# -*- coding: utf-8 -*-
"""研究/回测的**统一入口**。

用法（沿用项目既有约定「按路径调脚本」；custos 已可编辑安装，不需要设 PYTHONPATH）::

    uv run python src/custos/research/__main__.py                    # 列出全部工具与状态
    uv run python src/custos/research/__main__.py backtest_factors --help
    uv run python src/custos/research/__main__.py m2_stop_sweep --sample 300

也支持包形式（等价）::

    uv run python -m custos.research

## 为什么是「一个入口 + 分发」，而不是「合并成一个回测脚本」

owner 2026-08-07 问「总的回测和研究是否可以统一到一个入口」。实测 14 个脚本、
9002 行，其中两个引擎各 ~2000 行。**合并是错的**，三个理由：

  ① 合并 `backtest_factors`(2051) + `launch_point_study`(1898) = 一个 4000 行文件，
     比现在难读。
  ② `m2_stop_sweep` 与 `adjust_diagnostic` 是**故意用 subprocess** 调
     `backtest_factors` 的（内存隔离 —— 那个回测本来就常被 OOM Kill，
     见 `m2_stop_sweep` 的 `MEM_PER_JOB_MB` 注释）。合进一个进程会毁掉这层隔离。
  ③ 单进程入口要 import 全部依赖（pandas/numpy/factors 全套），
     启动变慢，且一个脚本的 import 错误会让**所有**研究工具用不了。

所以真正的痛点不是「入口太多」，而是：

  · **发现性** —— 14 个文件没有索引，得先知道该跑哪个
  · **模式藏在 flag 里** —— `launch_point_study` 有 **17 个** `store_true` 开关，
    `backtest_factors` 有 11 个，它们本质是**互斥的模式**却被塞进 flag，
    看 `--help` 分不清哪个是模式、哪个是选项
  · **存废不明** —— 曾有 3 个脚本覆盖率 0%；已定案**全部删除**
    （原待办 #44「先判存废」，owner 2026-08-12 定案，commit 6c290c6），
    stale 标记机制保留（标 stale 会在列表与运行时提醒）

这个入口解决前两条（列表 + 每个工具的模式清单），第三条靠下面的 `STATUS` 显式登记
—— 项目原则是「不可用的东西要标记出来，且标记要代码级生效」，
而 `TOOLS` 表就是那个代码级标记。
"""

from __future__ import annotations

import pathlib
import subprocess
import sys

# GBK（cp936）终端/管道打不了 ⚠️/⛔ 等符号 —— 不 reconfigure 会 UnicodeEncodeError
# 直接退出。惯例同 technical_monitor（stdout 与 stderr 都要，⚠️ 往 stderr 打）。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).resolve().parent
BASE = HERE.parents[2]

# ── 研究工具注册表。`status` 的含义：
#     engine    核心引擎，其他工具驱动它
#     driver    驱动引擎做批量/扫描
#     study     独立研究，产出结论进 governance/research/
#     diagnostic 诊断/对账工具，产出报告供治理文档填数
#     stale     **存废待定**（覆盖率 0% 或长期未动）——机制保留；首批三个已于 2026-08-12 按 #44 定案删除
TOOLS: dict[str, tuple[str, str]] = {
    "backtest_factors": (
        "engine",
        "S_shape 因子走查回测（walk-forward）；11 个模式开关",
    ),
    "evolution_loop": (
        "engine",
        "LLM 因子进化循环：DSL 白名单 + 挖掘/判定双窗 + 轨迹池"
        "（CUSTOS_LLM_* 配置 LLM；--agent-relay agent 提案中继；"
        "--mock-llm 演示；别名 evolution）",
    ),
    "exit_campaign": (
        "driver",
        "R37 出场轴进化战役（战役壳）：出场基因组×批次进化 + CTL-1~5 双向停止"
        " + 台账多重比较记账（基准 pct5_trail08，随机臂随行；--resume 续跑）",
    ),
    "exit_c5_terminal": (
        "stale",
        "🔄 C5 已退役（v0.356，TODO #90：pre2019 终审由判定段 2017~2021 + "
        "holdout 接替，已判结论不改）——R37-C5 终审终端（判据 v0.273）："
        "冻结候选 vs pct5_trail08 配对 bootstrap SE+n 前置，只能杀不能确认",
    ),
    "factor_exit_study": (
        "driver",
        "R39 因子×出场交互研究终端：因子连续值×分桶×映射→出场档 80 格全枚举"
        "（首对象=信号日 ADX(14)，档集 K=4 象限策展），主基准=uniform-best，"
        "C1~C4 判据跑数前写死（C4=随机分桶臂 N=50 同预算）；v2 布局（v0.357）："
        "缺省=挖掘 A∪B 合并池+判定 2017~2021，legacy 显式窗兼容（R40 口径）",
    ),
    "bear_regime_study": (
        "driver",
        "R40 0AMV 空头区间做多全栈研究终端：全量 46 门 ENTRY_GATES × 出场 5 档"
        " =230 格全枚举（_amv_checker 反转仅空头日放行，无映射不放行）；基准="
        "随机入场臂（对等纪律：挖掘窗选型冻结配置带判定窗读数；v2 母体同隔"
        "离带纪律）；C1 不过=untested；v2 布局（v0.357）：缺省三段，legacy 兼容",
    ),
    "plan_rules_replay": (
        "driver",
        "R41 持仓计划规则离线回放：计划止损 stop_loss_ref（as-of 重算，引擎"
        "信号级 stop_override 钩子）+计划止盈 vs 现行 EXIT_RULES 配对双窗"
        "（现行版主读数 pct10 忠实 hard_loss/副读数 pct7 只报告；两版共用"
        " scale_out_frac=0.5）；C1 不过=untested/C2=Δmargin 双窗正+rdd 相对门"
        "（参照=同窗现行版）/C3=lookback 扰动新子集两版重跑/C4=随机止损价臂"
        " N=50（预算对等=两边都不挑选）；v2 布局（v0.357）：缺省三段+隔离带，"
        "legacy 显式窗兼容；check_reach 到达校验。R44 扩展（v0.379）："
        "--stop-anchor signal_low 锚点（信号日最低价 ×(1−x)）+ --scan-widths"
        " 挖掘段 8 档宽度扫描（只读挖掘 A∪B，不读判定段、不过批次门；C4 随机"
        "宽度臂逐信号 U[5%,20%] 每臂 max-of-8 组）",
    ),
    "score_tier_position_study": (
        "driver",
        "R42 打分→仓位分层 Phase 1：V0 分数按挖掘窗分位切 3 档（切点不碰"
        "判定窗）+ collect_all 全候选分档（pct5_trail08 钉死单档）——C1 每档"
        "每窗 n≥50（不过=untested）/C2 双窗单调 高≥中≥低 且 高−低>0"
        "（相邻档差<0.086 标低置信）/C3 主判据=加权 expR vs 等权（权重格 "
        "W1~W3 归一化写死，双窗<0.035 按与零无法区分；W2=过滤器路线对照、"
        "组合层未测不改引擎）/C4=打乱「交易→档」归属臂 N=50 同预算 q95"
        "（criteria_kit 单源）；判据全冻结；v2 布局（v0.357）：缺省三段"
        "+隔离带，legacy 显式窗兼容（C5 已退役）",
    ),
    "minute60_probe": (
        "diagnostic",
        "R55 / TODO #134 60 分钟定义校准：WDZ 只读按需加载 → 5 分钟合成 60 分钟 → 前复权 + BBI/KDJ，"
        "只读挖掘 A/B 的成立与参数边界图集；不跑交易、不读判定段 / holdout",
    ),
    "minute60_cache": (
        "diagnostic",
        "R55 / TODO #134 60 分钟线研究缓存：WDZ（挖掘 A / B，判定段与 holdout 文件不打开）+ lc5 拼接"
        "（重叠期比对通过才拼）→ 每段每票未复权 60 分钟 npz + manifest；只服务研究",
    ),
    "right_side_60m_study": (
        "study",
        "R55 B1 右侧入场（60 分钟 BBI 站稳）+ 底仓 / 加仓两段出场 vs 当根进：逐信号 60 分钟重放，"
        "主臂 M 判 C1~C4（criteria_kit 单源，C4 = 整簇随机延后进场 200 臂），敏感 / 拆解臂只描述；只读挖掘 A∪B",
    ),
    "daily_entry_60m_exit_study": (
        "study",
        "R58 B1 日线入场 + 60 分钟 BBI 出场 vs 现行出场：信号日收盘买，站稳前 BBI 成为阻力就卖、站稳后连续 2 根跌破就卖、"
        "−10% 止损；只判 N（C4 = 同持有长度整簇随机卖点 200 臂），S1 / S2 / D1 只描述；只读挖掘 A∪B",
    ),
    "b1_return_concentration": (
        "diagnostic",
        "B1 收益集中度（描述）：现行 B0 的总收益来自多少周 / 多少段 0AMV 做多、按翻多后天龄分档；"
        "段末口径按新终端默认（200 日 + 段末标记）并附剔除旧口径；只读挖掘 A / B",
    ),
    "wdz_coverage": (
        "diagnostic",
        "R55 / TODO #134 WDZ 五分钟线覆盖普查：逐文件只列证券（不解价格），"
        "每年个股数 / 覆盖月数 / 占 vipdoc 当年在市个股比例；holdout 月份文件跳过",
    ),
    "window_usage": (
        "diagnostic",
        "受保护判定窗使用台账（v0.321，owner 方法论 review #1；v0.356 换代）："
        "record_use 每读一次记一行（append-only+每日快照+写失败不炸研究），"
        "报告必写「该窗第 k 次被读」（k 大判读打折）；v2 新键 "
        "judgment_2017_2021，旧键 judgment/pre2019 冻结拒写只判读历史行；"
        "CLI 查窗口被读次数",
    ),
    "criteria_kit": (
        "diagnostic",
        "判据件单一来源（v0.322，owner 方法论 review #7）：q95（campaign "
        "语义）/ verdict 四态（C1 untested 优先）/ c4_state_of（空池 "
        "indeterminate）/ assemble_c4_pool（v0.317 族重抽至过门臂满 N）/"
        "cluster_ids+cluster_draw（v0.335 簇构造——C4 打乱按簇不按笔，"
        "R42/R39 共用）——factor_exit/bear_regime/plan_rules/exit_campaign/"
        "score_filter/score_tier 已全迁移；rdd 门=strategy_grid、C5 判决="
        "exit_c5_terminal 单源不动",
    ),
    "provenance": (
        "diagnostic",
        "研究产物溯源块（v0.325，owner 方法论 review #8）：git sha+dirty / "
        "OBJECTIVE_VERSION / 判据版本 / 预注册文档 blob hash / 宇宙文件 "
        "sha256 / 数据最后日期 / 完整命令行——各终端报告统一带 provenance "
        "块（溯源失败不炸研究）；CLI 打印当前仓库溯源",
    ),
    "power_mde": (
        "diagnostic",
        "统计功效估算 MDE（v0.326，owner 方法论 review #2）：SE="
        "sqrt(wr(1−wr)/n)·sqrt(2(1−ρ))（下界——payoff 噪声忽略）+ MDE=k×SE——"
        "预注册「功效」节（R42 起新单元必备）的输入件；MDE > 合理效应 ⇒ "
        "跑数前合并桶或改问法",
    ),
    "load_window": (
        "diagnostic",
        "--count 缺省自动推算（v0.328，owner 方法论 review #9）：按窗口起点"
        " busday 交易日+300 预热推算每股加载根数（高估=fail-closed 方向，"
        "check_reach 实测兜底），显式 --count 仍是覆盖通道；纯函数叶子模块"
        "（exit_campaign 等导入不成环）；CLI 打印某起点的推算根数",
    ),
    "universe": (
        "diagnostic",
        "研究宇宙单一来源（v0.356，TODO #89 owner 定案）：缺省=沪深京 A 股"
        "全量个股（vipdoc 枚举，is_ashare_stock 与 live 同源）+ 信号日 as-of"
        " 满 60 根资格 + 不过滤 ST + 不设版本号（规则+n_codes+名单 sha256 进"
        " provenance，台账/轨迹池续跑不一致拒）；--codes-file 为显式钉死"
        "兼容通道（R40 及此前单元沿用）；CLI 打印规则/数量/指纹",
    ),
    "cost_sensitivity": (
        "diagnostic",
        "成本副读数（v0.329，owner 方法论 review #6）：25/50bps 双报——"
        "cost_bps 是往返总成本（逐笔 ret 直扣），换档=逐笔 ret 平移解析重算"
        "（不重跑引擎）；Δ 或绝对 margin 跟成本翻号 ⇒ flip=True 标「成本"
        "敏感」判读降权（绝对口径 R40 C2/pre2019 薄 margin 是主战场）",
    ),
    "family_lattice_study": (
        "driver",
        "R46 V0 打分家族级配比（TODO #110）：30 腿分 6 家族 × 倍率 {0,1,2} 全枚举 729 格，"
        "clamp(S·m) 矩阵化重打分（与 technical_score 逐位一致）；C1~C4（双挖掘段选格 / 邻格平滑 / "
        "簇级置换同预算零假设）；--batch-id 同次读判定段走 judgment_line；副读数 64 个家族开/关子格",
    ),
    "score_pool": (
        "engine",
        "as-of V0 技术分批量打分（v0.447）：多进程 + 跨研究落盘缓存（键 = 三层 as-of 帧内容摘要，版本 = 打分源码哈希）；"
        "R40/R45/R44/R47~R50 warm 与随机臂共用，读数与串行逐位一致；CUSTOS_V0_SCORE_CACHE=off 关缓存",
    ),
    "tail_explore_study": (
        "study",
        "R49 B1 高盈亏比交易逆向画像（v0.443，探索）：R48 同交易集，R43 37 维 + R20 因子面板 + s_shape 分项 + 超卖回看铺成格子，"
        "挖掘 A 发现 → B 复现，整面板 max 的簇级置换定标尺；附流动性底线（amt20 ≥ 1/2/3/5 亿）描述块",
    ),
    "tail_feature_study": (
        "study",
        "R48 B1 大单入场特征（v0.439）：0AMV 做多 + J<13 × 现行出场交易集，7 个 as-of 特征（小盘/深回撤/涨停活跃/"
        "基本面优/技术分≥60/三面共振/四面共振腿数 + v0.443 超卖 4 项）逐个检验大单命中率 lift，簇级置换 max-of-11，只读挖掘段",
    ),
    "buypoint_practice": (
        "diagnostic",
        "买点练习（v0.517，owner 2026-11-13，只描述不作判据）：挖掘段 B1 点（J<13 ∧ 0AMV 做多）盲判出题"
        "（--mode make，KLineChart 图集，买 / 不买 / 等 + 批语）与复盘（--mode review：判断 × 20 日走势、"
        "批语状态核实、等待条件触发 vs 当根买、未触发放弃是否躲亏）",
    ),
    "remark_entry_study": (
        "study",
        "R52 owner 批语入场规则（v0.536，预注册）：同一批 B1 信号上，等绿柱缩短 / 底分型 / 回 0 轴 / 企稳再进（20 根内不出现即放弃）"
        "或按放量下跌 / 绿柱增大 / 刚死叉 / 离 0 轴远过滤，相对当根进的 Δmargin（簇配对 bootstrap + 同参与率随机臂，m=8）",
    ),
    "amv_two_day_judgment_study": (
        "study",
        "R54 R53 判定段验证（v0.677，预注册；owner 2026-12-09 单独成批）：R53 冻结口径在判定段 2017~2021 只读一次，"
        "Δ = 多出的做多日减仍空头日的 B1 margin，对整段置换池的攒批判定线（judgment_line）；过批次门、record_use、mark_read",
    ),
    "amv_two_day_b1_study": (
        "study",
        "R53 0AMV 两日合计 >4% 翻多 × B1（探索，v0.673）：S0 / S1 全程重放（台账截到 2026-09-04），多出的做多日（E）/ 原做多日（L）/ 仍空头日（D）"
        "三组 B1（现行出场）margin 与段簇区间、E 在随机放开空头日池里的分位、下一步三档；须读 0AMV 台账逐日增量，快照拒跑",
    ),
    "portfolio_layer_study": (
        "study",
        "R56 B1 组合层（v0.685，预注册）：交易集与出场钉死现行，宽度 3 / 5 / 8 × 等权 / 固定风险 × V0 / 随机排序 × 0AMV 恒 80% / 恒 100% / 3 日爬坡"
        " 36 格，盯市收益回撤比对参照格（5 只等权 16% V0 恒 80%），随机排序 200 种子作 C4 池；另报宽度 10 / 20 与小市值优先描述臂、翻多后 3 日仓位",
    ),
    "vol_exit_study": (
        "study",
        "R57 B1 出场宽度按个股波动缩放（v0.689，预注册）：同一批 B1 信号，止损 −10%×σ/σ中位（夹 7%~10%）、BBI 跌破线下移 0.5 / 1 倍 120 日波动，"
        "对现行出场的 Δmargin（簇配对 bootstrap）；归因对照 = 所有票下移同样幅度；C4 = σ 在信号间整簇打乱 200 臂（m=3）",
    ),
    "remark_rules": (
        "diagnostic",
        "owner 批语规则机械化定义（v0.517 单一来源，买点练习复盘与 R52 共用）：状态陈述核实、等待条件触发、前向读数；"
        "CLI 打印归类与定义",
    ),
    "swing_state": (
        "diagnostic",
        "走势三态研究入口（实现在 b1_structure.check_swing_state：近 120 根 MACD 平台点按最高 H / 最低 L 切段，"
        "v0.609 短末段例外）；本库模块只服务 calib_probe trend_shape 图集，无 CLI",
    ),
    "calib_probe": (
        "diagnostic",
        "信号参数定义校准探针（TODO #121，A 类：检测器是否测出规则原文形态，不拿收益寻优）：挖掘段 as-of bar 池"
        "（live compute_metrics 同口径）；--mode sample 出命中/未命中/边界抽检图（纯 SVG）+ 标注表 labels.csv，"
        "--mode sensitivity 逐参数改动报命中数与 Jaccard（只描述）；生产机运行",
    ),
    "amv_regime_study": (
        "study",
        "R51 0AMV 状态机行为（探索，只读挖掘 A∪B）：段内 0AMV / 上证幅度与持续、翻转后 5/10/20 日反复率与位置分层、"
        "「连续 2 日合计 >4%」翻多 vs 单日 >4% 是否等效（快照无增量 ⇒ 只出指数侧）",
    ),
    "swing_recall_study": (
        "study",
        "R50 ≥20% 波段逆向匹配（v0.456，探索）：ZigZag 双阈值波段（+20% 成立/−10% 确认 T1，前复权收盘，"
        "挖掘 A∪B）× B1 漏斗 L1~L4（J<13→0AMV 做多→V0 分过 1800 观察线→当日 top-20）与 QN 12 门 as-of 信号"
        "的召回/精度 lift（年×市值五分位分层随机 bar 基线）/提前量/兑现（LIVE_PARAMS 重放）/年月分组；"
        "16 对象 × min(lift_A, lift_B) 簇级置换 N=200 定标尺 ⇒ lead_robust；只读挖掘段不登记台账",
    ),
    "trade_counterfactual": (
        "diagnostic",
        "实盘操作反事实复盘（v0.424，live 跟踪）：同一笔买入严格按现行出场规则 / 买入计划止损推演 vs 实际，"
        "归因止损拖延 / 该清未清 / 过早卖出 / 执行价差 / 主动优于规则；周报月报默认附录",
    ),
    "trade_dist": (
        "diagnostic",
        "交易集分布画像库（v0.421，描述性副读数单源）：收益分位/分箱、赢亏均值中位、高盈亏比占比、"
        "利润集中度、出场原因、逐年、与参照逐信号配对；被 R39/R40/R44/R45 --trade-dist 与 label_trade_dist 调用",
    ),
    "label_trade_dist": (
        "diagnostic",
        "1800 标注因子交易分布画像（v0.423，描述性副读数）：重读 R27 strategy_grid 格子逐笔，"
        "报收益分位/分箱、高盈亏比占比、利润集中度、出场原因、逐年，及命中 vs 基底 / 未命中补集对照",
    ),
    "result_report": (
        "diagnostic",
        "研究结果可视化报告（v0.427）：入库摘要 JSON → 多维读数表 + mermaid 柱状 / 饼图（R43 逐维逐窗价差与板块分组、"
        "R39 出场档对比与分桶映射矩阵），报告是摘要的纯函数、守卫测试逐字比对",
    ),
    "tie_seed_summary": (
        "diagnostic",
        "R1/R2 组合层对照 tie-seed 多种子汇总（v0.441，TODO #107）：逐笔产物按组合同参对 "
        "tie_seed 0..N-1 重放 simulate_portfolio_topn，报 CAGR/回撤/收益回撤分布区间 + 逐种子配对对照",
    ),
    "result_digest": (
        "diagnostic",
        "跑数结果摘要（回填协议 v0.413）：按预注册字段清单从产物 JSON 机械提取读数，写入库的 "
        "results/<单元>/<tag>.json 并把 markdown 回填块插进研究单元回填区；守卫测试逐字重渲染防手改",
    ),
    "pick_practice": (
        "driver",
        "选股练习台账（TODO #101，live 跟踪非研究）：`add <代码…>` 登记当天（--date 可改）"
        "亲选标的；`report` 按 B1 现行规则（T+1 开盘入场、止损 −10% 收盘触发、两阳分批、"
        "BBI 两连破清仓、25bps）模拟，出累计/按月胜率、盈亏比、均收、均持，未出场单列；"
        "holdout 豁免同 plan_shadow_review",
    ),
    "plan_shadow_review": (
        "driver",
        "#60 持仓计划影子事后打分（判据 C）：台账 1700 口径不一致事件（agree="
        "False 且来源非 default）的 plan vs 现行 N 日持仓层 Δret（N=5 主/10 副；"
        "P0=T+1 首可卖日开盘清仓/P1(P2 同档)=卖半仓/P3=不动，跌停停牌顺延"
        "引擎单源）；均值/符号计数 + plan 更防守事件的 live MAE 副读数；"
        "0 事件非零退出不写产物",
    ),
    "score_c5_terminal": (
        "stale",
        "🔄 C5 已退役（v0.356，TODO #90：pre2019 终审由判定段 2017~2021 + "
        "holdout 接替，已判结论不改）——R36-C5 终审终端（score 侧，"
        "exit_c5_terminal 同族镜像）：冻结 v0-lattice 基因组 vs 等倍率基准，"
        "日簇配对 bootstrap + CI 三分，只能杀不能确认",
    ),
    "regime_style_study": (
        "study",
        "R43 0AMV 区间段的板块与股票风格（描述性条件化，不接交易引擎）：区间段"
        "切分（台账重放，首段/<5日/跨段丢弃）→ 41 维 as-of 价差（价格水平 7 维"
        "=未复权 raw_close，board 拆 4 维 signed）→ C1~C4（C4=伪段随机放置 + "
        "族内 max|t|，两族共用同组伪段）→ 四态；判定段不读（攒批协议未拍板）；"
        "板块层 880/881 指数排名 + 层级 C3",
    ),
    "score_filter_study": (
        "study",
        "R36 Phase 4 排序器→过滤器判据：前置剔除尾部 X%（X 网格与 4 测试对象"
        "写死）再让 V0 选 top20——P4-C1~C4 机械读数 + 随机过滤器真零假设"
        "对照 + 位移数/缺值率必报，pre2019 硬拒绝",
    ),
    "launch_point_study": ("engine", "起涨点 vs 0AMV regime 研究；**17 个模式开关**"),
    "m2_stop_sweep": (
        "driver",
        "M2 机制类改进扫描：分组跑对照并自动判定（subprocess 调 engine）；"
        "宇宙/窗口默认已钉死（#17，--no-* 显式关）",
    ),
    "run_bear_to_long_study": (
        "driver",
        "空头段识别未来赢家：枚举窗口对 → Pass1 → 跨窗 Pass2",
    ),
    "strategy_grid": (
        "driver",
        "因子 × 出场联合寻优：网格 = {scorer × entry_gate} × 出场轴，"
        "两阶段 top-k + --max-runs 预算（subprocess 调 engine；"
        "出场参数与 EXIT_RULES.json 同 schema，优胜配置可拷回 live）",
    ),
    "backtest_0amv_bear_regime": (
        "study",
        "0AMV 空头区间「只卖不买 + 反弹减仓」历史回测",
    ),
    "analyze_winner_features": (
        "study",
        "赢家特征反向研究：MACD/KDJ/DMI 在信号当时的判别力",
    ),
    "scan_signals_ytd": ("study", "年内信号扫描（reversal_k 事件 + 板块相位）"),
    "analyze_trades": ("study", "交易记录复盘分析（台账统计）"),
    "b1_fingerprint_study": (
        "study",
        "优秀 B1 指纹证据层回测（B1_DATA 正例召回与后续收益；R18）",
    ),
    "sector_inflow_study": (
        "study",
        "#26 活跃板块（多次上榜）× J<13 池：命中 vs 未命中 forward 收益对照",
    ),
    "score_return_study": (
        "study",
        "0AMV做多区间 J<13 信号：live技术分 vs BBI止盈收益相关性"
        "（⚠️ R11：读数仅供相对排序）",
    ),
    "winner_factor_study": (
        "study",
        "赢家半场因子富集：top-50% 票的 J<13 信号日单因子命中面板"
        "（复用 score_return_study 基建；⚠️ R3 纪律：须过半窗一致性）",
    ),
    "score_variants_study": (
        "study",
        "打分重构：V0~V3 变体（反向腿取反/证据重构/负向证据）× 预注册判据"
        "——TOP20% 赢家能否在得分上浮现（⚠️ R21：以篮子实测为准）",
    ),
    "amv_formula_check": (
        "diagnostic",
        "0AMV 论文公式验证：SMA(成交额,10,1)×动量项/1e7×0.835 能否复现 vdat"
        "（CLOSE 变体逐个试；可对上 ⇒ 可摆脱指南针客户端依赖）",
    ),
    "resonance3_study": (
        "study",
        "三面共振（基本面优∧技术强∧0AMV做多）交易层验证：两臂对照"
        "（j_low 基底 vs 共振 gate，PIT as-of；⚠️ R21：画像≠可交易）",
    ),
    "signal_context_study": (
        "study",
        "8 研究信号 × 三上下文维度（三面共振/空头前哨/技术高分）组内外加值验证："
        "离线读 strategy_grid 格子逐笔（不重跑回测），两窗同向预注册判读",
    ),
    "score_calibration_study": (
        "study",
        "R24 打分校准：逐腿边际分析（池内命中率/add-one/LOO margin）——"
        "离线读 trades JSON 零回测（--ablation --from-trades；⚠️ pre2019 只读不调参）",
    ),
    "score_stability_study": (
        "study",
        "R29 打分重建（预注册）：篮子胜率稳定≥40% 且盈亏比≥2.4——W1-W4 四候选"
        "（权重向 pre2019 不萎缩腿倾斜）× R29-C1~C4 判据（--phase2/--phase3 "
        "--from-trades；⚠️ pre2019 终审前不许碰，CLI 硬拒绝）",
    ),
    "score_combo_search_study": (
        "study",
        "R30 打分权重有界组合搜索（预注册）：5 正腿×5 档×负腿块二态 = 5702 组合"
        "（gcd 排序等价去重）× 加严筛选线 45%/2.6 + 灵敏度零翻转，幸存者 top 3 进"
        " pre2019 终审（--search/--final --from-trades；⚠️ 搜索族证据等级封顶 L3−）",
    ),
    "score_evolution_study": (
        "study",
        "R34 打分基因组裁决（TODO #61 预注册）：腿集合×权重格基因组编译成单条 DSL "
        "表达式（TS_RANK 归一加权和）复用 strategy_grid 单元格——双窗/±50% 灵敏度/"
        "随机臂对照全确定性；增量在新轴不在调权（⚠️ pre2019 终审段相交即拒跑）；"
        "--v0-lattice = R36 Phase 3 调权路（V0 计分键 × 倍率格，collect/score 拆分）",
    ),
    "b1_marks_v0_study": (
        "study",
        "R36 完美 B1 买点的 live 八段（V0 技术分）口径对照——全历史 as-of V0 "
        "× 同日全宇宙分布分位（诊断指标非判据；V0 臂机制同 score_evolution_study）",
    ),
    "b1_perfect_dataset": (
        "study",
        "R36 完美 B1 正例数据集 Phase 0 审计打印（B1_DATA 10 例接入审计；"
        "发现级材料 L1，验证走全宇宙双窗——详见 R36 预注册）",
    ),
    "indicator_cache": (
        "diagnostic",
        "指标盘缓存盘点（条目/占用/按电池分布；缓存本体由 backtest_factors "
        "--indicator-cache 生产——研究侧加速，live 不可用）",
    ),
    "factor_ic_profile": (
        "study",
        "因子 IC 画像（分诊镜）：SCORERS 19 键 + DSL 表达式的截面 RankIC/ICIR 与 "
        "horizon 衰减全因子可比表——回答「还有没有截面信号、值不值得花 trade-sim "
        "预算」（⚠️ 非晋级判据：晋级走双窗+三轴；读数 L3− 带幸存者偏差）",
    ),
    "qsx_resonance_study": (
        "study",
        "QSX/DKX 两层过滤三臂：①QSX>DKS 多头 ②「跌线就反弹」共振"
        "（出场=stop12+保本05+双中大阳分批+跌破QSX清仓，不用 BBI 清仓；⚠️ R11）",
    ),
    "adjust_diagnostic": (
        "diagnostic",
        "复权口径诊断：量化未复权数据对回测与选股的影响",
    ),
    "probe_data_sources": ("diagnostic", "数据源探针：实测可用性/耗时/返回形状"),
    "data_coverage_probe": (
        "diagnostic",
        "数据覆盖探针（TODO #91）：vipdoc 个股普查（按市场/板块组、first_date/"
        "eligible_date=满 60 根的 as-of 资格日、逐年 active+eligible）+ 板块指数"
        "（vipdoc 880/881 与 sector_index csv）+ 0AMV 台账最早/最晚——生产机跑"
        "一条命令回答「挖掘 A（2000~2016）数据能回溯到哪天」；holdout 段不读",
    ),
    "judgment_batch": (
        "diagnostic",
        "判定段批次锁（TODO #95，攒批协议的代码闸门）：open/close/status 管理"
        " judgment_batches.jsonl（入库 append-only）；7+1 终端读判定段 "
        "2017~2021 须带 --batch-id/--candidate-id + 冻结配置哈希，候选不在批/"
        "已读/批已关一律拒绝；末位候选读完自动关批",
    ),
    "random_baseline_study": (
        "study",
        "随机 DSL 表达式 baseline 裁决实验（R32/#71：LLM 增量证据的对照组；"
        "纯确定性不烧 token）",
    ),
    # ⚠️ stale 状态保留给未来用：首批三个（compare_signal_sets /
    #    scan_signal_backtest / m2_migrate_fingerprint）2026-08-12 已按
    #    待办 #44 owner 定案**删除**（机制保留：标 stale 会在列表与运行时提醒）。
}
ORDER = ["engine", "driver", "study", "diagnostic", "stale"]
LABEL = {
    "engine": "引擎",
    "driver": "驱动",
    "study": "研究",
    "diagnostic": "诊断",
    "stale": "⚠️ 存废待定",
}

# 短名别名：包目录 research/evolution/ 已占用 "evolution"（注册键必须等于
# 文件名，见 _listing 的存在性检查），CLI 文件叫 evolution_loop.py，给入口留短名。
ALIASES = {
    "evolution": "evolution_loop",
    "random_baseline": "random_baseline_study",
    "b1_marks_v0": "b1_marks_v0_study",
}


def _modes(name: str) -> list[str]:
    """从源码里抽出 `store_true` 开关 —— 它们是这个工具的**模式**。

    ⚠️ 用 AST 而不是正则：正则 `[^)]*` 在格式化折行/嵌套括号下会漏匹配
    （ruff format 统一排版后模式清单曾整段消失）。
    """
    import ast

    tree = ast.parse((HERE / f"{name}.py").read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
        ):
            continue
        if not any(
            kw.arg == "action"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value == "store_true"
            for kw in node.keywords
        ):
            continue
        for a in node.args:
            if (
                isinstance(a, ast.Constant)
                and isinstance(a.value, str)
                and a.value.startswith("--")
            ):
                out.add(a.value.removeprefix("--"))
    return sorted(out)


def _listing() -> int:
    print("研究 / 回测工具\n")
    print("  uv run python src/custos/research/__main__.py <名字> [参数...]\n")
    for kind in ORDER:
        names = [n for n, (k, _) in TOOLS.items() if k == kind]
        if not names:
            continue
        print(f"── {LABEL[kind]}")
        for n in names:
            missing = "" if (HERE / f"{n}.py").exists() else "   ⛔ 文件不存在"
            print(f"   {n:<28}{TOOLS[n][1]}{missing}")
            if (HERE / f"{n}.py").exists():
                ms = _modes(n)
                if len(ms) >= 4:
                    print(f"   {'':<28}模式（{len(ms)}）: {', '.join(ms)}")
        print()
    print("提示：模式开关是**互斥的运行模式**，不是普通选项 —— 先看这里再看 --help。")
    return 0


def main(argv: list[str] | None = None, freeze: bool = False) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    if not args or args[0] in {"-h", "--help", "list"}:
        return _listing()
    name, rest = ALIASES.get(args[0], args[0]), args[1:]
    if name not in TOOLS:
        print(f"未登记的工具: {name}\n", file=sys.stderr)
        _listing()
        return 2
    script = HERE / f"{name}.py"
    if not script.exists():
        print(f"⛔ 注册表里有 {name} 但文件不存在: {script}", file=sys.stderr)
        return 2
    if TOOLS[name][0] == "stale":
        print(
            f"⚠️ {name} 标记为**存废待定**（覆盖率 0% 或长期未动）——"
            f"结论不要直接采信。\n",
            file=sys.stderr,
        )
    # ⚠️ 用 subprocess 而不是 import：保住 m2_stop_sweep / adjust_diagnostic
    # 依赖的**内存隔离**（那个回测常被 OOM Kill），也让一个工具的 import 错误
    # 不会波及其余工具。cwd 固定到仓库根 —— 研究脚本的相对路径都以它为基准。
    if not freeze:
        return subprocess.run(
            [sys.executable, str(script), *rest], cwd=str(BASE)
        ).returncode
    # 代码冻结（v0.497，R40 事故：长跑中 git pull ⇒ 报告阶段惰性 import 新代码 ImportError）：
    # 启动时快照 src/custos，子工具与其 worker 一律从快照 import；以 -m 启动，
    # 使 spawn worker 重导入 __main__ 时也经快照（按路径启动会从磁盘重读脚本）。
    env = _freeze_env()
    return subprocess.run(
        [sys.executable, "-m", f"custos.research.{name}", *rest], cwd=str(BASE), env=env
    ).returncode


def _freeze_env() -> dict[str, str]:
    """快照 src/custos ⇒ 子进程环境（``CUSTOS_CODE_FREEZE`` + git HEAD）。"""
    import os  # noqa: PLC0415

    from custos.core import code_freeze as cf  # noqa: PLC0415
    from custos.core.paths import ARTIFACTS  # noqa: PLC0415

    env = dict(os.environ)
    if env.get(cf.ENV):  # 已在冻结中（嵌套调用）⇒ 沿用
        return env
    path = cf.freeze(HERE.parent, ARTIFACTS / "cache" / "code_freeze")
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(BASE),
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", "src"],
            cwd=str(BASE),
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head, dirty = "", ""
    env[cf.ENV] = str(path)
    # 冻结 finder 在 import 期打 WARN，早于各工具 main() 的 stdout/stderr reconfigure；
    # Windows 控制台默认编码下中文会被转义 ⇒ 子进程一律 UTF-8（与工具自身 reconfigure 同口径）
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env[cf.ENV + "_HEAD"] = head + ("+dirty" if dirty else "")
    print(
        f"[code-freeze] 代码已冻结 {path.stem}（HEAD {env[cf.ENV + '_HEAD'] or '?'}）"
        "——跑数期间 pull / 改代码不影响本次运行",
        file=sys.stderr,
    )
    return env


if __name__ == "__main__":
    import os as _os

    raise SystemExit(main(freeze=_os.environ.get("CUSTOS_CODE_FREEZE") != "off"))
