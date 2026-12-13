# 增强轮评估交接：当前4项，或保留旧轮的7项统一比较

增强研究：`deepseek_strong_20261212T162922448Z`（UTC运行标识；北京时间2026-12-13）。旧轮：`deepseek_full5_20261212T123746851Z`。各轮各组仅1次研究、8个额度；original/strong是两种研究协议，不是独立重复r1/r2。

## 交接内容与固定比较方案

新ZIP名为 `strong_20261212T162922448Z_evaluator.zip`，另附同名 `.zip.sha256`。ZIP单独传递，不提交凭据、会话或隐藏资产到GitHub。旧ZIP保持原样，保留作历史记录。

新包自带以下内容，不需要拉分支、安装Harness或配置API key：

- `bundle/`：增强轮B0、G1/C8、G2/C3、G3/C5，共4项。
- `comparison_bundle/`：同一个B0、旧轮3项、增强轮3项，共7项。
- `evaluation/`、最小`research/`工具、接口测试、公开`upstream/`、包校验脚本。
- `development_results/original/`与`strong/`：两轮公开汇总和修订摘要。
- `RETURN_TEMPLATE.md`：评估结束后的返回表。

| 7项评估标识 | 开发轮次与选定版本 | 本轮公开总冲突 |
|---|---|---:|
| B0 | 两轮冻结代码与manifest完全相同 | 旧轮132；增强轮130 |
| G1_algorithm_original_r1 | 旧轮C8 | 120 |
| G2_memory_original_r1 | 旧轮C6 | 129 |
| G3_combined_original_r1 | 旧轮C7 | 119 |
| G1_algorithm_strong_r1 | 增强轮C8 | 97 |
| G2_memory_strong_r1 | 增强轮C3 | 119 |
| G3_combined_strong_r1 | 增强轮C5 | 70 |

**若两轮尚未隐藏评分，建议预先确定使用7项入口，一次统一运行。** B0文件完全相同，因此只评分一次。两轮开发B0分数不同来自实际运行波动，不是两个不同算法。旧轮三个冻结方法原封不动复制，只给外层目录加original标记；文件哈希未改变。映射见`comparison_bundle/round_mapping.json`，两轮协议见该目录`protocol.json`。

如果只需要增强轮，下面两处`--bundle comparison_bundle`均改为`--bundle bundle`，并使用新的输出目录。**选择一种隐藏入口即可，不要把4项、7项各跑一次。** 若旧轮已有隐藏评分，先保留原记录并与评估同学确认既定评估安排，不依照分数决定是否重跑。

公开结果仅供来源核对，不是隐藏成绩。增强G3最佳来自GPX候选；G2最佳在记忆更新前产生，尚不能宣称记忆优化的独立因果收益。所有归一化分数采用官方输出，不用开发冲突自行换算。

## 1. 在独立Linux主机检查

建议x86_64 Linux、4核16GiB、至少20GiB空闲磁盘；Python3.10+和可用Docker Engine。无需GPU、模型key、pip安装或DeepSeek服务。镜像首次构建需要联网；求解容器运行时断网。

评估主机和私有目录由评估同学控制，开发者/研究agent无访问权限。独立路径名不等于访问隔离，应使用独立账号/主机和文件权限。

压缩包所在目录先核对：

```bash
sha256sum -c strong_20261212T162922448Z_evaluator.zip.sha256
unzip strong_20261212T162922448Z_evaluator.zip
cd strong_20261212T162922448Z_evaluator
python3 verify_package.py
python3 -m unittest discover -s tests -v
docker version
docker info
```

哈希核对用于传输完整性，并非数字签名。`verify_package.py`检查4项和7项清单，只有文件检查，没有运行任何求解器。接口测试使用模拟Docker，不能代替下一步真实公开联调。

## 2. 先跑7项公开联调

```bash
python3 -m evaluation.run_bundle \
  --bundle comparison_bundle \
  --task-root upstream \
  --output public_runs/original_vs_strong_001 \
  --public-only
```

脚本构建官方公开镜像，对7项各开一个新容器，固定2CPU、12GiB、128 pids、禁网络、methods只读，运行原始`/app/selfcheck.py`。
逐一检查输出目录中的`stdout.txt`、`stderr.txt`和总表：每项5张图都应合法，无超时、KILLED、POLICY VIOLATION或异常。退出码0本身不能证明全部图成功。
若失败，保留日志，排查依赖、CPU限额、权限与接口。不要改冻结算法或评分器，也不要开始隐藏评分。

## 3. 仅评估同学下载固定官方verifier

以下只在评估私有主机执行，绝不在开发机执行。此前全部方法须已选定并冻结；隐藏数据、anchors和诊断不能回流开发。

```bash
umask 077
export A5_PRIVATE_ROOT="$HOME/a5-evaluator-private/original_vs_strong_20261213"
mkdir -p "$A5_PRIVATE_ROOT"
chmod 700 "$A5_PRIVATE_ROOT"
python3 -m evaluation.download_task \
  --source-manifest source_manifest.json \
  --task-root "$A5_PRIVATE_ROOT/task" \
  --evaluator-only
```

`task`必须是新目录。脚本从固定Hugging Face revision下载environment/tests，跳过solution；验证公开文件与开发端一致并记录全部下载资产哈希。
revision：`9139a8a6076b5681debb95b75c30c665c4f09cd4`。tests中包含隐藏评估资产，请勿上传GitHub或共享给研究agent。
这属于课程中的独立密封复现，不是提交官方排行榜或调用组织者访问受控的评分服务。如果开发者此前已查看官方隐藏数据，应如实说明未见测试条件不再成立。

## 4. 统一运行隐藏评估一次

在同一终端、同一包根目录运行；换终端需重新设置`A5_PRIVATE_ROOT`。

```bash
python3 verify_package.py
python3 -m evaluation.run_bundle \
  --bundle comparison_bundle \
  --task-root "$A5_PRIVATE_ROOT/task" \
  --output "$A5_PRIVATE_ROOT/results/sealed_original_vs_strong_001"
```

不加`--public-only`。输出必须是新目录。脚本核验冻结清单、任务revision和资产哈希，用官方tests/Dockerfile构建镜像，顺序运行7个独立容器中的`bash /tests/test.sh`。保持官方权限、评分代码、anchors和单图45秒限制原样。
每项主机超时1900秒，7项串行最坏约222分钟，加构建时间；4项入口最坏约127分钟。实际时长尚无本项目Linux密封实测值。避免其他占CPU作业。
本开发机受Docker策略限制，实际Linux镜像构建和密封运行尚待评估侧验证。代码接口测试与公开颜色审计不等于已完成密封评分。

## 5. 返回结果与保留对照

总表位于输出根目录`summary.json`；每项保留`launch.json`、`stdout.txt`、`stderr.txt`及官方产生的reward/诊断，根目录保留`build.log`。

核对7项均有结果、Docker退出码、官方奖励与诊断。`reward=0`可能是基线锚点，也可能是合法性失败；`reward_emitted_review_debug_logs`只表示存在reward.txt，并不保证成功。缺失reward、非零退出码、超时需独立记录。

全部结束后填写`RETURN_TEMPLATE.md`，返回各方法聚合成绩、合法性/基础设施状态、耗时、硬件、固定资源、manifest哈希和revision。两轮隐藏收益均对同一个已评分B0计算；开发收益各自对其原轮B0计算（132与130），避免混用运行波动。
如报告原始冲突的过拟合差距，使用可比指标下的“开发相对降幅－隐藏相对降幅”，基线非零才计算。归一化奖励直接使用官方输出。

隐藏图、逐图敏感诊断、anchors、完整私有任务目录继续由评估同学保管。保留旧轮全部成绩，不按隐藏结果挑版本或删掉失败项；基础设施故障记录原因并按事先约定统一处理。
