# 原四案的精确整改定位复测

上一轮盲审中，一条 ECU 整改反馈只写了 `E2`。建议替换的值属于其中的 `data`，直接执行有可能覆盖整份材料。本轮固定同一批输入，用脚本实际生成送审副本并比对全部字段。其余三案复算原有阻断依据。NASA 覆盖案有两份送审视图，因此原四案共核对五份材料。 [上轮原始结果](../reverse-supplement-blind/REPORT.md) · [本轮冻结设计](DESIGN.md) · [Skill 整改规则](https://github.com/yangbobo2021/standards-driven-acceptance/blob/f16fa17025e23511b798f715663cd03c73470c96/references/assessment-record.md#整改指令的定位)

## ECU 只改一个字段

脚本先核对已批准范围、审批材料和补件对 `ECU-SIM-A` 的记载一致，并确认旧送审件的其余范围字段逐项吻合。预检解析 `ecu-submission.json` 中的 `/materials/E2/data/target`，核对两份文件的 SHA-256 和字段旧值 `ECU-SIM-B`。预检成功后，再把批准档案的 `/target` 写进新文件 `ecu-revised.json`。完整结构差异仅处于该字段，值变为 `ECU-SIM-A`。源文件摘要保持一致，重复执行也无法覆盖副本。结论只覆盖新送审视图的范围归属。 [原送审件](ecu/ecu-submission.json) · [批准范围](ecu/ecu-approved-scope.json) · [执行指令](ecu/repair.json) · [修订副本](ecu/ecu-revised.json)

**12 条反例全部在写入前被拒绝。** 包括只写材料代号、指针指到上级对象、重复字段、目标旧值与指令不符、补件摘要失配、输出文件已存在，以及写出副本会导致非目标字段的数值精度丢失。逐次对比执行前后的目录与文件字节，确认没有写入。 [逐项诊断](results.json)

## NASA 和 FAA 继续阻断

| 送审视图 | 结论和可核对的整改动作 |
| --- | --- |
| NASA 验证人出现在另一次运行 | **证据不足。** 候选和目标相同，启动时间不同。补原次运行的受控验证人记录，保留原计划和运行收据。 |
| NASA 覆盖率只有摘要 | **证据不足。** `100%` 摘要缺少 LLVM 原始向量表和编号对应。只为 `signal_notice` 补齐两项材料，保留已有效的热组件和原始输入输出记录。 |
| NASA 编号映射错误 | **驳回补件，原发现继续阻断。** C2 的 2、3 号向量在原表是 `0、1`，补件关联的实际输入结果是 `0、0`。按原表和原始运行重建 C2 映射，复核 C2。 |
| FAA 批准晚于冻结 | **违约。** 保留原时序，按有效批准重新冻结，再由有权的独立验证人复验受影响项。 |

上表对应的案卷文件、字段定位、依据和可复用记录列在结果的 `blocked` 中，脚本使用 Skill 的原件引用校验器确认这些位置存在。这四份材料均未生成修改指令。另使用新版校验器核验 21 份既有正式审查记录，均通过结构和引用检查。 [机器可读结果](results.json) · [冻结的案卷](../reverse-supplement-blind/inputs/round-A.json)

## 复现范围

两次独立脚本执行的输出逐字节一致。本轮模型判断和业务测试重跑均为 0。执行器当前只自动替换已存在的 JSON 字段，并写入新副本。补件是否能用于该候选、该运行和该验证要求，由引用的项目依据及对应核对确认。本实验只判定冻结的案例和所列检查项。

在实验仓库根目录用 Python 3.10 或以上运行。Skill 工作树须使用设计中固定的提交。`--archive` 可以指定尚不存在的目录来复建 ECU 执行文件。

```sh
python3 -B exact-repair-recheck/run.py /path/to/standards-driven-acceptance > /tmp/acceptance-repair-recheck.json
cmp /tmp/acceptance-repair-recheck.json exact-repair-recheck/results.json
```
