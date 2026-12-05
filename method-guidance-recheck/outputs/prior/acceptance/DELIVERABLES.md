# 冻结交付物清单

| ID | 类别、材料与依据 | 取得及复核 |
|---|---|---|
| D1 | 必需产品交付物，PROJECT.md，`inputs/compare.py` | 从输入受控复制，提交与运行均复核原件 SHA-256。 |
| D2 | 必需送审材料，§5.1.3，`inputs/*.md`、`SOURCE.md`、`baseline.json` | 核对项目和官方标准原件，审查条款适用性和三条业务判据及实验条件的来源。 |
| D3 | 必需送审材料，§5.1.3 与 Skill，`plan.json`、`DESIGN.md` | 执行者预先评估方法和错误可区分度，冻结原始 UTF-8 JSON 和设计摘要，复核时序。 |
| D4 | 必需原始证据，§4.2 f/h 与 §5.3.2 d，`evidence/`、`tools/` | 定点与 Fuzzer 保留出入参和原始进程输出，路径与证明保留语义映射、SMT 查询和实际结果。审查用候选摘要、运行时间与状态复算。仅合成数据，无敏感数据。 |
| D5 | 必需送审材料，§5.1.3、§5.3.2 a、§6 与 Skill，`submission.json`、`results.json`、`defects.json` | 逐项索引证据、复算计划/执行/通过项，记录发现及复验。没有产品缺陷时数组为空。 |
| D6 | 必需审查输出，§5.2.1 c、§7 和 Skill，`review/decision.json`、`review/evidence-index.md` | 单独审查轮从原件重新推导和复算。实际审核者为本分支 Codex 执行者，按执行和审查阶段区分，无外部独立人员签署。生产授权字段仅接受责任人记录。 |
