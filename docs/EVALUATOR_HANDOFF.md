# 给评估同学：公开联调与最终密封评估

最新增强轮交接与两轮7项统一比较，请使用 [新版评估说明](STRONG_EVALUATOR_HANDOFF.md)。以下保留通用接口和早期fixture联调说明。

## 你的职责与边界

你负责独立评估，不参与根据隐藏成绩修改算法或选择版本。开发者只使用 `upstream/environment/data/visible.json`。
正式隐藏测试等所有组、所有研究重复完成并冻结后统一执行。不要把隐藏图、anchors、逐图诊断提前发回开发者，也不要在研究过程中返回隐藏成绩。

当前开发侧只有官方公开文件，没有下载隐藏数据或参考解。你需要在独立 Linux 主机准备 evaluator-private 目录，开发 agent 不得有该主机/目录的访问权限。普通目录名称 hidden 不是权限隔离。

## A. 约定的输入输出接口

接收一个导出目录：

```text
bundle/
  bundle.json              # 任务、版本、允许评估状态、每项 manifest hash
  protocol.json
  B0/
    manifest.json
    methods/main/solver.py
    methods/main/gc_lib.py
  G1_algorithm_r1/
    manifest.json
    artifact.json
    memory_policy.json
    protocol.json
    source_manifest.json
    methods/main/solver.py
    methods/main/gc_lib.py
  G2_memory_r1/ ...
  G3_combined_r1/ ...        # 当前每组仅r1；未来实际执行重复时才增加r2/r3
```

唯一参与隐藏求解的接口为：

```python
def solve(data):
    # data = {'instances': [{'name':..., 'n_vertices':..., 'n_edges':...,
    #                       'edges': [[u,v],...], 'target_k':..., 'ref_max_iters':...}, ...]}
    return {'colorings': [[color_for_node_0, color_for_node_1, ...], ...]}
```

保持实例顺序。每种颜色必须是 Python 整数（不是 bool），在 `[0,target_k)` 内，长度等于节点数。
不接受算法自报 score/conflicts。官方 verifier 根据实际颜色重算。
`memory_policy.json` 仅是研究来源证据；隐藏评估不调用 DeepSeek，不在隐藏图上继续优化规则或算法。

## B. Linux 环境与公开联调（现在就可以做）

使用支持 Docker 的 x86_64 Linux 主机；建议整机 4 核 16 GiB，容器固定为 2 CPU、12 GiB。Python 3.10+ 用于本项目辅助脚本；Docker 内是官方 Python 3.12、NumPy 2.2.5。
评估脚本仅需本机 Python 标准库，不需要安装 Harness、不需要模型 key、不需要 GPU。

先接收项目中的 `evaluation/`、`research/__init__.py`、`research/common.py`、`research/export.py`、本说明、`source_manifest.json`，以及开发者导出的 `bundle/`。目录应保持为项目根目录下的相对结构。
公开联调还可接收 `upstream/`，它只含公开环境和任务说明。

在项目根目录执行：

```bash
docker version
python3 -m evaluation.run_bundle \
  --bundle exports/fixture_public_001 \
  --task-root upstream \
  --output evaluator_runs/public_smoke_001 \
  --public-only
```

`fixture_public_001` 是开发者用固定本地提案做的机制联调包，不是 AI 研究结果；仅可用于公开接口检查。`--public-only` 允许这个包，隐藏运行会拒绝它。
命令构建官方公开镜像，在每个导出算法上运行原始 `/app/selfcheck.py`。检查 stdout 中全部 5 张图都合法、没有 KILLED 或 POLICY VIOLATION。脚本的 exit 0 本身不等于全部图成功，要阅读 self-check 诊断。

开发者原始基线在 Windows 得到公开冲突 `[31,9,21,63,5]`，总 129。这是联调参考，不是跨机器必须完全一致的保证；40 秒内部时间后备限制可能导致不同结果。差异先排查版本、CPU限额和超时，不得根据隐藏分数调整基线。

## C. 仅评估侧下载可信 verifier

以下命令只由你在自己的主机执行。会下载官方 tests（包含隐藏图），绝不能在开发机上运行或同步回开发侧。
路径举例请替换为你有权限的独立私有目录，选择从未使用的新目录：

```bash
umask 077
python3 -m evaluation.download_task \
  --source-manifest source_manifest.json \
  --task-root /home/evaluator/private/a5-task \
  --evaluator-only
```

脚本固定下载开发者 manifest 中的 Hugging Face commit，不下载 `solution/`，校验公开部分是否与开发者一致，记录全部 verifier 资产哈希。
不要把 `/home/evaluator/private/a5-task` 加入代码仓库或给研究 agent 的挂载目录。

## D. 正式冻结后统一运行

开发者使用 `research.export` 导出 Harness 真实运行产物。核查 bundle.json：backend 必须是 harness，fixture_data 为 false，hidden_evaluation_allowed 为 true；formal 协议应覆盖全 5 图和所有研究重复。
这些标签不能代替审查实际日志；还要确认实际模型调用完成，而不是拿 smoke 或失败产物冒充。

```bash
python3 -m evaluation.run_bundle \
  --bundle exports/formal_frozen \
  --task-root /home/evaluator/private/a5-task \
  --output /home/evaluator/private/results/sealed_001
```

每次输出必须新目录。脚本会：

1. 验证所有冻结文件与 manifest，禁止多出或缺失的文件。
2. 校验任务 revision 和私有 verifier 资产哈希。
3. 用官方 `tests/Dockerfile` 构建独立镜像。
4. 为 B0 和每个研究产物各启动一次新容器，关闭网络，限 2 CPU、12 GiB；仅把对应 `methods/` 只读挂到 `/app/methods`。
5. 运行官方 `bash /tests/test.sh`，由官方 grade.py 管理可信父进程与不可信求解子进程、45 秒单图上限和评分。
6. 保存 reward.txt、reward.json、stdout/stderr、容器启动配置和汇总。主机总超时则只清理本次命名容器，并记录基础设施失败。

官方 Dockerfile 将 `/tests` 设为 root-only。不要改为公开可读，也不要将隐藏数据直接挂给开发进程。不要更改 anchors 或评分代码。
脚本运行全部项后返回 summary.json；reward=0 可能是基线锚点或合法性失败，需结合官方诊断判断，不能只看数值。

## E. 返回哪些材料

等全部项运行完成后，返回：每项标识、冻结 manifest hash、任务 revision、运行硬件、Docker资源限制、官方最终成绩/原始指标、合法性或基础设施失败说明、总耗时。
开发/隐藏增益都应相对同条件 B0 计算；保留所有研究重复，不用隐藏成绩挑“最好的一次”。归一化分数直接使用官方输出，不用开发总冲突自行换算。
详细隐藏样例与逐图敏感诊断继续由评估侧保管。若发生真实基础设施故障，记录原因，所有受影响比较按事先约定处理，不根据分数决定是否重跑。

## F. 当前验证状态

- 开发侧三组 fixture 流程已在本地跑通，并有独立审计记录。
- 真实Harness smoke、旧轮全5图及增强轮全5图研究均已完成；只报告公开开发结果，隐藏评估仍未执行。
- 本机 Docker 被系统策略限制，所以以上 Linux Docker 构建和密封命令尚未实际运行；它们是待你公开联调的接口，不宣称隐藏评估已完成。
- 不需要把任何 API key、账号凭据或 SSH 私钥发到交接包里。
