# 段末剔除偏差审计（2026-12-17，owner「可以，先设置成 200 个交易日看看效果」，TODO #148）

> 性质：方法审计，只作描述。**不替代任何单元的预注册判决，不复活已判否的单元。**
> 工具：`vol_exit_study` / `right_side_60m_study` 的 `--max-hold` / `--keep-open-end`（v0.696，缺省关闭 = 预注册口径逐位不变）。

## 为什么查

R52 / R55 / R57 的预注册口径是：任何一臂（或任何一档、任何一条随机进场路径）走到段末还没平仓，这条信号所有臂一起剔除（保配对）。
持有越久的臂越容易碰到段末，而持有久的往往是赢家，所以这条规则可能系统性剔掉一批赢家、对放长持有的臂不利。

线索来自 R55 与 R58 的对照（同信号集、同 B0 规则）：B0 的 B 段均值 R55 为 +0.03%（261,840 个信号）、R58 为 +1.34%（279,013 个信号），
差额几乎全是 R55 段末剔除的 17,180 条；倒推这批信号在 B0 下平均约 +21%（估），A 段被剔的约 +5.5%（估）。

## 审计口径

- 所有臂（含 B0）统一持有上限 200 个交易日（`time_stop_bars=200`；60 分钟引擎为进场后第 200 个交易日 15:00 收盘）。
- 200 天长于段末 90 天隔离带（约 60 个交易日），所以段末仍持仓的不再剔除，**按段末收盘标记**（原因 `open_end`）。
  段末标记已知偏正（`load_window.SEGMENT_BUFFER_DAYS` 注释），因此同时报每臂被标记的笔数。
- 其余（信号、判据件、随机臂、种子）同原单元。

## R57（开发机快照全宇宙，5,555 只票）

快照复现生产机 `r57_v1`：信号数 A 172,675 / B 375,289（生产 174,064 / 375,834），Δmargin 每臂每窗差 ≤0.1pp（S A +0.03 / 生产 +0.04，V2 A +2.84 / 生产 +2.94，B 段三臂几乎一致），可以用快照做对照。

| 臂 | 窗 | 原口径 Δmargin［95%］ | 审计口径 Δmargin［95%］ | 结局 原 → 审计 |
|---|---|---|---|---|
| S | A | +0.03pp［−0.05，+0.11］ | +0.02pp［−0.05，+0.10］ | falsified → falsified |
| S | B | +0.21pp［+0.16，+0.27］ | +0.12pp［+0.07，+0.18］ | |
| V1 | A | +1.25pp［+0.74，+1.74］ | +1.58pp［+1.12，+2.01］ | falsified → falsified |
| V1 | B | −1.43pp［−1.66，−1.20］ | −1.46pp［−1.68，−1.22］ | |
| V2 | A | +2.84pp［+2.11，+3.55］ | +3.21pp［+2.50，+3.93］ | falsified → falsified |
| V2 | B | −4.01pp［−4.33，−3.66］ | −3.95pp［−4.29，−3.62］ | |

- 审计口径不再剔信号：A 172,675 → 189,194、B 375,289 → 392,664（原口径剔除 16,519 / 17,375）。
- 段末标记的笔数很少：B0 / S 为 A 165、B 2；V1 为 A 627、B 8；V2 为 A 3,207、B 296。触到 200 天上限的：V1 A 23 / B 1，V2 A 290 / B 605。
- 原口径剔得多，是因为剔除看的是 46 档里任何一档（最宽的 BBI 下移 8% 持有最久），不只是三条候选臂。
- B0 自身的 margin 升高：A 7.42 → 8.73pp、B 4.33 → 5.67pp。被剔的信号在现行出场下也偏好。
- 逐年（B 段）与 C4 状态都不变：V1 / V2 2022~2025 每年仍为负，S 仍是 2022、2023 反向。

**R57 的读法**：段末剔除确实压低了绝对水平，并对放长持有的臂略不利（V1 / V2 的 A 段 +0.3~0.4pp），但 Δ 的方向和三臂判决都不变，R57 判否成立。

## R55（待生产机，需要 60 分钟缓存）

R55 的剔除比 R57 更集中在大赢家上（见上「为什么查」），影响可能更大。命令见 runbook「段末剔除偏差审计」。

## 待定

R55 审计读数出来后，owner 定新单元是否默认改用「统一持有上限 + 段末标记」代替「段末同剔」。

## 回填

- 开发机快照：`results/R57/r57_snap_orig.json`（原口径复现）、`results/R57/r57_audit_cap200_snap.json`（审计口径）。两次运行都在 v0.696 未提交代码上（`git_dirty=true`），审计开关缺省关闭时与 v0.695 逐位相同。

<!-- digest:results/R57/r57_snap_orig.json -->
**跑数摘要** `r57_snap_orig`（kind=r57，产物 `_vol_exit__snap_orig.json` sha256 `9191458d47a13b09`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `arms.S.C1` | true |
| `arms.S.C2` | false |
| `arms.S.C3` | false |
| `arms.S.beats_fixed_twin` | null |
| `arms.S.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -1.6772120645630606e-05, "state": "confirmed_pass", "threshold": 0.0005980185493865697} |
| `arms.S.merged_delta` | 0.0015291904991448502 |
| `arms.S.tail_ok` | true |
| `arms.S.verdict` | "falsified" |
| `arms.S.windows` | {"mining_a": {"delta": 0.00029658240280899806, "hi": 0.0010580610195930274, "lo": -0.0005012509353071223, "margin": 0.07452846454896733, "margin_b0": 0.07423188214615833, "mean_ret": 1.2132, "n_big": 10401, "n_big_b0": 10523, "n_clusters": 64437, "n_trades": 172675, "p_loss": 0.1452, "p_loss_b0": 0.186}, "mining_b": {"delta": 0.0021134439896031143, "hi": 0.0027101171286230837, "lo": 0.001574917332766035, "margin": 0.045396146856177155, "margin_b0": 0.04328270286657404, "mean_ret": 0.7088, "n_big": 23225, "n_big_b0": 23411, "n_clusters": 100155, "n_trades": 375289, "p_loss": 0.1482, "p_loss_b0": 0.1942}} |
| `arms.S.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.005979959163048262, "judged": true, "lo": -0.008233215344043771, "n_clusters": 19987, "point": -0.007067939922638378, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.0018609764260920667, "judged": true, "lo": -0.004917129147357096, "n_clusters": 32522, "point": -0.0033635697722786406, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": 0.005510974565325644, "judged": true, "lo": 0.003569717564900629, "n_clusters": 23875, "point": 0.004598502518941505, "same_direction": true, "significantly_reversed": false}, "2025": {"hi": 8.521028725086802e-05, "judged": true, "lo": -0.0017347031310957315, "n_clusters": 10104, "point": -0.0007269625762264531, "same_direction": false, "significantly_reversed": false}}} |
| `arms.V1.C1` | true |
| `arms.V1.C2` | false |
| `arms.V1.C3` | false |
| `arms.V1.beats_fixed_twin` | true |
| `arms.V1.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.007972330561924701, "state": "confirmed_pass", "threshold": -0.006743803436442597} |
| `arms.V1.merged_delta` | -0.004851892578466299 |
| `arms.V1.tail_ok` | true |
| `arms.V1.verdict` | "falsified" |
| `arms.V1.windows` | {"mining_a": {"delta": 0.012502728993852963, "hi": 0.01741103828439612, "lo": 0.0074013370585965955, "margin": 0.0867346111400113, "margin_b0": 0.07423188214615833, "mean_ret": 1.9258, "n_big": 14512, "n_big_b0": 10523, "n_clusters": 64437, "n_trades": 172675, "p_loss": 0.2012, "p_loss_b0": 0.186}, "mining_b": {"delta": -0.014326585800815805, "hi": -0.011951971059748793, "lo": -0.01663271620175897, "margin": 0.028956117065758236, "margin_b0": 0.04328270286657404, "mean_ret": 0.5773, "n_big": 30089, "n_big_b0": 23411, "n_clusters": 100155, "n_trades": 375289, "p_loss": 0.2093, "p_loss_b0": 0.1942}} |
| `arms.V1.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.012640807869963515, "judged": true, "lo": -0.02479108948641475, "n_clusters": 19987, "point": -0.018845104770703003, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.01226500068495164, "judged": true, "lo": -0.024574218912361702, "n_clusters": 32522, "point": -0.018967912364032058, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.004731673423279397, "judged": true, "lo": -0.011806056108055503, "n_clusters": 23875, "point": -0.008417035497552627, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.034407781146542145, "judged": true, "lo": -0.0543409172223343, "n_clusters": 10104, "point": -0.04435956253064405, "same_direction": false, "significantly_reversed": true}}} |
| `arms.V2.C1` | true |
| `arms.V2.C2` | false |
| `arms.V2.C3` | false |
| `arms.V2.beats_fixed_twin` | true |
| `arms.V2.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.013444328491011903, "state": "confirmed_fail", "threshold": -0.01207122179744008} |
| `arms.V2.merged_delta` | -0.013703994661342922 |
| `arms.V2.tail_ok` | true |
| `arms.V2.verdict` | "falsified" |
| `arms.V2.windows` | {"mining_a": {"delta": 0.028440041034601488, "hi": 0.03552856868181366, "lo": 0.02110324619510017, "margin": 0.10267192318075982, "margin_b0": 0.07423188214615833, "mean_ret": 3.3564, "n_big": 20122, "n_big_b0": 10523, "n_clusters": 64437, "n_trades": 172675, "p_loss": 0.2588, "p_loss_b0": 0.186}, "mining_b": {"delta": -0.04012649705463117, "hi": -0.03661649622451387, "lo": -0.04327896869082908, "margin": 0.0031562058119428693, "margin_b0": 0.04328270286657404, "mean_ret": 0.0813, "n_big": 36043, "n_big_b0": 23411, "n_clusters": 100155, "n_trades": 375289, "p_loss": 0.2808, "p_loss_b0": 0.1942}} |
| `arms.V2.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.061228990154734216, "judged": true, "lo": -0.07812476629805419, "n_clusters": 19987, "point": -0.06946151842757697, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.020350811258091923, "judged": true, "lo": -0.03567856521775056, "n_clusters": 32522, "point": -0.02842725268906074, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.03522552478126602, "judged": true, "lo": -0.044672741512338035, "n_clusters": 23875, "point": -0.03959781222851377, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.0592155845475019, "judged": true, "lo": -0.08427555861459872, "n_clusters": 10104, "point": -0.07172473393362427, "same_direction": false, "significantly_reversed": true}}} |
| `audit` | null |
| `controls` | {"F1": {"mining_a": {"delta": 0.008378067480848128, "hi": 0.013195901991900317, "lo": 0.0036563019894497646, "margin": 0.08260994962700646, "margin_b0": 0.07423188214615833, "mean_ret": 1.7805, "n_big": 14175, "n_big_b0": 10523, "n_clusters": 64437, "n_trades": 172675, "p_loss": 0.1969, "p_loss_b0": 0.186}, "mining_b": {"delta": -0.014952120676693603, "hi": -0.012761181408018072, "lo": -0.01709834267180351, "margin": 0.028330582189880438, "margin_b0": 0.04328270286657404, "mean_ret": 0.552, "n_big": 29255, "n_big_b0": 23411, "n_clusters": 100155, "n_trades": 375289, "p_loss": 0.2052, "p_loss_b0": 0.1942}}, "F2": {"mining_a": {"delta": 0.022146896358833018, "hi": 0.029880411906605862, "lo": 0.01465008063167957, "margin": 0.09637877850499135, "margin_b0": 0.07423188214615833, "mean_ret": 3.2068, "n_big": 21138, "n_big_b0": 10523, "n_clusters": 64437, "n_trades": 172675, "p_loss": 0.2662, "p_loss_b0": 0.186}, "mining_b": {"delta": -0.042478597625866865, "hi": -0.038912357940768486, "lo": -0.0456215331802292, "margin": 0.0008041052407071758, "margin_b0": 0.04328270286657404, "mean_ret": 0.0207, "n_big": 36427, "n_big_b0": 23411, "n_clusters": 100155, "n_trades": 375289, "p_loss": 0.2747, "p_loss_b0": 0.1942}}} |
| `cost_sensitivity` | {"base_bps": 25.0, "deltas": {"F1_vs_B0_mining_a": {"base": 0.00838, "flip": false, "side": 0.0116}, "F1_vs_B0_mining_b": {"base": -0.01495, "flip": false, "side": -0.01175}, "F2_vs_B0_mining_a": {"base": 0.02215, "flip": false, "side": 0.02976}, "F2_vs_B0_mining_b": {"base": -0.04248, "flip": false, "side": -0.03577}, "S_vs_B0_mining_a": {"base": 0.0003, "flip": false, "side": 0.00012}, "S_vs_B0_mining_b": {"base": 0.00211, "flip": false, "side": 0.00191}, "V1_vs_B0_mining_a": {"base": 0.0125, "flip": false, "side": 0.01588}, "V1_vs_B0_mining_b": {"base": -0.01433, "flip": false, "side": -0.01088}, "V2_vs_B0_mining_a": {"base": 0.02844, "flip": false, "side": 0.03567}, "V2_vs_B0_mining_b": {"base": -0.04013, "flip": false, "side": -0.03342}}, "side_bps": 50.0} |
| `criteria_version` | "v0.689" |
| `desc` | {"B0": {"mining_a": {"exit_mix": {"hold_mean": 13.56, "reasons": {"bbi_exit": 140724, "stop": 31951}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 57558}, "low": {"delta": 0.0, "n": 57559}, "mid": {"delta": 0.0, "n": 57558}}, "terciles_sigma60": {"high": {"delta": 0.0, "n": 57558}, "low": {"delta": 0.0, "n": 57559}, "mid": {"delta": 0.0, "n": 57558}}}, "mining_b": {"exit_mix": {"hold_mean": 13.99, "reasons": {"bbi_exit": 302675, "stop": 72614}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 125096}, "low": {"delta": 0.0, "n": 125097}, "mid": {"delta": 0.0, "n": 125096}}, "terciles_sigma60": {"high": {"delta": 0.0, "n": 125096}, "low": {"delta": 0.0, "n": 125097}, "mid": {"delta": 0.0, "n": 125096}}}}, "F1": {"mining_a": {"exit_mix": {"hold_mean": 18.78, "reasons": {"bbi_exit": 139005, "stop": 33670}}, "terciles_sigma120": {"high": {"delta": 0.00781, "n": 57558}, "low": {"delta": 0.00722, "n": 57559}, "mid": {"delta": 0.01101, "n": 57558}}, "terciles_sigma60": {"high": {"delta": 0.00183, "n": 57558}, "low": {"delta": 0.02324, "n": 57559}, "mid": {"delta": 0.01237, "n": 57558}}}, "mining_b": {"exit_mix": {"hold_mean": 18.68, "reasons": {"bbi_exit": 298976, "stop": 76313}}, "terciles_sigma120": {"high": {"delta": -0.01411, "n": 125096}, "low": {"delta": -0.00286, "n": 125097}, "mid": {"delta": -0.01342, "n": 125096}}, "terciles_sigma60": {"high": {"delta": -0.01632, "n": 125096}, "low": {"delta": -0.00383, "n": 125097}, "mid": {"delta": -0.00869, "n": 125096}}}}, "F2": {"mining_a": {"exit_mix": {"hold_mean": 30.59, "reasons": {"bbi_exit": 127530, "stop": 45145}}, "terciles_sigma120": {"high": {"delta": 0.02792, "n": 57558}, "low": {"delta": 0.0232, "n": 57559}, "mid": {"delta": 0.01919, "n": 57558}}, "terciles_sigma60": {"high": {"delta": 0.00021, "n": 57558}, "low": {"delta": 0.06221, "n": 57559}, "mid": {"delta": 0.02443, "n": 57558}}}, "mining_b": {"exit_mix": {"hold_mean": 29.39, "reasons": {"bbi_exit": 274017, "stop": 101272}}, "terciles_sigma120": {"high": {"delta": -0.03963, "n": 125096}, "low": {"delta": -0.01672, "n": 125097}, "mid": {"delta": -0.04532, "n": 125096}}, "terciles_sigma60": {"high": {"delta": -0.04258, "n": 125096}, "low": {"delta": -0.01981, "n": 125097}, "mid": {"delta": -0.03735, "n": 125096}}}}, "S": {"mining_a": {"exit_mix": {"hold_mean": 13.03, "reasons": {"bbi_exit": 136385, "stop": 36290}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 57558}, "low": {"delta": -0.00016, "n": 57559}, "mid": {"delta": 0.00054, "n": 57558}}, "terciles_sigma60": {"high": {"delta": -0.0001, "n": 57558}, "low": {"delta": 0.00301, "n": 57559}, "mid": {"delta": -0.00222, "n": 57558}}}, "mining_b": {"exit_mix": {"hold_mean": 13.49, "reasons": {"bbi_exit": 292618, "stop": 82671}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 125096}, "low": {"delta": 0.00462, "n": 125097}, "mid": {"delta": 0.0003, "n": 125096}}, "terciles_sigma60": {"high": {"delta": -0.0, "n": 125096}, "low": {"delta": 0.00181, "n": 125097}, "mid": {"delta": 0.00331, "n": 125096}}}}, "V1": {"mining_a": {"exit_mix": {"hold_mean": 18.79, "reasons": {"bbi_exit": 138278, "stop": 34397}}, "terciles_sigma120": {"high": {"delta": 0.01734, "n": 57558}, "low": {"delta": 0.00167, "n": 57559}, "mid": {"delta": 0.01088, "n": 57558}}, "terciles_sigma60": {"high": {"delta": 0.00322, "n": 57558}, "low": {"delta": 0.01998, "n": 57559}, "mid": {"delta": 0.01915, "n": 57558}}}, "mining_b": {"exit_mix": {"hold_mean": 18.89, "reasons": {"bbi_exit": 297388, "stop": 77901}}, "terciles_sigma120": {"high": {"delta": -0.02507, "n": 125096}, "low": {"delta": 0.00098, "n": 125097}, "mid": {"delta": -0.01486, "n": 125096}}, "terciles_sigma60": {"high": {"delta": -0.02504, "n": 125096}, "low": {"delta": 0.00172, "n": 125097}, "mid": {"delta": -0.01123, "n": 125096}}}}, "V2": {"mining_a": {"exit_mix": {"hold_mean": 27.54, "reasons": {"bbi_exit": 128517, "stop": 44158}}, "terciles_sigma120": {"high": {"delta": 0.04221, "n": 57558}, "low": {"delta": 0.00995, "n": 57559}, "mid": {"delta": 0.01904, "n": 57558}}, "terciles_sigma60": {"high": {"delta": 0.00526, "n": 57558}, "low": {"delta": 0.05715, "n": 57559}, "mid": {"delta": 0.03654, "n": 57558}}}, "mining_b": {"exit_mix": {"hold_mean": 27.27, "reasons": {"bbi_exit": 270883, "stop": 104406}}, "terciles_sigma120": {"high": {"delta": -0.05858, "n": 125096}, "low": {"delta": -0.00948, "n": 125097}, "mid": {"delta": -0.04461, "n": 125096}}, "terciles_sigma60": {"high": {"delta": -0.06121, "n": 125096}, "low": {"delta": -0.0126, "n": 125097}, "mid": {"delta": -0.03358, "n": 125096}}}}} |
| `n_edge_dropped` | {"mining_a": 16519, "mining_b": 17375} |
| `n_no_sigma` | {"mining_a": 8302, "mining_b": 10130} |
| `n_signals` | {"mining_a": 172675, "mining_b": 375289} |
| `power` | {"mining_a": {"mde_pp": {"1.0": 0.39, "1.5": 0.47, "2.0": 0.55}, "n_b0": 172675, "n_clusters": 64437, "wr_b0": 0.4455}, "mining_b": {"mde_pp": {"1.0": 0.31, "1.5": 0.38, "2.0": 0.44}, "n_b0": 375289, "n_clusters": 100155, "wr_b0": 0.4238}} |
| `provenance.cmdline` | "/home/gh/agent/Custos/src/custos/research/vol_exit_study.py --universe-local --warm-procs 10 --tag snap_orig --out-dir artifacts/logs/dev_smoke/edge_audit" |
| `provenance.data_last_date` | "2026-06-05" |
| `provenance.git_dirty` | true |
| `provenance.git_sha` | "08d945f463" |
| `provenance.n_codes` | 5555 |
| `provenance.universe_rule` | "local_vipdoc" |
| `provenance.universe_sha256` | "02a32ab303dcc7a2" |
| `sigma_bars` | 120 |
| `sigma_med` | 0.026927175704476867 |
| `stop_range` | [7.0, 10.0] |
| `verdicts` | {"S": "falsified", "V1": "falsified", "V2": "falsified"} |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
<!-- /digest -->

<!-- digest:results/R57/r57_audit_cap200_snap.json -->
**跑数摘要** `r57_audit_cap200_snap`（kind=r57，产物 `_vol_exit__snap_cap200.json` sha256 `15cd28b7a81fa314`，digest v1；数字只来自产物，勿手改）

| 字段 | 值 |
|---|---|
| `arms.S.C1` | true |
| `arms.S.C2` | false |
| `arms.S.C3` | false |
| `arms.S.beats_fixed_twin` | null |
| `arms.S.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.0003625477128617327, "state": "confirmed_pass", "threshold": 0.00011719313888070015} |
| `arms.S.merged_delta` | 0.0008947393916733382 |
| `arms.S.tail_ok` | true |
| `arms.S.verdict` | "falsified" |
| `arms.S.windows` | {"mining_a": {"delta": 0.0002164337781203618, "hi": 0.0009897933855057327, "lo": -0.0005226563551986516, "margin": 0.08748829754163473, "margin_b0": 0.08727186376351437, "mean_ret": 1.369, "n_big": 11092, "n_big_b0": 11211, "n_clusters": 69063, "n_trades": 189194, "p_loss": 0.1336, "p_loss_b0": 0.1698}, "mining_b": {"delta": 0.0012235447590161486, "hi": 0.0017756613761973335, "lo": 0.0006804241321168886, "margin": 0.05787956318884707, "margin_b0": 0.05665601842983092, "mean_ret": 0.8977, "n_big": 24819, "n_big_b0": 25016, "n_clusters": 104614, "n_trades": 392664, "p_loss": 0.1428, "p_loss_b0": 0.1856}} |
| `arms.S.yearly_b` | {"agree": 1, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.00586698342899776, "judged": true, "lo": -0.00803575386994607, "n_clusters": 20492, "point": -0.007053047156683423, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.001965083006588151, "judged": true, "lo": -0.004737432587522643, "n_clusters": 33117, "point": -0.003462229292970742, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": 0.004422771419385334, "judged": true, "lo": 0.0023800328561302377, "n_clusters": 25306, "point": 0.0035158263801152168, "same_direction": true, "significantly_reversed": false}, "2025": {"hi": -0.0008050251635604307, "judged": true, "lo": -0.0029622337088341154, "n_clusters": 11264, "point": -0.001887033731655996, "same_direction": false, "significantly_reversed": true}}} |
| `arms.V1.C1` | true |
| `arms.V1.C2` | false |
| `arms.V1.C3` | false |
| `arms.V1.beats_fixed_twin` | false |
| `arms.V1.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.0057459639544360785, "state": "confirmed_pass", "threshold": -0.004794456332324781} |
| `arms.V1.merged_delta` | -0.003815245850892768 |
| `arms.V1.tail_ok` | true |
| `arms.V1.verdict` | "falsified" |
| `arms.V1.windows` | {"mining_a": {"delta": 0.01578143644295843, "hi": 0.0200760659380421, "lo": 0.011220328665844664, "margin": 0.1030533002064728, "margin_b0": 0.08727186376351437, "mean_ret": 2.1938, "n_big": 16010, "n_big_b0": 11211, "n_clusters": 69063, "n_trades": 189194, "p_loss": 0.1836, "p_loss_b0": 0.1698}, "mining_b": {"delta": -0.01455123076283793, "hi": -0.012226972561658944, "lo": -0.016822163362124474, "margin": 0.04210478766699299, "margin_b0": 0.05665601842983092, "mean_ret": 0.8307, "n_big": 32278, "n_big_b0": 25016, "n_clusters": 104614, "n_trades": 392664, "p_loss": 0.2001, "p_loss_b0": 0.1856}} |
| `arms.V1.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.013175682276159022, "judged": true, "lo": -0.02481214384844896, "n_clusters": 20492, "point": -0.018790336234442206, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.013161578175862111, "judged": true, "lo": -0.02488888311420257, "n_clusters": 33117, "point": -0.018880582846126648, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.0037219153802577347, "judged": true, "lo": -0.010823194608587508, "n_clusters": 25306, "point": -0.007265606466701269, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.034428109993658744, "judged": true, "lo": -0.0531836522670658, "n_clusters": 11264, "point": -0.04307153952690196, "same_direction": false, "significantly_reversed": true}}} |
| `arms.V2.C1` | true |
| `arms.V2.C2` | false |
| `arms.V2.C3` | false |
| `arms.V2.beats_fixed_twin` | false |
| `arms.V2.c4` | {"evaluated": 200, "m": 3, "pool_n": 200, "pool_p50": -0.010408515151717923, "state": "confirmed_fail", "threshold": -0.00882926203874207} |
| `arms.V2.merged_delta` | -0.012249190628412732 |
| `arms.V2.tail_ok` | true |
| `arms.V2.verdict` | "falsified" |
| `arms.V2.windows` | {"mining_a": {"delta": 0.03211917814372506, "hi": 0.039325986509471014, "lo": 0.025007721516794798, "margin": 0.11939104190723943, "margin_b0": 0.08727186376351437, "mean_ret": 3.6608, "n_big": 22486, "n_big_b0": 11211, "n_clusters": 69063, "n_trades": 189194, "p_loss": 0.2362, "p_loss_b0": 0.1698}, "mining_b": {"delta": -0.039526568114172655, "hi": -0.03618297044595416, "lo": -0.04293851049996698, "margin": 0.017129450315658268, "margin_b0": 0.05665601842983092, "mean_ret": 0.4345, "n_big": 39048, "n_big_b0": 25016, "n_clusters": 104614, "n_trades": 392664, "p_loss": 0.2683, "p_loss_b0": 0.1856}} |
| `arms.V2.yearly_b` | {"agree": 0, "evidence": "judged", "judged": 4, "ok": false, "reversed_years": [2022, 2023, 2024, 2025], "rule": "近年 2022~2025 逐年：可判年（簇 ≥30）同向（>0）占比 ≥0.75；任何一年 95% 上界 <0 即不过", "years": {"2022": {"hi": -0.05942603519235694, "judged": true, "lo": -0.07481246219213211, "n_clusters": 20492, "point": -0.06711307694828123, "same_direction": false, "significantly_reversed": true}, "2023": {"hi": -0.02097152125458837, "judged": true, "lo": -0.035455144766307914, "n_clusters": 33117, "point": -0.027794511003977562, "same_direction": false, "significantly_reversed": true}, "2024": {"hi": -0.03249864538622019, "judged": true, "lo": -0.04163627202117636, "n_clusters": 25306, "point": -0.037105585016144055, "same_direction": false, "significantly_reversed": true}, "2025": {"hi": -0.054591287050966546, "judged": true, "lo": -0.07822622058618614, "n_clusters": 11264, "point": -0.06592841691075571, "same_direction": false, "significantly_reversed": true}}} |
| `audit` | {"keep_open_end": true, "max_hold": 200, "note": "段末剔除偏差审计：所有臂统一持有上限 + 段末未平按收盘标记；只作描述，不替代预注册判决"} |
| `controls` | {"F1": {"mining_a": {"delta": 0.011696768501313903, "hi": 0.01569742800693834, "lo": 0.007483698647776188, "margin": 0.09896863226482827, "margin_b0": 0.08727186376351437, "mean_ret": 2.0456, "n_big": 15446, "n_big_b0": 11211, "n_clusters": 69063, "n_trades": 189194, "p_loss": 0.1797, "p_loss_b0": 0.1698}, "mining_b": {"delta": -0.013791266231156174, "hi": -0.011746811921416259, "lo": -0.01577467318677848, "margin": 0.04286475219867475, "margin_b0": 0.05665601842983092, "mean_ret": 0.8306, "n_big": 31740, "n_big_b0": 25016, "n_clusters": 104614, "n_trades": 392664, "p_loss": 0.1961, "p_loss_b0": 0.1856}}, "F2": {"mining_a": {"delta": 0.02516092469333603, "hi": 0.032405750952784966, "lo": 0.018537536361702404, "margin": 0.1124327884568504, "margin_b0": 0.08727186376351437, "mean_ret": 3.4908, "n_big": 23204, "n_big_b0": 11211, "n_clusters": 69063, "n_trades": 189194, "p_loss": 0.2424, "p_loss_b0": 0.1698}, "mining_b": {"delta": -0.037333640941371926, "hi": -0.033919116740457465, "lo": -0.04068703891154458, "margin": 0.019322377488458997, "margin_b0": 0.05665601842983092, "mean_ret": 0.4928, "n_big": 40400, "n_big_b0": 25016, "n_clusters": 104614, "n_trades": 392664, "p_loss": 0.2621, "p_loss_b0": 0.1856}}} |
| `cost_sensitivity` | {"base_bps": 25.0, "deltas": {"F1_vs_B0_mining_a": {"base": 0.0117, "flip": false, "side": 0.01504}, "F1_vs_B0_mining_b": {"base": -0.01379, "flip": false, "side": -0.01057}, "F2_vs_B0_mining_a": {"base": 0.02516, "flip": false, "side": 0.03293}, "F2_vs_B0_mining_b": {"base": -0.03733, "flip": false, "side": -0.03057}, "S_vs_B0_mining_a": {"base": 0.00022, "flip": false, "side": 4e-05}, "S_vs_B0_mining_b": {"base": 0.00122, "flip": false, "side": 0.00105}, "V1_vs_B0_mining_a": {"base": 0.01578, "flip": false, "side": 0.01928}, "V1_vs_B0_mining_b": {"base": -0.01455, "flip": false, "side": -0.01114}, "V2_vs_B0_mining_a": {"base": 0.03212, "flip": false, "side": 0.03953}, "V2_vs_B0_mining_b": {"base": -0.03953, "flip": false, "side": -0.0328}}, "side_bps": 50.0} |
| `criteria_version` | "v0.689" |
| `desc` | {"B0": {"mining_a": {"exit_mix": {"hold_mean": 13.87, "reasons": {"bbi_exit": 157078, "open_end": 165, "stop": 31951}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 63065}, "low": {"delta": 0.0, "n": 63065}, "mid": {"delta": 0.0, "n": 63064}}, "terciles_sigma60": {"high": {"delta": 0.0, "n": 63065}, "low": {"delta": 0.0, "n": 63065}, "mid": {"delta": 0.0, "n": 63064}}}, "mining_b": {"exit_mix": {"hold_mean": 14.2, "reasons": {"bbi_exit": 320048, "open_end": 2, "stop": 72614}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 130888}, "low": {"delta": 0.0, "n": 130888}, "mid": {"delta": 0.0, "n": 130888}}, "terciles_sigma60": {"high": {"delta": 0.0, "n": 130888}, "low": {"delta": 0.0, "n": 130888}, "mid": {"delta": 0.0, "n": 130888}}}}, "F1": {"mining_a": {"exit_mix": {"hold_mean": 19.91, "reasons": {"bbi_exit": 154894, "open_end": 578, "stop": 33670, "time_stop": 52}}, "terciles_sigma120": {"high": {"delta": 0.0122, "n": 63065}, "low": {"delta": 0.01009, "n": 63065}, "mid": {"delta": 0.01429, "n": 63064}}, "terciles_sigma60": {"high": {"delta": 0.00398, "n": 63065}, "low": {"delta": 0.02784, "n": 63065}, "mid": {"delta": 0.01495, "n": 63064}}}, "mining_b": {"exit_mix": {"hold_mean": 19.34, "reasons": {"bbi_exit": 316232, "open_end": 101, "stop": 76313, "time_stop": 18}}, "terciles_sigma120": {"high": {"delta": -0.0135, "n": 130888}, "low": {"delta": -0.00165, "n": 130888}, "mid": {"delta": -0.01415, "n": 130888}}, "terciles_sigma60": {"high": {"delta": -0.01666, "n": 130888}, "low": {"delta": -0.00385, "n": 130888}, "mid": {"delta": -0.00796, "n": 130888}}}}, "F2": {"mining_a": {"exit_mix": {"hold_mean": 32.27, "reasons": {"bbi_exit": 139800, "open_end": 3556, "stop": 45027, "time_stop": 811}}, "terciles_sigma120": {"high": {"delta": 0.03265, "n": 63065}, "low": {"delta": 0.02243, "n": 63065}, "mid": {"delta": 0.02447, "n": 63064}}, "terciles_sigma60": {"high": {"delta": 0.00484, "n": 63065}, "low": {"delta": 0.0609, "n": 63065}, "mid": {"delta": 0.02798, "n": 63064}}}, "mining_b": {"exit_mix": {"hold_mean": 31.33, "reasons": {"bbi_exit": 287472, "open_end": 1506, "stop": 101107, "time_stop": 2579}}, "terciles_sigma120": {"high": {"delta": -0.039, "n": 130888}, "low": {"delta": -0.00694, "n": 130888}, "mid": {"delta": -0.0452, "n": 130888}}, "terciles_sigma60": {"high": {"delta": -0.04308, "n": 130888}, "low": {"delta": -0.01143, "n": 130888}, "mid": {"delta": -0.03599, "n": 130888}}}}, "S": {"mining_a": {"exit_mix": {"hold_mean": 13.38, "reasons": {"bbi_exit": 152778, "open_end": 165, "stop": 36251}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 63065}, "low": {"delta": 2e-05, "n": 63065}, "mid": {"delta": 0.00014, "n": 63064}}, "terciles_sigma60": {"high": {"delta": -0.00018, "n": 63065}, "low": {"delta": 0.00295, "n": 63065}, "mid": {"delta": -0.0021, "n": 63064}}}, "mining_b": {"exit_mix": {"hold_mean": 13.69, "reasons": {"bbi_exit": 309618, "open_end": 2, "stop": 83044}}, "terciles_sigma120": {"high": {"delta": 0.0, "n": 130888}, "low": {"delta": 0.00208, "n": 130888}, "mid": {"delta": 0.00045, "n": 130888}}, "terciles_sigma60": {"high": {"delta": 2e-05, "n": 130888}, "low": {"delta": -0.00053, "n": 130888}, "mid": {"delta": 0.00295, "n": 130888}}}}, "V1": {"mining_a": {"exit_mix": {"hold_mean": 20.06, "reasons": {"bbi_exit": 154148, "open_end": 627, "stop": 34396, "time_stop": 23}}, "terciles_sigma120": {"high": {"delta": 0.02105, "n": 63065}, "low": {"delta": 0.00417, "n": 63065}, "mid": {"delta": 0.01482, "n": 63064}}, "terciles_sigma60": {"high": {"delta": 0.00632, "n": 63065}, "low": {"delta": 0.02454, "n": 63065}, "mid": {"delta": 0.02172, "n": 63064}}}, "mining_b": {"exit_mix": {"hold_mean": 19.27, "reasons": {"bbi_exit": 314754, "open_end": 8, "stop": 77901, "time_stop": 1}}, "terciles_sigma120": {"high": {"delta": -0.02427, "n": 130888}, "low": {"delta": 0.00018, "n": 130888}, "mid": {"delta": -0.01551, "n": 130888}}, "terciles_sigma60": {"high": {"delta": -0.0253, "n": 130888}, "low": {"delta": -0.00067, "n": 130888}, "mid": {"delta": -0.0106, "n": 130888}}}}, "V2": {"mining_a": {"exit_mix": {"hold_mean": 30.04, "reasons": {"bbi_exit": 141552, "open_end": 3207, "stop": 44145, "time_stop": 290}}, "terciles_sigma120": {"high": {"delta": 0.04592, "n": 63065}, "low": {"delta": 0.01259, "n": 63065}, "mid": {"delta": 0.02464, "n": 63064}}, "terciles_sigma60": {"high": {"delta": 0.01006, "n": 63065}, "low": {"delta": 0.05861, "n": 63065}, "mid": {"delta": 0.04, "n": 63064}}}, "mining_b": {"exit_mix": {"hold_mean": 27.9, "reasons": {"bbi_exit": 287446, "open_end": 296, "stop": 104317, "time_stop": 605}}, "terciles_sigma120": {"high": {"delta": -0.05669, "n": 130888}, "low": {"delta": -0.00969, "n": 130888}, "mid": {"delta": -0.04405, "n": 130888}}, "terciles_sigma60": {"high": {"delta": -0.06081, "n": 130888}, "low": {"delta": -0.01432, "n": 130888}, "mid": {"delta": -0.0322, "n": 130888}}}}} |
| `n_edge_dropped` | {"mining_a": 0, "mining_b": 0} |
| `n_no_sigma` | {"mining_a": 8302, "mining_b": 10130} |
| `n_signals` | {"mining_a": 189194, "mining_b": 392664} |
| `power` | {"mining_a": {"mde_pp": {"1.0": 0.38, "1.5": 0.46, "2.0": 0.53}, "n_b0": 189194, "n_clusters": 69063, "wr_b0": 0.4574}, "mining_b": {"mde_pp": {"1.0": 0.3, "1.5": 0.37, "2.0": 0.43}, "n_b0": 392664, "n_clusters": 104614, "wr_b0": 0.4332}} |
| `provenance.cmdline` | "/home/gh/agent/Custos/src/custos/research/vol_exit_study.py --universe-local --warm-procs 10 --max-hold 200 --keep-open-end --tag snap_cap200 --out-dir artifacts/logs/dev_smoke/edge_audit" |
| `provenance.data_last_date` | "2026-06-05" |
| `provenance.git_dirty` | true |
| `provenance.git_sha` | "08d945f463" |
| `provenance.n_codes` | 5555 |
| `provenance.universe_rule` | "local_vipdoc" |
| `provenance.universe_sha256` | "02a32ab303dcc7a2" |
| `sigma_bars` | 120 |
| `sigma_med` | 0.0266917969165642 |
| `stop_range` | [7.0, 10.0] |
| `verdicts` | {"S": "falsified", "V1": "falsified", "V2": "falsified"} |
| `window_usage` | {"k": null, "note": "只读挖掘 A∪B——判定段不读、window_usage 不登记", "window": "not_read"} |
<!-- /digest -->
