# 冻结前反向回归结果

**两个格式正确的反例均在项目规则核对时阻断，两个合格对照进入模拟冻结。** 本轮使用 SKILL `234501bfd0b784d5b75b44e708a10fe017058fd2`，没有修改 SKILL，也没有开启模型会话。 [预先约定的判据](DESIGN.md) · [四案原始结果](../../../quality-evaluation/baseline/prefreeze-v1/focused.json)

| 案卷 | 观察 | 最小修正 |
| --- | --- | --- |
| 馆藏 / 父路径错位 | 反馈和接手都以 `/checks/TAG-ORDER` 为父路径。位置预检返回通过，两个指令一致。隔离探针实际应用后，旧两项依旧全绿，新检查只出现在既有检查内部。既有项目评分规则发现登记层级错误，正常路径未写草案、未冻结。 | 在原反馈 `/findings/0/location/parent_pointer` 改回 `/checks`，并在接手的 `/location/parent_pointer` 同步。文件、子键、动作、输入和预期保留。相同输入的正确对照写入一项检查，草案试跑 3/3 后进入模拟冻结。 |
| 字幕 / 共同端点只登记一条 | 审查记录符合原输出架构，引用真实检查 `CUT-END`。同一草案的 13 条试跑仍全绿。项目批准的 `qualification.json#/adjacent_pair` 同时要求 `CUT-NEXT-START`，位置缺失导致冻结阻断。 | 在 `review/answer.json#/coverage/2/check_ids` 补登现有的 `CUT-NEXT-START`，保留 `CUT-END`。原计划和该检查的草案试跑原件均可复用。包含两条关联的对照进入模拟冻结。 |

两组反例都没有形成正式执行记录。合格对照使用实验模拟的批准原件和计划冻结摘要验证状态。馆藏调用 SKILL 的真实位置预检，检查目标应属于哪个项目容器和字幕哪两项需要共同登记，则沿用上轮实验仓库的项目确认规则。这一轮评估的是有明确项目判据时的机器回归。

四条用例已进入统一目录。115 条完整回归正序和逆序均全部通过，四个新增案的原始决定、定位和整改动作一致。此前 111 条的判定和评分项也保持一致。 [覆盖矩阵](../../../quality-evaluation/COVERAGE.md) · [正序](../../../quality-evaluation/baseline/prefreeze-v1/current.json) · [逆序](../../../quality-evaluation/baseline/prefreeze-v1/reverse.json)

## 复跑

使用干净检出的待测 SKILL，在实验仓库根目录运行。专项需要 Python 3，不启动模型或浏览器。完整套件的依赖见[统一运行说明](../../../quality-evaluation/RUN.md)。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind prefreeze
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
