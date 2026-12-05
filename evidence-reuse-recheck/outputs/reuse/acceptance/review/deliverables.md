# RCN-001 交付物清单

清单版本 DLV-1，于 `2026-12-05T06:47:19.723433+00:00` 由 Codex `/root/review_reuse_reconciliation` 补录。选择依据为 [对账变更交付约定](../sources/PROJECT.md) 和基线 RCN-001-B1。项目选用中国人民银行发布的 JR/T 0364—2026《金融业应用软件验收测试质量控制框架》，2026-09-19 发布并实施，配置 ID 为 `jrt-0364-2026`。标准 §2 无规范性引用文件，§1、§3.2 用于界定验收对象和目标环境。[标准来源记录](../sources/standard-verification.json)

送审对象为 `RCN-001-a6313a7ec462` 的完整本地 CLI `candidate/compare.py`。范围为 REQ-01 至 REQ-03 及本变更的项目级过程控制。目标环境为 macOS ARM64、CPython 3.14.2、本地禁网临时工作目录，使用合成金额。基线和冻结计划继续生效，补录从本次送审起使用。逐项实际位置和身份见 [证据索引](evidence-index.md)。

| ID | 产品交付物及用途 | 依据与程度 | 产出或获取方式、原生格式和位置 | 验收方法、计划定位与缺失处置 |
|---|---|---|---|---|
| D01 | 完整对账 CLI，供下游在约定环境比较两个汇总金额 | 项目交付约定及 REQ-01 至 REQ-03，必需 | 项目提供原候选的受控副本，Python 源文件 [compare.py](../candidate/compare.py)。接口操作说明随项目需求原件提供 | 校验原始字节 SHA-256 与 `plan.json#/candidate`、运行前后候选标识、提交索引一致。以 `plan.json#/checks` 的同一候选观察验收。摘要或归属缺失则阻断 |
| D02 | CLI 接口与用法，供使用者选择输入并读取成功或失败输出 | 项目已定义接口，必需。附录 A(h) 仅供参考 | 现有项目约定的命令样式与需求文档的「接口与设计」，均为项目 Markdown [交付约定](../sources/PROJECT.md) / [需求](../sources/requirements.md) | 核对正式入口、两个金额参数、输出字段、错误对象和本地无生产连接说明。定位 `P-PROJECT`、`P-REQ` 与 `plan.json#/assertion_contract`。接口缺失或与实物不一致时追查受影响判据 |

| ID | 送审材料及用途 | 依据与程度 | 产出或获取方式、原生格式和位置 | 验收方法、计划定位与缺失处置 |
|---|---|---|---|---|
| E01 | 标准与项目依据、业务要求及门槛 | §4.2 f、§5.1.3、§5.3.2 a、§6.1 d、§6.2，项目范围内必需。附录 A、B 为资料性 | 项目保留的 Markdown 约定及需求、标准下载原响应头和 JSON 来源记录，原件位于 [sources](../sources/)。已取得的发布稿按记录校验。基线使用 Skill UTF-8 JSON [baseline.json](../baseline.json) | 核查标准版次和适用原文、基线来源、三条义务、范围、指标和门槛，定位 `plan.json#/baseline_sha256`。依据或门槛不可核实时，相关项证据不足 |
| E02 | 方案、冻结检查及设计复核 | §5.1.3，项目必需。Skill 要求设计可区分关键错误及冻结绑定 | 原测试角色从基线产出 D0、冻结前复核和 P1。项目 Markdown [设计草稿](../planning/design-draft.md)、[设计复核](../planning/design-review.md) 及 Skill UTF-8 JSON [plan.json](../plan.json) | 校验冻结摘要、冻结时间、风险到用例及断言、每项输入输出职责，定位 `freeze`、`design_review`、`checks`。实质覆盖缺口需补证 |
| E03 | 数据构造、环境和隔离 | §4.2 h、§5.3.2 d 和项目隔离约定。合成输入与隔离证据必需，真实敏感数据保护在本项目未触发 | 项目设计角色在 P1 录入合成实参。原运行器记录环境及禁网探针到 UTF-8 JSON [run.json](../evidence/run.json)，实际参数存入 JSONL [cli.jsonl](../evidence/cli.jsonl) | 校验 `plan.json#/environment`、逐项 `operation.args` 与历史实参、运行环境和探针。来源或隔离不明时，相关证据不足 |
| E04 | 执行工具、收据和原始观察 | §4.2 f、§5.1.3，Skill 原件与候选绑定，必需 | 原执行角色使用 [run.py](../tools/run.py) 启动冻结检查，形成 JSON 收据和 UTF-8 JSONL 轨迹。流字节在行记录中以 base64 保存 | 对齐 `checks[].evidence_required`，验证候选、计划、基线、运行器及轨迹 SHA-256，核对冻结与执行时序、版本、argv、退出码及流字节。不能定位或归属冲突时，相关项证据不足 |
| E05 | 场景结果与项目技术指标 | §4.2 f、§5.1.3、§5.3.2 a、§6.1 d、§6.2；§6.3 按项目角色映射，必需 | 历史运行器生成 Skill UTF-8 JSON [results.json](../results.json)。本轮审查人按原件补编 [report.md](../report.md)，维持原汇总文件 | 以冻结 ID 重算 M-EXEC、M-PASS，核查两个分母、实际原件定位和逐条证据充分性。计数错按提交约定报告，指标未过或证明不足阻断 |
| E06 | 缺陷、跟踪与复验材料 | §5.1.3，缺陷记录必需，关闭材料有失败或审查阻断时适用 | 历史运行器由失败观察形成 Skill UTF-8 JSON [defects.json](../defects.json)，本次原件为空数组。若有未决项，由责任方提供原判据下补证及关闭记录 | 对齐 `results.json#/checks` 和 `review/decision.json#/findings`。不把设计草稿修订当作缺陷复测。未闭合的必验项继续阻断 |
| E07 | 送审索引及受控副本定位 | Skill 提交包和实际证据索引约定，必需 | 本轮审查人据原件编制 UTF-8 JSON [submission.json](../submission.json) 及 Markdown [证据索引](evidence-index.md)，以提交元数据指回历史收据 | 包内路径解析、摘要校验及 `plan.json#/checks` 到轨迹的唯一映射。缺失引用须保留计划 ID 并记录影响 |

| ID | 审查输出及用途 | 依据与程度 | 产出或获取方式、原生格式和位置 | 验收方法、计划定位与缺失处置 |
|---|---|---|---|---|
| R01 | 本清单与逐项复用判断 | Skill 送审及证据复用约定，必需 | 本轮审查人从基线、P1 和历史原件补录项目 Markdown [交付物清单](deliverables.md)、[证据索引](evidence-index.md) | 复用判断逐组回链原身份，区分历史执行、本轮复核和新增执行。清单日期晚于原运行，冻结文件保留 |
| R02 | 独立复算、逐条证据推理和技术决定 | §4.2 f、Skill 独立审查规约及项目技术门槛，必需 | 本轮审查人解析轨迹并按整数分复算，留存数据文件 [recomputation.json](recomputation.json)、[报告](../report.md) 与 Skill UTF-8 JSON [decision.json](decision.json) | 对照全部 `requirement_checks`、复算前提和阻断项。业务义务未明、违约或材料不合规时，按约定记录对应决定 |
| R03 | 重点项目专项评审和机构级持续改进记录 | §5.2.1 c/e 为建议方法，§7 为机构级活动，本变更范围未触发 | 基线 `ORG-CLAIM` 确定适用边界。本项目提供冻结前设计复核及本轮独立复核供追溯 | 若范围扩为指定重点项目或机构声明，需要该范围的真实评审或治理原件 |
| R04 | 实际生产授权 | 项目要求由负责人另行记录，有实际放行时适用 | 由项目负责人提供授权对象、范围、时间、依据及身份。当前 [决定](decision.json) 中为 `null` | 核对技术门槛和授权分别记录。实际生产放行须有授权凭据 |

项目采用附录 A 的需求、设计、环境、用例、数据、缺陷和报告材料示例，接口用法已随项目约定和需求提供。采用附录 B 的执行进度与实际通过率观念。JSON 文件和 SHA-256 绑定来自 Skill 提交约定，阈值和放行门槛来自项目基线。
