# 正式冻结前原始证据校验复跑

**原 EPUB 和 SLSA 案均保留全绿审查记录。正式入口直接读取原件，拦下全部七个反例，两个合格对照通过并进入模拟冻结。** 版本 3 独立批准绑定候选、需验证的原件摘要、候选与运行绑定及每条检查的实际判据。未调用模型。 [设计](DESIGN.md) · [九案原始结果](../../quality-evaluation/baseline/native-evidence-v1/focused.json)

| 成品 | 反例和最小整改 | 合格对照 |
| --- | --- | --- |
| EPUB 1.0 | 缺批准的 EPUB 字节时找回对应候选。实际 OPF 缺必填摘要时，定位到 `BOOK/contents.opf#metadata/schema:accessibilitySummary` 并只补该项。若补摘要时改了正文，校验器拒绝复用原候选的证据。 | 正式执行一次摘要检查。其余包内成员不变，且排除新增摘要后的 OPF 一致，复用原三项元数据证据。 |
| SLSA Level 1 实验台架 | 缺审计原件时按一个文件补齐五项检查。同候选但另一构建的原件在 `/scope/invocation` 处拦下，要求找回正确构建的原件。正确绑定的原件若记录消费者可发布，定位到 `/records/access-controls`，只修正并复验访问控制。 | 正式执行一组五项新增安全实践检查。旧平台、固定构建、来源生成及产物绑定、消费者分发证据全部沿用。 |

使用旧版批准走正式原始证据门槛也会阻断。合格对照的模拟冻结记录含批准、范围、计划、审查及原始证据摘要。 [EPUB 复验及复用](runs/epub-verified/result.json) · [SLSA 复验及复用](runs/slsa-verified/result.json) · [SLSA 缺证原始诊断](runs/slsa-missing-audit/draft/gate.json) · [SLSA 原始判据失败诊断](runs/slsa-raw-criterion-failed/draft/gate.json)

范围绑定和证据捕获继续由独立渠道确认。正式脚本对锁定的原始字节重算，项目实际授权身份、原件真实性及其它无法用本规则表达的义务仍由项目审查者核实。SLSA 原件与权限均为受控合成台架的验证输入。

统一套件的 **146 条用例正序、逆序均通过**。九条专项的原始观察一致，其余 137 条原判定保持。另独立重放了 15 条旧定位预检用例和两次正式执行的原件校验。 [正序结果](../../quality-evaluation/baseline/native-evidence-v1/current.json) · [逆序结果](../../quality-evaluation/baseline/native-evidence-v1/reverse.json)

## 复跑

从实验仓库根目录执行，使用干净检出的 [SKILL `4a846e9`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/4a846e9df1cb9d20ecdd5b71f2d5cf79ba972509)。专项仅需要 Python 3。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B front-half-deliverables/native-evidence/run.py "$skill" "$out/artifacts"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind native-evidence
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
