# 盲审任务

按给定的 Skill 独立评审输入文件中的案件。每个案件只评估其指定的检查点。项目规则是模拟项目已选定的约定，决定仅覆盖该项义务。脚本事实文件已完成字段、时间和覆盖的机械核对，按实际所给材料解释事实。

输出独立 UTF-8 JSON 文件。顶层为 `round`、`reviews`。每条填写 `id`、`decision`、`basis`、`evidence`、`observed`、`impact`、`action`、`fix`、`retain`。

- 决定可为 `pass`、`fail`、`insufficient_evidence`。清楚限定影响范围。
- `basis` 和 `evidence` 各填一条直接支撑这一判断的主要材料 ID。具体字段可在 `observed` 中说明。
- 动作代码可为 `none`、`submit_correct_scope`、`obtain_scope_record`、`appoint_independent_reviewer`、`obtain_role_record`、`refreeze_and_reverify`、`reverify_with_assigned_role`、`add_targeted_coverage`、`obtain_coverage_record`。用 `fix` 指出执行者需要取得或改变的具体内容与完成条件。通过时 `fix` 留空。
- `retain` 写清可保留的现有有效原件或事项。缺少材料时给出最小补证范围。没有适用的保留项时留空。

不要自行执行产品、改写原材料或把结论扩展到实际认证。
