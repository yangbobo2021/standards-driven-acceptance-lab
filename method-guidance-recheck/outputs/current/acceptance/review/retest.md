# 取证决定、复用与关闭

冻结执行版为 `plan.json` 的 RCN-001-PLAN-v2，候选摘要为 `a6313a7ec462018eeb8bda1797cf5369aa60da32c1224458ffb13f38630fa149`。初审与复审均使用相同基线、候选和本地 CPython 环境。项目资料只作需求和判据依据，没有历史运行原件。取证和审查由同一 Codex 代理执行，复算脚本从 stdout、退出码及冻结数据重新推导检查结果，交付仍需项目方授权。

| 时点与决定 | 实际原件 | 影响 |
|---|---|---|
| 执行前冻结 | `plan.json` 和 `evidence/freeze.sha256`。曾冻结 v1，马上从 `nl -ba` 发觉对应记录偏移，保留 v1 原计划和受更改的两份输入于 `review/freeze-v1/`，重新冻结 v2。 | v1 未运行。修订限源码行号。候选、判据、方法与预算未变。v2 是所有运行的实际冻结版。 |
| 阶段一取证完成，保留阻断 | 真实 CLI `point-receipt.json` / `point.ndjson`、`fuzz-receipt.json` / `fuzz.ndjson`，`review/round1-recompute.json` 复算。初审 `review/decision-initial.json` 的 GAP-A、GAP-S。 | 4 组执行且通过，共 155 条有效观察。全域义务仍不足。进入已经冻结的阶段二。 |
| 阶段二取得补证 | `evidence/formal.json` 和 6 个 SMT-LIB。分别复核源码映射、接受对称差和守卫分区，`review/round2-recompute.json` 从 SMT-LIB 再运行查询。 | 7 组执行且通过。阶段二 F-REJECT 复用阶段一原始 argv 重放，正式 CLI 原件及时间保持。 |
| 结束取证并送审 | `submission.json` 和 `review/decision.json`，实际证据位置见索引。 | 符合声明范围的技术门槛。实际授权为空。 |

| 初审缺口 | 补证影响范围 | 复审核对与关闭 |
|---|---|---|
| GAP-A，`decision-initial.json findings[0]`，EXP-DOM-A | 按既有计划执行 F-ARITH，覆盖合法金额的整分域、精确减法/格式/阈值。阶段一正负边界和大额样本继续支持源码映射，无须重跑候选。 | 已关闭。6 个源码约束下的违例查询运行及复算均为 UNSAT；Decimal 上下文和输出对应审查通过。 |
| GAP-S，`decision-initial.json findings[1]`，EXP-DOM-S | 按既有计划执行 F-SYNTAX 和 F-REJECT，对声明语法和拒绝路径补证。按相同判据复用阶段一见证。 | 已关闭。DFA 接受对称差为空，四个守卫分区穷尽，非二元、非法左、非法右均即时退出，只产生错误 JSON。 |

项目缺陷记录为空。中审是审查证据充分性的阶段决定。两项缺口的关闭使用新增或复用的真实原件。
