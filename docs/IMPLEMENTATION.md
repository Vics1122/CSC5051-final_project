# 三组开发实验：实现思路

本项目研究的是相同资源上限下，代码继承与历史记忆选择的三种组合，而非训练 DeepSeek 权重。

## 1. 固定部分与变量

| 条件 | G1_algorithm | G2_memory | G3_combined |
|---|---|---|---|
| 首次算法起点 | 官方 B0 | 官方 B0 | 官方 B0 |
| 后续提案源码 | 本组最佳代码 | 每次 B0 | 本组最佳代码 |
| 历史 | 固定 H0 筛选 | 当前可更新规则筛选 | 当前可更新规则筛选 |
| 规则更新 | 禁止 | 允许一次 | 允许一次 |
| 外部选版 | 保留开发总冲突严格减少的合法候选；平分保留早版本 | 相同 | 相同 |

G2 仍生成算法候选；它不继承候选源码，不是始终只运行 B0。外部选择器记住最佳版本用于最终提交，但这个版本不送回 G2 的下一次提案。历史摘要仍可以包含先前尝试的假设和分数，这是实验设计的一部分。

三组不是完整的 2×2 因素实验，不包含“不继承代码 + 固定规则”的独立提案参考组；因此只能比较这三种策略，不能完整分离两个因素及其交互作用。

## 2. 真正使用 DeepSeek Harness

`research/harness_worker.py` 使用官方 `deepseek_harness.DeepSeekHarness`，不是将直接 API 调用改名为 Harness。版本固定为 Python SDK/runtime `0.2.3a3`。

- `sdk-minimal` profile，应用同一 `harness.patch.yml`。
- 每次提案使用新的 Harness 进程、home、session，防止 CLI 对话残留变成未受控记忆。
- 模型只接收控制器构造的输入。关闭 shell、文件工具，但保留 Harness 必需的 native tool registry（没有工具提供者时可为空）；关闭自动压缩和 LLM 重试插件，减少额外模型请求与隐藏上下文。
- 控制器持有评测与选版权。模型返回 JSON，不直接修改评分器、数据或预算。
- 新模型 ID 为 `deepseek-flash`，官方 2026-12-11 文档映射到 `DeepSeek-V4.1-Flash-1017`。这是服务别名，不保证长期不变；保存日期、实际响应事件与模型信息。
- `max_output_tokens` 是单次输出限制，不是整次研究 token 或美元硬上限。当前按提案槽位和墙钟限额匹配；实际用量可不同。
- `harness_response.json` 与 `notifications.json` 保留 SDK 返回和可获得的用量事件。尚未真实调用模型，usage 事件的完整性和重试计数仍需实测；不能把缺失值当 0，也不从日志凭空推算现金账单。

## 3. 控制流

1. 检查全部上游 SHA-256；快照当前研究代码、协议与公开图。
2. 在本次所选公开图上重新评测 B0，作为共享起点。
3. 为每组创建空历史和 H0；按重复编号轮换组运行顺序，不并发求解。
4. 构造本轮输入，保存实际历史、规则 hash、源码 hash 和 H0 反事实历史。
5. 先记一次 attempted 请求，再调用 Harness；无效、失败或规则更新均占额度。
6. 算法提案通过 AST 和官方静态检查后，在每图独立子进程中执行；外部重新检查完整颜色分配与冲突数。
7. 所有图合法且总冲突严格减少时才替换最佳版本；失败、平分、退步均保留原最佳。
8. 规则提案只允许数据字段，不允许执行模板或改权限。合法即启用，但不据此宣布有效；后续提案必须记录规则实际使用情况。
9. 额度结束，冻结所选 `methods/main/solver.py`、不可变 `gc_lib.py` 和研究元数据。

## 4. 规则记忆的受限空间

H0 默认最近优先，最多 3 条、3500 UTF-8 字节。可修改项是 mode、四类结果 priority、recent_slots、deduplicate、summary_fields。
必须展示 hypothesis、category、delta_conflicts。负 delta 表示冲突减少。不能扩大窗口、改模型、改评分或改预算。
`audit.py` 重算历史选择与 H0 反事实，区分规则对象变化、后续调用采用规则、实际历史输入变化与最终研究收益。

Smoke 的 3 次额度：G1 为 3 次算法提案；G2/G3 为算法 → 规则 → 算法。正式草案 8 次额度，在 3 个算法尝试后更新一次规则，确保后续还有实际算法调用。

## 5. 开发评测接口与安全边界

`solve(data) -> {"colorings": [[int, ...], ...]}`；`data['instances']` 每图含 n_vertices、edges、target_k、ref_max_iters。返回顺序必须一致，不允许超过 target_k。
`gc_lib.py` 固定，只允许提交单文件 solver.py 加使用该助手；这是本实验比官方允许任意 sibling modules 更窄的共同搜索空间，应在报告说明。

Windows 评测是公开开发适配：AST 白名单、独立进程、45 秒超时、清除子进程中的模型密钥环境变量。它不是完整安全沙箱，也没有官方 Linux native guard 或 2 CPU/12 GiB 硬配额。
不要把隐藏数据或其他敏感文件放在开发机可访问的位置。正式评估由另一成员在 Linux 中运行官方可信 verifier；Windows 开发成绩不能直接当作隐藏归一化成绩。

## 6. 可重复性与状态

运行目录不可重名，不自动覆盖。当前不支持中断后无缝 resume；backend 失败会停止整个 campaign，不对同一失败请求自动重试。重新研究必须新建名称，并保留失败 campaign。
`python -m research.audit --campaign ...` 不调用模型，重新核对代码继承、规则实际应用、候选颜色评分与冻结文件。
`python -m research.export` 只导出冻结产物及来源，排除数据、会话、凭据和参考解。Fixture 默认禁止导出为隐藏研究结果。

正式比较前先锁定协议。Smoke 只用 pub0，不支撑泛化结论；formal 草案用全 5 图、每组 3 次独立研究。随机种子和多张图不能替代独立研究重复。

## 官方来源

- https://github.com/deepseek-ai/deepseek-harness
- https://api-docs.deepseek.com/quick_start/pricing/
- https://rsi-exam.ai/tasks/johnson1991_leighton_graph_coloring.html


## 公开发布副本

本仓库只发布 results/ 下经筛选的试跑汇总；完整campaign与原始模型日志不公开。请重新运行以生成完整审计输入。旧文档中的原开发机记录路径仅用于说明实现历史。
