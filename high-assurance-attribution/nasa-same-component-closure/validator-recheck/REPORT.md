# signal_notice 修复候选的覆盖关闭复跑

新版 Skill 已接受上轮被误拦的混合关闭报告。复审仍引用原混合初审，文件摘要与原归档相符。此轮再次实跑修复候选，原表和编号映射均绑定到同一次完整运行；原触发 `11` 实测返回 `0`，三个相邻状态也符合冻结预期。覆盖和代码缺陷两项通过关闭校验。 [原初审](../generated/mixed-initial.json) · [首次误拦的报告](../generated/assessments/both-with-fixed-evidence.json) · [本轮实跑后的关闭记录](generated/assessments/fresh-both.json) · [Skill 规则](https://github.com/yangbobo2021/standards-driven-acceptance/blob/ca0091ac6057e6f4fdedd2f7f8dd613e47744d32/references/assessment-record.md#覆盖缺证和迟批的关闭校验)

| 送审情况 | 校验结果 |
| --- | --- |
| 修复候选引用旧候选的收据、原表或映射 | 分别在候选、原表摘要或映射归属处拒绝。原计划仍引用旧候选时也会拒绝。 |
| 修复候选引用另一完整运行的映射 | 在映射归属处拒绝，即使候选摘要和四个输入都相同。 |
| 新覆盖齐全，漏掉 `11` 的原触发复验 | 拒绝关闭，在行为复验中指出缺少 `original`。 |
| 原表、映射及原触发复验均绑定到正确的新运行 | 两项关闭，当前审查范围通过技术门槛。 |

12 份记录中 5 份通过校验、7 份被拒绝。通过校验的记录包括仍如实阻断的单项关闭和仅用于覆盖的独立对照。旧初审和其收据仍保留历史归属。 [逐项诊断与初审摘要](generated/results.json) · [新原生向量表](generated/repair/coverage.txt) · [新编号映射](generated/mappings.json) · [新运行原件](generated/runs.json)

两次实际复跑均用同一修复制品，每轮执行两个完整四向量批次。正序、逆序的校验结果一致，独立实跑的判定和诊断一致。用归档原件回放可逐字节重建输出。结论限于模拟项目的两个初审发现，实际授权为空。 [冻结设计](DESIGN.md) · [独立重复的运行收据](live-repeat-runs.json)

## 复现

从实验仓库根目录执行，使用冻结的 Skill 提交。省略 `--evidence` 时，实际运行归档 arm64 制品并调用支持 MC/DC 的 LLVM 工具。

```sh
scratch=$(mktemp -d)
case_path=high-assurance-attribution/nasa-same-component-closure/validator-recheck
python3 -B "$case_path/run.py" /path/to/standards-driven-acceptance \
  --evidence "$case_path/generated" --output "$scratch/regrade"
diff -qr "$case_path/generated" "$scratch/regrade"
```
