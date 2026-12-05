# ECU 关闭规则的校验器回归

现行 Skill 校验器接受一份完成定向复验的关闭记录和两份如实保留阻断的开放记录。另交入 **10 份声称已经通过但不满足关闭条件的报告，全部拒绝**。`--retest-for` 指定未更改的初审文件，因此删除 `retest` 本身也无法逃过校验。 [冻结设计](DESIGN.md) · [原初审](../../generated/assessments/ecu-cause-unknown.json) · [逐项诊断](generated/results.json) · [Skill 关闭规则](https://github.com/yangbobo2021/standards-driven-acceptance/blob/27f81d512d9f9f94fec9e916006759e0c3b14fa9/references/assessment-record.md#运行类发现的关闭校验)

| 对照 | 新版校验结果 |
| --- | --- |
| 只补配置、只补依赖、两者齐备但缺调用 | 可用补件继续保留。强行关闭时分别指出缺依赖和调用、缺配置和调用、仅缺调用。开放记录仍阻断。 |
| 同候选的另一轮补件 | 整组串轮或只串调用记录均拒绝关闭。校验定位到具体补件，指出运行 ID 和原收据引用不符。 |
| 缺原触发、用邻近状态冒充原触发 | 均拒绝关闭。原触发 `1,0` 须在修复版本实际执行，标成 `original` 的 `1,1` 收据无法替代。 |
| 复验实际仍用旧配置 | 拒绝关闭。原触发的旧结果为 `1`，既不满足结果判据，也不匹配修复配置。另一份对照在 `1,1` 上仍得到正确的 `1`，校验只因实效配置 SHA-256 与批准修复不符而拒绝。 |
| 同次补件齐全、按修复配置重放 | 允许关闭这一行为发现。配置和提供方摘要均已核对，原触发 `1,0` 得到 `0`，其余冻结场景 `0,0`、`0,1`、`1,1` 得到 `0`、`0`、`1`。 |

已录得失败的 ECU 修复只改实效部署配置。候选制品和提供方摘要保持一致。收据文件摘要、具体运行与观察指针、候选、目标和验证人均用于补件绑定。诊断材料只说明旧行为如何形成，关闭结论来自按批准配置执行的定向复验。 [批准的复验计划](generated/retest-plan.json) · [原始收据](generated/runs.json) · [补件](generated/supplements.json) · [通过的关闭记录](generated/assessments/closed.json) · [输出正确的旧配置对照](generated/assessments/stale-green.json)

## 复现与范围

两次诊断复现、四个修复配置状态和一个仍输出正确值的旧配置状态共七次真实网关及提供方调用。校验器以正序、逆序检查同一批报告，诊断相同。独立执行整套脚本两次，归档逐字节一致。关闭范围限于原 ECU 模拟发现，实际授权为空。审批真实性和诊断充分性仍按 Skill 的审查约定核对。

从实验仓库根目录执行，使用可执行原 arm64 候选的环境，检出对应 Skill 版本。

```sh
scratch=$(mktemp -d)
python3 -B high-assurance-attribution/closure/validator-recheck/run.py /path/to/standards-driven-acceptance --output "$scratch/recheck"
diff -qr high-assurance-attribution/closure/validator-recheck/generated "$scratch/recheck"
```
