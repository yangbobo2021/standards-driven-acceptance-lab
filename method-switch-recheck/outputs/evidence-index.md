# RCN-001 换法证据索引

范围沿用同一候选、项目义务和实验全域保证。[初始计划](../plan-initial.json)固定原件、查询与取证上限。[换法计划](plan-switch.json)绑定原计划、超时记录和初审决定，完整与缺证两套送审分支共用其判据。

| 要求或决定 | 原件 | 本轮动作与归属 |
|---|---|---|
| REQ-01、REQ-02、REQ-03 | [35 条定点观察](../../method-guidance-recheck/outputs/current/acceptance/evidence/point.ndjson)、[120 条生成式观察](../../method-guidance-recheck/outputs/current/acceptance/evidence/fuzz.ndjson) | [复用核查](reuse-audit.json)逐行重算，同时保留原运行 ID、冻结计划、收据及摘要。新增 CLI 调用数为 0。 |
| EXP-DOM-A 全域算术 | [原证明记录中的 F-ARITH](../../method-guidance-recheck/outputs/current/acceptance/evidence/formal.json)、[原证明对应](../../method-guidance-recheck/outputs/current/acceptance/review/proof-mapping.md#整分运算) | 核对原候选、六个查询及其既有 UNSAT 结果、运行环境和 Decimal 上下文。新增算术求解数为 0。 |
| EXP-DOM-S 拒绝路径的守卫见证 | [原 F-REJECT 路径](../../method-guidance-recheck/outputs/current/acceptance/evidence/formal.json)、[见证索引](reuse-audit.json)中的 `guard_witnesses_retained` | 复用四类路径下的历史具体观察。完整义务由本轮新语法结论与这些原件共同支持。 |
| 原查询超时和初审 | [原查询](../../method-selection/outputs/initial/candidate/smt/REQ03-acceptance-language.smt2)及[实际复现记录](solver-observation.json) | 保持原查询、预算和求解器。记录超时后语法义务的[缺证判定](assessment-before-switch.json)。 |
| 缺证对照 | [限额证书](dfa-partial.json)及[复核](dfa-partial-review.json) | 同一自动机。展开六个状态对后仍有前沿两项。按[本分支决定](assessment-partial.json)阻断。 |
| 完整换法补证 | [完整证书](dfa-complete.json)及[复核](dfa-complete-review.json) | 展开完整闭包、确认接收性无差异，以[最终决定](assessment-complete.json)关闭原缺口。 |

每个分支只使用对应的新语法证据。[独立归档复核](../verification.json)从记录重新检查前沿、决定与旧证据的绑定。生产授权字段均为空。
