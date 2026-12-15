# 公开容器机制与稳定性诊断汇总

> 所有实验均在官方公开基础镜像 `a5-gc-public:baseline`（`2 CPU / 12 GiB / 128 pids / 断网 / methods 只读`）下于公开 5 图 `visible.json` 执行，未修改磁盘上任何冻结文件，未接触任何隐藏数据。全部 25 次容器运行（125 次单图求解）100% 合法通过、0 超时、0 异常。

## 1. 冻结算法代码机制对照

| 方法标识 | 代码行数 | 核心算法机制 | 内部时间/迭代上限 |
|---|---:|---|---|
| `B0` | 38 | 纯 Python `gc_lib.reference_tabucol`，固定单种子 `20240617` | `ref_max_iters`（约 14–20s/图） |
| `G1_algorithm_original_r1` (C8) | 23 | 纯 Python `reference_tabucol`，**仅改动确定性种子**（`20240619 + idx*104729`） | `ref_max_iters`（约 12–20s/图） |
| `G3_combined_original_r1` (C7) | 54 | 纯 Python `reference_tabucol` + 2 次 3.5s 固定偏置短重启 | `PRIMARY_WALL` + 2×3.5s |
| `G2_memory_strong_r1` (C3) | 194 | NumPy 向量化 TabuCol + 停滞扰动（ILS） | 41.0s / 图 |
| `G1_algorithm_strong_r1` (C8) | 441 | NumPy 向量化 TabuCol + PartialCol + DSATUR/RLF 多启发式重启（无 GPX） | 39.0s / 图 |
| `G3_combined_strong_r1` (C5) | 497 | NumPy CSR 邻接表 + 向量化 TabuCol + **种群贪心分区交叉（GPX）** + 局部精修 | 41.0s / 图 |

## 2. 实验 1A · 单图时间预算缩放曲线（固定原种子，公开 5 图总冲突 ↓）

| 方法标识 | `5s / 图` | `15s / 图` | `30s / 图` | `满预算 (39–41s)` | 结论 |
|---|---:|---:|---:|---:|---|
| `B0`（纯 Python 基线） | 168 | 133 | 129 | 129 | ~20s 达迭代上限后彻底停滞 |
| `G1_algorithm_original_r1` | 143 | 123 | 120 | 120 | ~20s 达上限停滞，无结构突破 |
| `G2_memory_strong_r1` | 143 | 121 | 116 | 107 | 随时间稳步下降 |
| `G1_algorithm_strong_r1` | 142 | 114 | 100 | 107 | 中期显著下降，受时间切片调度影响有波动 |
| **`G3_combined_strong_r1`** | **115** | **101** | **80** | **69** | **仅用 5s (115) 即击穿 B0 (129) 与旧轮 G1 (120) 满预算，全程单调陡降** |

## 3. 实验 1B · 满预算 3 独立随机种子稳定性检验（`seed_offset ∈ {0, 1009, 2017}`，公开 5 图总冲突 ↓）

| 方法标识 | 种子 0（原） | 种子 +1009 | 种子 +2017 | 均值 ± 标准差（ddof=1） | 极差 (min–max) |
|---|---:|---:|---:|---:|---:|
| `B0` | 129 | 134 | 142 | `135.0 ± 6.6` | 129–142 |
| `G1_algorithm_original_r1` | 120 | 105 | 131 | `118.7 ± 13.1` | 105–131（仅换种子方差极大） |
| `G2_memory_strong_r1` | 107 | 91 | 93 | `97.0 ± 8.7` | 91–107 |
| `G1_algorithm_strong_r1` | 107 | 76 | 88 | `90.3 ± 15.6` | 76–107（多策略路径对种子敏感） |
| **`G3_combined_strong_r1`** | **69** | **77** | **70** | **`72.0 ± 4.4`** | **69–77（均值最低 + 方差全场最小！）** |

## 4. 生成的可直接用于海报与 6 页报告的高清图表（PNG 300dpi / PDF / SVG）

目录：`a5_eval/figures_final/`
1. `fig1_sealed_generalization.{png,pdf,svg}`：7 项官方密封隐藏奖励 + 开发集 vs 隐藏集泛化/过拟合差距对照图
2. `fig2_time_scaling_and_stability.{png,pdf,svg}`：时间预算缩放曲线（5s/15s/30s/满预算）+ 3 独立种子均值±标准差稳定图
3. `fig3_evolution_trajectories.{png,pdf,svg}`：增强轮三组 8 步研究演化轨迹（含外部选版最佳曲线、退化拦截点与规则更新时机）
