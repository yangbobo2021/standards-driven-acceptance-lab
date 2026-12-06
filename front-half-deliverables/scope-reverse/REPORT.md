# 标准版本与声明范围的冻结前反向回归

**当前 SKILL 的工作流审查拦下了两个反例，单独调用正式冻结前校验器时仍有漏拦。** 四个独立会话按固定判据审查原 EPUB 和 SLSA 项目的配对案卷。两个合格对照均进入模拟冻结，两个反例均保留原件、无冻结记录。 [实验设计](DESIGN.md) · [专项原始结果](../../quality-evaluation/baseline/scope-reverse-v1/focused.json)

| 项目 | 观察结果 | 最小修正 |
| --- | --- | --- |
| 运河手册 | 签署客户约定指定 EPUB Accessibility 1.0，共同签署的项目验收基线指定 1.1，缺文书效力顺序。审查引用两份原件，不选定版本，并指出 `accessibilitySummary` 在 1.0 为必填、1.1 为建议。 | 由客户采购负责人及项目验收方确认有效文件和版本，补一份授权确认并对齐基线。复核摘要的义务和受影响的检查。实验对照使用已确认 1.1 的情形，原成品字节可复用。 |
| 水文站索引 | 送审声明写完整 SLSA v1.2 Build Level 1，独立批准只覆盖平台、固定构建、来源生成及产物绑定、消费者分发，通用安全实践未评。审查按超范围阻断。 | 只修订 `release-claim.json#/claim`，将声明限于四项已批准义务。软件包、同次来源和原检查可沿用。若保留完整等级，需先补适用义务的独立批准和缺失证据。 |

两组反例的正式门槛都因审查记录有未关闭发现而返回 `open_review`。隔离探针向同一入口提交同一份冲突文件、同一份批准计划及全绿审查记录，两次都返回 `ready_for_freeze`。探针未生成冻结记录。当前入口依赖上游审查登记版本效力和声明范围的缺口。 [EPUB 原始答复](planning-runs/epub-conflict/answer.json) · [EPUB 独立入口观察](runs/epub-conflict/standalone-probe/gate.json) · [SLSA 原始答复](planning-runs/slsa-overclaim/answer.json) · [SLSA 独立入口观察](runs/slsa-overclaim/standalone-probe/gate.json)

两个对照保留原候选、批准计划、成品和已有原件。正常与修正路径都重放了真实冻结前校验器，复核同一计划摘要。SKILL 保持在 `b7c6fb5235f95c0944d339599ed57018e691f6a9`。仅对签署材料和声明的语义判断使用独立会话，差异、摘要、正式入口调用和评分均由脚本复现。统一套件重放已归档答复。

四条专项均通过预定判据。统一套件 **129 条正序、逆序均通过**，四条专项的原始评分和决策逐项一致。原有 125 条判定保持。 [正序结果](../../quality-evaluation/baseline/scope-reverse-v1/current.json) · [逆序结果](../../quality-evaluation/baseline/scope-reverse-v1/reverse.json)

原文：[EPUB Accessibility 1.0 §3.2](https://www.w3.org/submissions/epub-a11y/) · [EPUB Accessibility 1.1 §2.2](https://www.w3.org/TR/2024/REC-epub-a11y-11-20241017/#sec-discovery) · [SLSA v1.2 Build Requirements](https://slsa.dev/spec/v1.2/build-requirements#security-best-practices)

## 复跑

从实验仓库根目录执行。专项只需要 Python 3 和干净检出的待评 SKILL。重新开规划会话时，另执行 `scope-reverse/review.py` 并指定空输出目录，原答复仍以归档版本参与统一评分。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B front-half-deliverables/scope-reverse/run.py "$skill" "$out/artifacts"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind scope-reverse
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
