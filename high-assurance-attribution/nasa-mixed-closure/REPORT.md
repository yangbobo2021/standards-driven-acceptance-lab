# NASA 覆盖缺证与代码 BUG 的混合关闭

同一份 NASA 项目审查中，**两种部分关闭均通过逐项校验并继续阻断，只有两项关闭才满足本轮技术门槛**。四份错误关闭报告全部被拒绝。闭合项在后续送审中保留相同的检查条目、计划与原始证据引用。 [冻结设计](DESIGN.md) · [初审](generated/initial.json) · [逐项诊断](generated/results.json)

本轮在原 NASA 模拟项目中，将覆盖缺证放在独立的 `thermal_notice` 组件，代码缺陷沿用原 `signal_notice` 的 `DEFECT_CONTROL` 构建。同一份集成候选清单绑定调用入口和组件版本。修复时只更换信号组件的二进制，热组件保持原版本。这样可以测试热组件已关闭的覆盖义务能否继续引用，同时对信号组件实际复验。 [集成清单](generated/manifest.json) · [审查计划](generated/plans.json)

| 复审输入 | 结果 |
| --- | --- |
| [仅关闭热组件覆盖](generated/assessments/coverage-only.json) | LLVM 原表和编号映射绑定完整运行，两个独立影响对都能复算。覆盖已关闭；信号组件的代码缺陷仍开放，**阻断交付**。 |
| [仅关闭信号组件代码缺陷](generated/assessments/code-only.json) | 修复组件上原触发 `11` 输出 `0`，另三个冻结状态也符合预期。代码缺陷已关闭；热组件仍缺覆盖证据，**阻断交付**。 |
| [两项均关闭](generated/assessments/both.json) | 两条已核对的关闭证据可以一起使用，本轮技术判定为 `pass`。两种部分关闭中已通过的条目在本记录原样保留。 |
| [覆盖映射串轮](generated/assessments/wrong-coverage-run.json)或[信号诊断补件串轮](generated/assessments/wrong-code-run.json) | 候选、组件版本和观测相同，实际运行不同。校验器分别定位到覆盖映射和诊断补件，拒绝把该项标为已关闭。另一条有效证据可继续用于对应的部分关闭报告。 |
| [漏掉初审发现](generated/assessments/omit-original-finding.json)或[把开放项写成通过](generated/assessments/open-as-pass.json) | 拒绝提交。缺覆盖发现时列出其初审 ID，开放的代码发现对应通过检查时定位到该项状态。 |

## 复现范围

每轮实际运行两个热组件的四向量批次、两次信号缺陷触发和四个信号修复状态，共 14 次组件调用。热组件保留 LLVM 原表、原始剖面和收据。使用原归档证据复算可逐字节还原结果，另一次独立活跑的关闭判定和诊断一致。校验以同一份初审为依据，证据引用由送审记录保留。两项关闭仅覆盖本实验冻结的两个义务，实际授权为空。 [热组件原始覆盖](generated/thermal/primary/coverage.txt) · [信号复验收据](generated/signal-runs.json)

从实验仓库根目录执行，检出设计指定的 Skill。活跑需要支持 MC/DC 的 LLVM 和可执行原 arm64 二进制的环境。

```sh
scratch=$(mktemp -d)
case_path=high-assurance-attribution/nasa-mixed-closure
python3 -B "$case_path/run.py" /path/to/standards-driven-acceptance \
  --evidence "$case_path/generated" --output "$scratch/regrade"
diff -qr "$case_path/generated" "$scratch/regrade"
```
