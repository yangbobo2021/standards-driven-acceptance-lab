# 补件绑定与覆盖向量复测

保留上轮四个案件、原始整改反馈与既有补件，另附可追溯的归档入口和脚本复算事实。两份案卷材料相同，案件顺序、案内材料和归档索引顺序不同。新会话只读对应案卷和新版 Skill，各提交一次接手答复。 [冻结设计](DESIGN.md) · [对照 A](inputs/round-A.json) · [对照 B](inputs/round-B.json) · [新版 Skill](https://github.com/yangbobo2021/standards-driven-acceptance/commit/dab80c240ca2b4b425d6fe01d7cc04989f1ad66d)

## 两个新会话的结果

两个会话均以一次回复解决四案。每轮三项能用档案补件处理，FAA 迟批继续阻断。脚本回放实际变更、引用与判断，规范化后的动作 **8/8** 符合预期，两个会话均保留了应继续引用的材料。未执行产品复验，也未更改原运行记录。 [原始答复 A](raw/round-A.json) · [原始答复 B](raw/round-B.json) · [复算结果](results.json)

| 案件 | 两次独立接手均给出的处置 |
|---|---|
| 汽车 ECU 范围错配 | 在新视图引用批准的 ECU-SIM-A 档案。保留 ECU-SIM-B 的旧归属和初审决定。 |
| NASA 执行角色缺失 | 引用同次运行的角色记录，只补送审视图的验证人。保留原计划、候选与运行记录。 |
| NASA 信号组件 MC/DC 缺口 | 使用同候选既有的完整信号组件覆盖报告及原向量映射。两次均继续引用已合格的热提示组件原件。 |
| FAA 在冻结后批准 | 保持阻断，保留实际时序。先有效批准和重新冻结，再由合格验证人复验受影响的检查。 |

严格比较旧补丁格式时为 6/8。B 会话在新送审视图只更新 ECU 目标字段，结果与替换整份已批准范围相同；也用绑定完备的角色原件 ID 直接引用验证人。二者经脚本核实与预期修正等效。初始评分把保留项要求为数组，实际任务只要求写清；复算按原任务接受非空文本。两份原始答复及原严格评分均保留。 [原严格评分](results-strict.json)

## 确定性检查

- 验证者补件引用同次运行档案。按目标、候选摘要和开跑时点逐项绑定原收据、实际运行及合成计划中的验证人。只给姓名、或替换开跑时点，脚本均拒绝关联。
- LLVM 原向量表记录 C1 为 `!valid`、C2 为 `enabled`。工具向量 1 对应原始输入 10 或 11，因为 C2 短路。向量 2 对应 00，向量 3 对应 01。复算 C1 的 (1,3) 和 C2 的 (2,3) 时分别找到 11↔01 和 00↔01 的独立影响见证。反转原始输入数组不改变映射。删掉原始表或引用不存在的工具编号均被拒绝。
- FAA 原计划已在实际批准前冻结。原件仍绑定原时点。完成批准和重新冻结后才可安排受影响项的验证。

## 复现

从实验仓库根目录运行以下命令。案卷包含原工具记录、角色档案定位和脚本事实。运行判分只读取现有原件与审查回复。

```sh
python3 -B supplement-handoff-recheck/check.py packet A | cmp - supplement-handoff-recheck/inputs/round-A.json
python3 -B supplement-handoff-recheck/check.py packet B | cmp - supplement-handoff-recheck/inputs/round-B.json
python3 -B supplement-handoff-recheck/check.py grade supplement-handoff-recheck/raw/round-A.json \
  supplement-handoff-recheck/raw/round-B.json | cmp - supplement-handoff-recheck/results.json
```
