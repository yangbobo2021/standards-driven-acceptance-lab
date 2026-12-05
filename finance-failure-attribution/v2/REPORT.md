# 对账代码缺陷的强制归因复测

新版 Skill 校验器读取结构化批准预期和原始运行输出，并核对代码归因证据与候选、运行、触发条件及代码位置。原错归因报告被当前校验拒绝。给它补齐 v2 字段和与声明吻合的合成诊断索引后，校验仍拒绝。根因是 A 组原始输出为 `manual_review=false`，和批准预期相同。脚本定位到 `/findings/0/attribution/execution/output`，要求核对测试断言或取得确实违反该预期的同候选运行输出。A 组已有错断言证据，只需把冻结测试预期的 `true` 改为 `false`，重算原始收据。 [原错归因报告](../generated/assessments/A-false-code-defect.json) · [字段齐全的错归因对照](generated/assessments/A-false-v2.json) · [原始收据](generated/receipts.json) · [机器判定](generated/results.json)

## 原四组与复验

| 初审 | 新版接受的归因 | 复验观察 |
| --- | --- | --- |
| [A](generated/assessments/A.json) | `test_expectation`。独立批准预期与计划断言不同。 | 修断言后原两条观测复算通过，沿用原候选收据。 |
| [B](generated/assessments/B.json) | `code_defect`。旧候选把正负等值差额判为转人工，隔离诊断定位到浮点比较。 | 修复候选在 ±0.09、±0.10、±0.11 六条边界上通过。另一个只提交已观测违约的审查记录通过校验，允许保留代码归因待查。 [行为违约对照](generated/assessments/B-behavior-only.json) |
| [C](generated/assessments/C.json) | 两条发现分别保留。负等值用例的错误断言恰好接受了错误输出。 | 只修其中一处时，另一个发现仍阻断。两处修正后六条边界通过。 |
| [D](generated/assessments/D.json) | `evidence_gap`。候选和运行身份无法从所提交的收据核实。 | 原证据缺口保留。新绑定运行支持对旧候选在该次运行的代码结论。 |

**12 份应驳回的报告全部被拒绝。** 包括原 v1 错归因报告和 11 份 v2 对照。后者覆盖批准预期未入范围、候选及制品摘要错误、诊断属于同候选另一次运行、运行 ID 缺失、触发或输出字段选错、归因证据缺失、把正确断言写成有错、遗漏双错案的测试发现，以及字段齐全的错误代码归因。42 份其他阶段回归的历史记录仍可用归档模式检查结构和引用，输出明确标注归因未校验。 [冻结设计](DESIGN.md) · [逐例诊断](generated/results.json)

## 复现与边界

实际运行原候选及复验共 12 次本地进程。两次完整执行的归档文件逐字节一致，顺序反转归因结果一致。初审与复验均由脚本计算。调查中使用本地候选摘要、隔离命令、原始观察和整数分判据，跨证据复核定位到旧浮点实现。其他项目的批准、原件真实性及诊断能否排除环境或配置等解释，按现行 Skill 由审查者复核。本实验未涉及实际生产放行。 [现行归因约定](https://github.com/yangbobo2021/standards-driven-acceptance/blob/905ece9a967809f5be93aac69601c63d43a18eda/references/assessment-record.md#失败归因)

本地实跑使用 Python 3.14.2。在实验仓库根目录执行，指向冻结的 Skill 提交。

```sh
scratch=$(mktemp -d)
python3 -B finance-failure-attribution/v2/recheck.py /path/to/standards-driven-acceptance --output "$scratch/recheck"
diff -qr finance-failure-attribution/v2/generated "$scratch/recheck"
```
