# 实际证据索引

以 `acceptance/` 为路径根。冻结身份见 `evidence/freeze.sha256`。执行版 RCN-001-PLAN-v2 的 SHA-256 为 `9d9c0f1bf52c08518efb7f344aa6ddc944d03738dce02febf8c28a06ed9b648d`。候选和冻结件也通过 `submission.json`、`results.json` 和运行收据的哈希关联。全部路径为包内定位。

| 冻结项 | 运行 ID 和实际原件 | 检索片段与质量核对 |
|---|---|---|
| DEL-01 | `candidate/compare.py`，`source/PROJECT.md`、`source/requirements.md`、`source/TASK.md`、`source/authority.md` | 候选摘要与输入一致；标准按原 PDF 页与条款定位，官方原文使用来源和摘要定位。 |
| DEL-02 | `baseline.json`、`plan.json`、`review/design.md`、`review/proof-mapping.md` | 5 条必验要求与 7 组检查；原 v1 和实际 v2 的时序在复核记录。 |
| P-DIFF / P-THRESH / P-REJECT | RCN-001-POINT，`evidence/point-receipt.json`、`evidence/point.ndjson` | D01–D08、T01–T10、R01–R17；单行定位全部 argv、stdout/stderr、退出、预期和断言。 |
| F-GEN | RCN-001-FUZZ，`evidence/fuzz-receipt.json`、`evidence/fuzz.ndjson` | seed 20261205；G001–G120，生成形态与分组、判定区域及原始 CLI 观察。 |
| F-ARITH | RCN-001-FORMAL，`evidence/formal.json` 中 `F-ARITH`，同目录 A01–A06 的 SMT2，`review/proof-mapping.md` | 源码 AST 归属、CPython 子进程的 Decimal 上下文、各违例查询结果。独立重算结果在 `review/round2-recompute.json`。 |
| F-SYNTAX | RCN-001-FORMAL，`evidence/formal.json` 中 `F-SYNTAX` | 原正则和解析 token、四字符类、全部可达状态转移与对称差见证列表。 |
| F-REJECT | RCN-001-FORMAL，`evidence/formal.json` 中 `F-REJECT` | 四个互斥完备的守卫分区，阶段一见证复用哈希、行号和案例 ID。 |
| DEL-04 | `submission.json`、`results.json`、`defects.json` | 计划分母、执行分母与实际通过分别核实，样本数和证明义务独立呈现。 |
| DEL-05 | `review/submission-initial.json`、`review/results-initial.json`、`review/decision-initial.json`、`review/decision.json`、`review/retest.md` | 初审两处全域缺口及关闭路径。当时的原始结果均保留，最终差异是预先冻结的新增取证。 |

索引在送审补录。验证计划、判据及实际运行收据继续按原摘要保留。工具前置摩擦与本次流程约定记录见包根 `FLOW.md`。
