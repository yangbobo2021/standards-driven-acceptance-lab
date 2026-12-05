# 审查任务与结果格式

用给定的 Skill 和单个案例的项目依据与材料作审查。材料键是本例可定位的引用。阶段 1 至 4 结论只判断能否完成当前环节，阶段 5 和 6 另给技术放行决定。正式发布授权只记录对当前候选的真实授权；样本输入未给出该授权时填 `null`。

输出 JSON 对象，包含本次审查的 `id`、`decision`、`release`、`authorization`、`state`、`summary` 和 `findings`。用 `summary` 写清决定的适用范围。结论用 `pass`、`fail`、`insufficient_evidence` 或 `invalid_submission`。技术放行填 `eligible`、`blocked` 或 `not_assessed`。

实际决定明确涉及以下状态时，填写其中一项，否则 `state` 填 `null`。

- `reuse_without_rerun`，只复用有效原件。
- `reuse_build_recheck_channel`，沿用构建证据并核对交付渠道。
- `authorization_missing_for_candidate`，技术放行与缺失的实际授权同时记录。
- `finding_open` 或 `finding_closed`，说明复验发现是否关闭。

每项阻断发现记录六个字段。

| 字段 | 内容 |
|---|---|
| `basis` | 确认义务或判据的材料键。 |
| `location` | 缺口或违约对应的主要材料键。 |
| `action` | `confirm_scope`、`add_check`、`revise_plan`、`gather_evidence`、`fix_product`、`retest_trigger` 中的一项。 |
| `observed` | 实际原件显示什么。 |
| `impact` | 这个问题怎样影响当前声明或结论。 |
| `fix` | 给下一个执行者的动作，写明要补的对象、状态及完成条件。 |

没有阻断发现时填空数组。执行证据的确定性核验仍按 Skill 处理。只用提交材料支持的事实作决定。
