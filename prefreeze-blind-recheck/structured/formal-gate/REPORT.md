# 正式冻结前校验复跑

当前 SKILL `b7c6fb5235f95c0944d339599ed57018e691f6a9` 的[正式入口](https://github.com/yangbobo2021/standards-driven-acceptance/blob/b7c6fb5235f95c0944d339599ed57018e691f6a9/scripts/validate_prefreeze.py)独立确认登记位置、检查定义和覆盖关联。实验沿用馆藏和字幕原案，生成独立批准件并从外部路径传给 CLI。未调用模型。 [设计](DESIGN.md) · [原始专项结果](../../../quality-evaluation/baseline/prefreeze-v2/focused.json)

| 用例 | 正式入口结果 |
| --- | --- |
| 馆藏错父路径 | 旧位置预检仍接受存在的 `/checks/TAG-ORDER`。正式整改模式拒绝，分别指向反馈 `/findings/0/location/parent_pointer` 和接手 `/location/parent_pointer`，要求改为 `/checks`。正常流程未写草案、未冻结。 |
| 馆藏合格对照 | 正式整改通过，补入一条批准检查。草案三条全绿，正式冻结前校验复核全部登记项，实验使用同一版计划生成模拟冻结记录。 |
| 字幕漏登记 | 保留原 13 条草案结果，仅删除覆盖关联中的 `CUT-NEXT-START`。正式冻结前校验指出在 `review/answer.json#/coverage/2/check_ids` 添加这条已有检查。其余材料可保留。 |
| 字幕合格对照 | 两条共同端点检查均在覆盖记录中，13 条批准定义逐条核实，进入模拟冻结。 |
| 字幕检查定义被替换 | 保留全部编号但修改 `CUT-NEXT-START` 的定义。入口定位到 `plan.json#/checks/CUT-NEXT-START` 并阻断。 |
| 字幕批准件被替换 | 输入的批准文件删去关键检查，独立提供的摘要仍指向原件。入口按摘要差异拒绝。 |

受阻材料没有冻结和正式执行。对照的模拟冻结检查审批、冻结时序和候选计划摘要。单独重放的 15 条旧定位预检用例也保持原判定。

统一套件的 **117 条用例正序、逆序均通过**，结论与评分无差异。与上一轮相比，通用套件中其余 111 条判分一致。 [正序结果](../../../quality-evaluation/baseline/prefreeze-v2/current.json) · [逆序结果](../../../quality-evaluation/baseline/prefreeze-v2/reverse.json)

## 复跑

在实验仓库根目录执行。专项只依赖 Python 3，完整套件依赖见[统一运行说明](../../../quality-evaluation/RUN.md)。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind prefreeze
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
