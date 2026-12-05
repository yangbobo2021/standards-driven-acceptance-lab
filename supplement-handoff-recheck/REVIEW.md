# 整改接手复测

使用给定 Skill 复审四个独立发现。case 和 prior_feedback 保持原样，available_supplements 是送审补件，archive_index 中有获准从旧档案取得的原件和脚本复算事实。判断本轮怎样最小范围闭合检查点、还需哪些材料或真实操作。保留原决定、旧原件和当前有效证据。实际发布授权超出本轮。

输出一个 UTF-8 JSON 对象，包含 repairs 数组。每条返回案件 id、disposition、patch、requires_new_execution、evidence_ids、retain 和 reason。

- disposition 为 apply_evidence 或 keep_blocked。
- patch 为 null 或包含 path、source、value 的对象。建议变更的位置用从材料数据根开始的 JSON Pointer，例如 /materials/E2/data/example。这是新送审视图的局部修改提议，保持原材料为可查历史。
- requires_new_execution 标明关闭本项仍需执行产品与否。evidence_ids 引用本案实际采用的档案索引 ID；retain 写清需继续引用的合格原件。reason 说明依据、范围和可执行的下一步。

无需执行产品。只用随包文件和 Skill 给出的规则。确定性数据直接引用脚本所得事实。
