# NASA 和 FAA 的关闭校验器回归

用原初审调用新版 Skill 的 `--retest-for`。**两份证据齐全的报告通过关闭校验；两份开放记录通过记录校验并继续阻断；13 份错误关闭报告全部被拒绝。** 上轮格式校验曾接受的两份错误通过报告保持原始字节，使用本轮的关闭校验时因缺关闭记录被拒绝。 [冻结设计](DESIGN.md) · [逐项判定](generated/results.json) · [Skill 关闭规则](https://github.com/yangbobo2021/standards-driven-acceptance/blob/327caae008bd6fb0f1202c8f0a4ea10476dd90d2/references/assessment-record.md#覆盖缺证和迟批的关闭校验)

| 案例 | 通过所需证据 | 驳回情况 |
| --- | --- | --- |
| **NASA 覆盖缺证** | LLVM 原表与编号映射绑定到批准的同一完整运行。收据和报告摘要匹配，从四条实际输入独立复算 `C1`、`C2` 的影响对。保留早期 50% 的另一轮记录，NASA 产品未重跑。 | 缺原表、缺映射、映射与原件不符、把映射绑到另一轮，或以同候选的早期收据替代完整运行。 [成功记录](generated/assessments/nasa-complete.json) · [跨轮映射反例](generated/assessments/nasa-cross-run-map.json) |
| **FAA 迟批** | 新批准早于冻结，冻结早于新执行。摘要把新执行绑定到冻结及其批准。授权非作者在原归档制品上实际执行四条受影响用例，均符合预期。 | 事后补批、复用旧执行、漏 `11`、从批准计划删去旧批次用例、篡改批准与冻结的关联摘要、以作者作验证者。 [成功记录](generated/assessments/faa-complete.json) · [缺用例反例](generated/assessments/faa-missing-vector.json) |

普通 v2 校验仍用于首次审查与记录一致性。关闭复审时由审查者明确指定初审文件，确保缺少关闭记录的提交也进入拒绝路径。模拟审批记录、源条件模型和冻结范围的项目依据仍按 Skill 约定核实。此次通过仅覆盖列出的初审发现，实际发布授权为空。 [批准计划](generated/plans.json) · [NASA 补件](generated/nasa-mappings.json) · [FAA 首次实跑](generated/faa-capture.json) · [FAA 独立重跑](faa-repeat-capture.json)

## 复现

正序、逆序校验的逐项诊断一致。FAA 两轮各实际执行四个用例，项目脚本和新版 Skill 的判定在两轮中一致。重读 FAA 的首次原始收据可逐字节复建归档。

```sh
scratch=$(mktemp -d)
python3 -B high-assurance-attribution/non-trigger-closure/validator-recheck/run.py /path/to/standards-driven-acceptance \
  --faa-capture high-assurance-attribution/non-trigger-closure/validator-recheck/generated/faa-capture.json --output "$scratch/regrade"
diff -qr high-assurance-attribution/non-trigger-closure/validator-recheck/generated "$scratch/regrade"
```
