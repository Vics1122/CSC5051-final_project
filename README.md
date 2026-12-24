# CSC5051 Final Project · RSI Graph Coloring

## Final evaluation update (2026-12-24)

The development results below describe the historical research stages, not the final project status. Sealed evaluation has since been completed independently.

- [Historical Low and supplemental Strong High sealed aggregate results](https://github.com/Vics1122/CSC5051-final_project/commit/aaf9782a456c81da51975eb76d6a0a24e379ebbf) (the High study reused the historical sealed split; two independent research runs per arm).
- [Expanded public external DIMACS diagnostic](evaluator_handoff/external-dimacs-expanded-20261224/README.md): 12 new graphs, six families, seven Low frozen solvers, two solver seed settings, all 168 valid outputs. Strong G3 mean total conflicts 1212.5 to 1072; four wins, seven ties, one loss, with most net improvement concentrated in one graph.
- [Frozen public-development solver source and hashes](evaluator_handoff/frozen_public_solvers/README.md). No sealed inputs, reference anchors, sensitive per-instance diagnostics, or complete private bundles are included.
- The development-side historical reproduction instructions and metered usage audit remain below.



基于 RSI-Exam 官方图着色任务，比较算法代码继承、记忆规则优化及两者组合。研究系统为官方 DeepSeek Harness + `deepseek-flash`。

## 三组设计

| 组别 | 每轮源码起点 | 历史记忆规则 |
|---|---|---|
| G1 算法改进 | 本组最佳代码 | 固定 H0 |
| G2 记忆规则优化 | 每次官方 B0 | 可以更新 |
| G3 算法＋记忆 | 本组最佳代码 | 可以更新 |

G2仍生成候选算法，但不继承此前候选源码。所有组由外部评分器选择最佳合法版本；规则更新及失败请求均占共同额度。

## 当前结果与范围

增强轮已完成，仍为每组1次独立研究、8个额度、公开5图。三组共享完整算法探索计划，均从官方B0/H0开始。

| 增强轮方案 | 最佳产物 | 总冲突数 ↓ | 相对本轮B0减少 |
|---|---|---:|---:|
| B0 | B0 | 130 | — |
| G1算法 | C8 | 97 | 25.4% |
| G2记忆 | C3 | 119 | 8.5% |
| G3组合 | C5 | **70** | **46.2%** |

[增强轮结果与失败轨迹](results/deepseek_strong_20261212T162922448Z/RESULTS.md) · [逐图结果](results/deepseek_strong_20261212T162922448Z/per_graph_conflicts.csv) · [修订序列](results/deepseek_strong_20261212T162922448Z/revision_summary.json)

G3的主要跃升来自GPX候选。G2最佳版本在规则更新前产生，不能把全部收益归因于记忆；每组仅一次研究，尚无隐藏成绩。两轮提示指导和提案超时上限不同，不构成只改变记忆的严格消融。
[新版评估交接说明](docs/STRONG_EVALUATOR_HANDOFF.md)支持当前4项或旧轮＋增强轮7项统一评估，B0代码相同，仅需评一次。交接ZIP另行传递，[ZIP校验与冻结清单](results/deepseek_strong_20261212T162922448Z/handoff_manifest.json)可核对；不上传运行日志或私有数据。

复现增强轮（会消耗API额度）：

```powershell
.\start_strong.ps1
```

[强化算法说明](docs/STRONG_STUDY.md)还记录了独立Codex候选筛选：同机B0=129、最佳GPX=87。该筛选未调用DeepSeek，不能混作上述三组结果。

### 旧轮对照（原样保留）


全5图开发实验已完成：三组各1次研究、各8个额度，审计全部通过。

| 方案 | 最佳总冲突数 ↓ | 相比B0减少 |
|---|---:|---:|
| B0 | 132 | — |
| G1算法 | 120 | 9.1% |
| G2记忆 | 129 | 2.3% |
| G3组合 | 119 | 9.8% |

G3仅比G1少1条冲突；单次研究不足以证明稳定优势。尚无隐藏评估，不能声称迁移收益。
[全5图结果与失败轨迹](results/deepseek_full5_20261212T123746851Z/RESULTS.md) · [逐图结果](results/deepseek_full5_20261212T123746851Z/per_graph_conflicts.csv) · [修订序列](results/deepseek_full5_20261212T123746851Z/revision_summary.json)


首次真实 smoke 只用了公开图 pub0，每组1次研究、3个提案额度。基线31条冲突，G1/G2/G3分别为14/19/30。
G1主要修改随机种子；记忆更新确实改变后续输入，但当时只有一条历史，不能证明记忆优化收益。
这不是正式多次重复结论，也没有执行隐藏评估。

[结果说明](results/deepseek_smoke_20261211T085706577Z/REAL_SMOKE_RESULTS.md) · [汇总CSV](results/deepseek_smoke_20261211T085706577Z/summary.csv) · [用量](results/deepseek_smoke_20261211T085706577Z/usage_summary.json)

仓库仅发布汇总和审计记录，不包含完整原始模型轨迹；要生成可审计的完整轨迹，请按下面命令重新运行。模型采样和时间预算会引起结果波动。

## Windows 开发运行

```powershell
git clone https://github.com/Vics1122/CSC5051-final_project.git
cd CSC5051-final_project
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.venv\Scripts\python.exe download_public.py
.venv\Scripts\python.exe -m research.setup_runtime
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`download_public.py`仅获取固定版本的8个公开任务文件并验证SHA-256，不下载隐藏图或参考解。公开图不存入Git历史。
Windows使用项目内Node 24.24.0 + 官方npm Harness 0.2.3-alpha.3，以避免SDK单文件载体的原生模块路径问题；SDK固定为0.2.3a3，不修改全局Node。

公开基线：

```powershell
.venv\Scripts\python.exe run_visible_windows.py
```

三组小规模真实试跑：

```powershell
.\start_smoke.ps1
```

复现本轮全5图配置：三组各1次研究、每次8个额度，共24个额度（启动会创建新研究并再次消耗API额度）：

```powershell
.\start_full5.ps1
```

脚本先做无付费的本机模拟传输检查，再以隐藏输入读取DeepSeek官方API key。不要把key写入源码、命令历史或提交文件。真实模型调用会消耗账户额度。
`protocol.full5.json`使用low/32768；G1最多8次算法，G2/G3各7次算法+1次规则更新；各组从B0/H0/空历史开始，不从smoke赢家继承。
每图45秒、提案300秒、每组墙钟2小时上限。匹配的是上限，实际token可不同。保持电脑唤醒、终端打开。
`protocol.formal.json`仍为历史三次重复草案，不是本次全5图入口。

运行产物写入本地 `campaigns/`（默认不上传）。完成后：

```powershell
.venv\Scripts\python.exe -m research.audit --campaign campaigns/你的运行名称
.venv\Scripts\python.exe -m research.export --campaign campaigns/你的运行名称 --output exports/冻结包名称
```

## 独立密封评估

开发侧只接触公开数据；冻结所有待比较产物后，由另一成员在独立Linux/Docker环境运行官方verifier。
评估侧推荐整机4核16GiB，容器限制2CPU/12GiB，无需GPU或模型key。隐藏成绩不能回流用于开发或选版。

[评估交接文档](docs/EVALUATOR_HANDOFF.md)提供接口、私有下载和评估命令。文档中的 `exports/fixture_public_001` 是原开发机的公开联调包，未在本仓库发布；请改用自己运行后导出的包。公开联调使用 `--public-only`，正式隐藏评估在全部产物冻结后执行。
本地Windows开发检查不是官方Linux沙箱，Linux密封流程尚未在本项目完成实测。

## 实现和流程图

- [实现思路](docs/IMPLEMENTATION.md)
- [三组流程图 PNG](figures/rsi-three-arm-workflow.png) · [SVG](figures/rsi-three-arm-workflow.svg) · [PDF](figures/rsi-three-arm-workflow.pdf)
- `research/`：控制器、官方Harness后端、记忆规则、公开评分、审计和导出。
- `evaluation/`：独立评估侧工具；不要在开发环境执行隐藏数据下载。
- `tests/`：分组边界、规则限制、评分选版、冻结完整性和评估接口测试。

## 来源与发布边界

官方任务：[RSI-Exam Graph Coloring](https://rsi-exam.ai/tasks/johnson1991_leighton_graph_coloring.html)。固定版本和文件哈希见 `source_manifest.json`。
上游官方任务的MIT许可证见 [UPSTREAM_LICENSE](UPSTREAM_LICENSE)。下载文件保留原样；本仓库不声称图着色算法创新。
模型和Harness由DeepSeek提供，官方模型别名可能更新，应记录每次运行日期与实际响应。

不上传：凭据、隐藏文件（仅安全的`.gitignore`例外）、虚拟环境、Node依赖、原始会话/提示词/日志、私有评估数据、参考解、完整运行目录和旧交接压缩包。
这是一份经过筛选的公开发布副本；原始开发机的完整记录仍在本地保留。

## Strong low 与 high 用量费用对照

[脱敏用量汇总与口径说明](results/strong_low_vs_high_usage_20261215/usage_summary.md) · [逐研究 CSV](results/strong_low_vs_high_usage_20261215/usage_summary.csv) · [usage_summary.json](results/strong_low_vs_high_usage_20261215/usage_summary.json)。包括实际完成的16次strong研究（low初始3次及补充5次、high 8次）；排除smoke、连接验证与Docker评估。费用为公开价估算，实付未核实；high G3 r1传输失败的缺失用量与扣费保留未知，不填0。
