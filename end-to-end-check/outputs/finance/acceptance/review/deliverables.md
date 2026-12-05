# RCN-001 交付物清单

项目依据 `evidence/source/PROJECT.md`，选定 JR/T 0364—2026，配置 `jrt-0364-2026`。本轮适用于 RCN-001 对账 CLI 和 REQ-01 至 REQ-03，在本地受控工作目录使用合成参数。候选原件为项目提供的 `compare.py`，版本由 SHA-256 标识，实际摘要见 `plan.json`。活动按此次变更级验收开展。

| 材料及用途 | 依据及程度 | 产生或获取方式 | 原生格式和提交位置 | 验收方法及实际引用 |
|---|---|---|---|---|
| 下游交付对象，RCN-001 CLI | 项目必需 | 项目提供 `compare.py`，执行者原样建立受控副本 | UTF-8 Python，`evidence/source/compare.py` | 与实际运行副本均按 SHA-256 核对，见 `submission.json#candidate` 和每项收据 |
| 项目需求和边界原件 | 项目及 §5.1.3，必需 | 原样复制 `PROJECT.md` 和 `requirements.md`。后者含 CLI 界面、设计与风险 | Markdown，`evidence/source/` | 核对文件字节摘要、项目明示范围及 REQ-01 至 REQ-03 |
| 原文定位记录及验收基线 | §4.2 f、§5.1.3、§5.3.2 a、§6；必需 | 查阅官方 PDF，再从项目原件落实条款适用性、业务判据、计量口径 | `evidence/standard-source.json`、`baseline.json`，UTF-8 JSON；基线字段由 Skill 定义 | 查标准版本和条款引用，核对项目门槛，以及独立重算统计所需的数据口径 |
| 验证方案、用例、用例评审 | §5.1.3，必需 | 实验执行者由金额语法、差额域、阈值和风险设计用例，冻结前重查覆盖与断言 | `plan.json`、`evidence/pre-execution-review.json`，UTF-8 JSON | 核对范围映射、环境、角色、输入、断言、候选、冻结时间和冻结摘要 |
| 运行证据和环境 | §4.2 f/h、§5.1.3、§5.3.2 d，必需 | 使用 Python 3 标准库运行本地 CLI，每次新建本地工作目录，保存实际收据、stdout 和 stderr | 原始字节及 UTF-8 JSON 收据，`evidence/run-local-v2/<check-id>/` | 重放脚本见 `evidence/tools/run_plan.py`；审查依据原始观察、参数、摘要、定位符及实际环境 |
| 送审索引、结果及缺陷 | §5.1.3、§6、Skill v1，必需 | 执行者从收据汇总，同时提交失败或缺陷状态 | `submission.json`、`results.json`、`defects.json`，UTF-8 JSON | 用冻结计划、原始观察复算状态和计数；无缺陷时核对空数组 |
| 验收审查决定 | Skill v1，必需 | 审查阶段单独读取原始提交，核对格式、证据与覆盖，记录技术门槛 | `review/decision.json`，UTF-8 JSON | 逐项审查证据推理与缺口，记录结论和审查者身份。实际授权依项目另行填写 |
| 专项评审与机构过程改进 | §5.2.1 c、§7，有条件适用 | 项目合成单变更无重点项目专项或机构级符合性声明 | 适用性见 `baseline.json#process_controls` | 可复核单轮项目的用例及完成审查 |

附录 A 作为活动和原件映射的资料参考。附录 B 作为测试完成进度及实际通过率的资料参考。项目原件规定业务阈值和技术门槛。
