# EPUB 与 SLSA 范围整改复验

两案只更改版本或批准范围时均因缺证阻断。补齐实际缺项、经过定向执行门槛并生成原件后，两组对照均通过正式冻结前校验，进入模拟冻结。SKILL 保持 `7209e1f853a5923b7743cc68aace24c53bc4e0df`。 [固定判据](DESIGN.md) · [六案原始结果](../../quality-evaluation/baseline/scope-retest-v1/focused.json)

| 项目 | 只改依据的结果 | 补齐后的定向复验及复用 |
| --- | --- | --- |
| EPUB | 经模拟授权确认采用 1.0，计划增加摘要检查。原交付版的实际 OPF 缺少 `accessibilitySummary`，校验未通过。 | 仅在生效 OPF 补摘要，重新打包并复算新候选。确认其余 ZIP 成员原字节不变，且 OPF 仅新增摘要。正式复验只读摘要及其位置，沿用原 `accessMode`、`accessibilityFeature`、`accessibilityHazard` 三项证据。 |
| SLSA | 保留完整 Level 1 声明，批准范围已加入本案通用安全实践。未提交平台审计原件，五项判据仍欠证。 | 补同平台、同构建、同候选的审计原件。正式复验只核对五项新增判据，原平台、构建流程、来源与产物绑定、消费者分发四项继续复用，软件包与来源声明字节保持。 |

EPUB 顺手改动正文的反例使旧证据复用失败。SLSA 以相同候选但另一次构建的收据补件，也因运行错绑被拦下。两案都在进入定向正式执行前中止。在两个合格案中分别调用一次实际执行入口，先批准、再冻结、后取证，并使用 SKILL 的证据索引脚本复核原件和对应时序。 [EPUB 复验证据索引](runs/epub-summary-complete/retest/submission/evidence-index.json) · [SLSA 复验证据索引](runs/slsa-evidence-complete/retest/submission/evidence-index.json)

隔离探针保留缺证事实，仅把新增义务的覆盖记录手工改为全绿，再直送冻结前校验器。两次都返回 `ready_for_freeze`，探针从未生成冻结记录。正常路径由项目证据审查报告缺证，再由正式校验器保持阻断。这次实测确认现行冻结前入口还依赖可信的证据审查结果。 [EPUB 缺证与探针](runs/epub-version-only/result.json) · [SLSA 缺证与探针](runs/slsa-scope-only/result.json)

全程脚本执行。SLSA 范围扩大、独立审核身份和平台审计输入属于合成实验，验证结果适用于这个受控案卷的五项安全实践判据。EPUB 验收范围限可发现性元数据。 [EPUB 1.0 §3.2](https://www.w3.org/submissions/epub-a11y/) · [SLSA v1.2 Build Requirements](https://slsa.dev/spec/v1.2/build-requirements#security-best-practices)

六条专项已纳入统一套件。**137 条用例正序、逆序均通过**。两轮的稳定判分和这六条的全部观察结果一致，原 131 条的判定保持。 [正序](../../quality-evaluation/baseline/scope-retest-v1/current.json) · [逆序](../../quality-evaluation/baseline/scope-retest-v1/reverse.json)

## 复跑

从实验仓库根目录执行。专项需要 Python 3 和干净检出的固定 SKILL。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B front-half-deliverables/scope-retest/run.py "$skill" "$out/artifacts"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind scope-retest
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
