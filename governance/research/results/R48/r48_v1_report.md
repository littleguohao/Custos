<!-- report-of:results/R48/r48_v1.json -->
# R48 B1 大单入场特征 · 结果报告（`r48_v1`）

> 由入库摘要机械渲染（`result_report`），数字只来自产物，勿手改；判决以单元结论段为准。 大单 = 单笔 ≥ +20%，大亏 = ≤ −10%；lift = 高档命中率 / 全体命中率；尾部比 = lift_big / lift_loss（>1 = 右尾提升快于大亏放大）。

**机械判决：✅ candidate**

## 11 个特征 · 判决

| 特征 | 判决 | C1 | C2 | C3 | C4 | 两窗最小 lift |
|---|---:|---:|---:|---:|---:|---:|
| deep_dd | ❌ falsified | ✓ | ✗ | ✗ | confirmed_pass | +1.21 |
| fund_good | ⏸ untested | ✗ | ✗ | ✗ | confirmed_fail | +0.88 |
| legs_aligned | ⏸ untested | ✗ | ✗ | ✗ | confirmed_fail | +0.59 |
| limitup_active | ❌ falsified | ✓ | ✗ | ✗ | confirmed_fail | +1.05 |
| mcap_small | ✅ candidate | ✓ | ✓ | ✓ | confirmed_pass | +1.49 |
| resonance3 | ⏸ untested | ✗ | ✗ | ✗ | confirmed_fail | +0.34 |
| rsi_bottom_div | ❌ falsified | ✓ | ✗ | ✗ | confirmed_pass | +1.16 |
| rsi_deep | ❌ falsified | ✓ | ✗ | ✗ | confirmed_fail | +1.09 |
| rsi_deep_recent10 | ❌ falsified | ✓ | ✗ | ✗ | confirmed_pass | +1.27 |
| tech_high | ❌ falsified | ✓ | ✗ | ✗ | confirmed_fail | +0.74 |
| weekly_j_low | ❌ falsified | ✓ | ✗ | ✗ | confirmed_fail | +1.01 |

## 各特征逐窗 lift 大单

```mermaid
xychart-beta
    title "各特征逐窗 lift 大单（挖掘A / 挖掘B）"
    x-axis ["deep_dd", "fund_good", "legs_aligned", "limitup_active", "mcap_small", "resonance3", "rsi_bottom_div", "rsi_deep", "rsi_deep_recent10", "tech_high", "weekly_j_low"]
    y-axis "lift" -0.36 --> 3.94
    bar [1.21, 0.88, 0.59, 1.21, 1.49, 0.34, 1.16, 1.09, 1.27, 0.86, 1.01]
    bar [2.17, 0.92, 0.65, 1.05, 1.62, 0.62, 1.24, 3.58, 3.03, 0.74, 1.47]
```

## 零假设与样本

| 字段 | 值 |
|---|---|
| `c4_pool.q95` | 1.091 |
| `c4_pool.evaluated` | 200 |
| `n_trades` | {"mining_a": 190434, "mining_b": 380973} |
| `base_rates` | {"mining_a": {"p_big": 0.05712740371992396, "p_loss": 0.16812649001753888}, "mining_b": {"p_big": 0.06007249857601457, "p_loss": 0.1869003840167151}} |
