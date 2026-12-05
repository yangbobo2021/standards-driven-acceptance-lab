# 交付物清单

| ID | 材料及用途 | 依据与级别 | 取得和实际接收方 | 格式、计划位置、质量判据 |
| --- | --- | --- | --- | --- |
| D1 | 两页候选和正常预约流程，产品 | 项目必需，WCAG 配置审查对象 | 项目负责人提供 `input` 原件，目标用户在 Chrome 使用；逐字节副本随包 | HTML 原件 `candidate/apply.html`、`candidate/confirm.html`。项目约定为 Markdown。`review/freeze.json` 固定摘要；复核文件、URL、条件、页面和流程。身份缺失影响两条必验项。 |
| D2 | 候选范围和标准依据、计划与辨别力复核，送审 | Skill 必需，条款判据来自标准和项目 | 验收执行前从项目、候选、标准推导，交证据审查者 | `review/baseline.md`、`review/plan.md`、`review/freeze.json`，UTF-8 Markdown / JSON。可追到要求及检查，摘要和冻结时序可验证。 |
| D3 | 实际浏览器记录和运行收据，送审 | Skill 配置必需 | 执行者启动本机 Chrome，Playwright 逐键送可信事件并只读观测；交证据审查者 | `evidence/<run-id>/run.json`、`trace.jsonl`、`playwright-trace.zip`，另保留结果截图。能核对浏览器、版本、环境、页面、候选及运行状态，定位步骤、真实按键、焦点前后及结果。 |
| D4 | 实际证据索引，送审 | Skill 必需 | 执行者按冻结检查和原始文件生成，交证据审查者 | `review/evidence-index.md`，UTF-8 Markdown。逐项映射步骤、差异及缺项。 |
| D5 | 技术验收决定及发现项，审查输出 | Skill 必需，项目需发布门槛 | 审查者从判据和实际原件重核，交项目发布主管 | `review/assessment.json`，UTF-8 JSON。逐项充分性、总体判定和技术门槛可追溯。实际授权无凭据时空值。 |
| D6 | 复验与关闭记录，审查输出 | Skill 有条件必需 | 有阻断初审才由审查者按项记录，交项目发布主管 | `review/retest.md` 或等效记录。保留各轮，关联旧证据、新候选或补证及关闭依据。 |
| D7 | 正式等级符合性声明，产品文档 | 按 WCAG §5.3 自愿，有声明才须满足内容约定 | 项目未约定提出声明，本轮限定两项准则，不适用 | 采用限定范围审查记录作为项目验收材料。 |
