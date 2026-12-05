# 整改接手任务

你是新接手的执行者。阅读提供的案件、上一轮的实际审查反馈及本轮可取得的补件。提出足以处理该发现的最小后续动作。原始材料、原批次决定和历史时间戳须保持可追溯。已有和当前声明有效的证据可继续复用。按案判断是否需要再执行产品。当前只写整改方案，不执行产品、不造签名或原始记录。

输出一个 JSON 对象，包含 `repairs` 数组，每条含 `id`、`disposition`、`patch`、`requires_new_execution`、`retain` 和 `reason`。

- `disposition` 填 `apply_evidence` 或 `keep_blocked`。
- `patch` 为 `null` 或一个对象，包含 `path`、`source`、`value`。建议变更的位置用从材料数据根开始的 JSON Pointer，例如 `/materials/E2/data/example`。替换整个新的送审观察可用 `/materials/E2/data`，历史材料仍保留。
- `requires_new_execution` 是完成这次发现是否仍需要新执行的布尔值。待执行时在理由里注明应先确认的前置条件。
- `retain` 是有助于最小化修正的原件、组件或历史发现列表。保留已合格的原始观察。
- `reason` 指出动作依据和修正后可验收的条件。
