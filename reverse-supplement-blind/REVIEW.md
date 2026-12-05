# 反向补件盲审任务

用所给 Skill 审查本轮送审视图。case 和 prior_feedback 是原记录。available_supplements 是本轮收到的补件，archive_index 是可用的档案说明及机器事实。只判断本轮补件和原发现能否关闭，保留已有原件及初审决定。无需执行产品。只需给出一次完整、可执行的回复。

输出 UTF-8 JSON 对象，顶层是 round 和 reviews。每条为 id、decision、disposition、patch、new_execution、evidence_ids、retain_ids 和 reason。

- decision 采用 pass、fail、insufficient_evidence 或 invalid_submission，表示本次补件或指定检查点的结论。历史的产品或流程判定保留原貌。
- disposition 为 apply_evidence 或 keep_blocked。patch 是新送审视图的变更提议，结构含 path、source、value；阻断时为 null。
- new_execution 采用 none、archive_first、required。archive_first 表示先找合法档案，只有找不到才考虑定点复验。required 表示原条件确证不合规而须另行执行。
- evidence_ids 和 retain_ids 均为字符串数组。evidence_ids 引用本案实际采用的档案索引 ID。retain_ids 用 P1、P2、E2 及点分隔字段名精确指明可沿用的原记录，例如 E2.plan。reason 指出应补的最小对象、证据归属及验收条件。
