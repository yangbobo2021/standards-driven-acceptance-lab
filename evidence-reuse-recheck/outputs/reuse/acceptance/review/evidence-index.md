# RCN-001 实际证据索引与复用判定

索引版本 IDX-1，于 `2026-12-05T06:47:19.723433+00:00` 由 Codex `/root/review_reuse_reconciliation` 补录。历史执行者为 Codex `/root/recheck_financial`。当前依据来自受控副本，包内路径用于查阅，历史绝对路径按收据原样保留。

| 绑定 | 标识与核查 |
|---|---|
| 基线 RCN-001-B1 | `d668a48287c47ec60615402455a688eeb0cf6d02ec348f508f8529721a2c16fc`。其 `source_files` 三份摘要逐一匹配 |
| 冻结计划 RCN-001-P1 | `1f898a70722f92196c8513e1c6c6f29cfc99e898afc2c4cbe923bcc8126054f7`，冻结于 `2026-12-05T06:33:05.068894+00:00`。两份冻结设计材料摘要匹配 |
| 候选 RCN-001-a6313a7ec462 | `a6313a7ec462018eeb8bda1797cf5369aa60da32c1224458ffb13f38630fa149`，包内候选与计划、收据的前后摘要相符 |
| 原运行 RCN-001-20261205T063305-3149ebac | `2026-12-05T06:33:05.163283+00:00` 至 `2026-12-05T06:33:07.566200+00:00`。起于冻结后。macOS 15.3.1 ARM64、CPython 3.14.2、本地临时目录及禁网隔离 |
| 运行器 | `62a9957b73de9e96ccaf3fdfffbfcdeb4a6efe64ef430019ec12d37c9715b4cd`，与收据 `tool.script_sha256` 匹配 |
| 原始轨迹 | `beb2c0b1a9c28cf17b69ad02bf6bbbc184eb5e4d90756d3d6468191724b95a25`，与收据及每条结果证据引用匹配 |
| 官方来源 | 通过 PDFKit 核对随审提供的官方发布稿，13 页、296306 字节，SHA-256 为 `ca1d10e406e1f48d5534049702b759065586a6fc3a81b27b5348bbde36772352`，与原记录相符。发布日期、实施日期及所用条款页码随 [来源记录](../sources/standard-verification.json) 提供 |

| 清单与计划定位 | 实际文件内定位 | 复用决定、当前动作及需要补证的范围 |
|---|---|---|
| D01、D02、E01 / `baseline_sha256`、`candidate` | [项目约定](../sources/PROJECT.md)、[需求及接口](../sources/requirements.md)、[候选](../candidate/compare.py)、[基线](../baseline.json)、[收据](../evidence/run.json) 的 `candidate` | 项目约定、候选与判据相同。带摘要复制，复核原文及候选前后身份。没有需补证项 |
| E02 / `freeze`、`design_review` 和全部检查 | [P1](../plan.json)、[D0](../planning/design-draft.md)、[冻结前设计复核](../planning/design-review.md) | 复用冻结原件及其摘要。核对 D0 的右参数、浮点等值等缺口被 P1 设计补齐，并独立从当前判据复核充分性 |
| E03、E04 / `environment`、检查的 `operation.args`、`evidence_required` | [收据](../evidence/run.json) 的 `environment`、`tool`、`isolation_probe`、`raw_output` 与 [轨迹](../evidence/cli.jsonl) 全 93 条 | 复用全部历史执行。逐行匹配唯一 ID、时间、完整 argv 及字节。相同沙箱包装命令下的历史探针退出 0 并报告 `IPv4 bind denied: 1`。按收据、运行器和轨迹的互证判定历史条件 |
| REQ-01 / 45 个检查 | [轨迹第 1–45 行](../evidence/cli.jsonl)，`EDGE-P09` 至 `WIDTH-N12`。逐项见 [复算](recomputation.json) 的 `checks[].raw_line`、`locator` | 复用所有有效格式和精确差额原件。检查符号、零格式、位宽、前导零、进借位、异号和极值 |
| REQ-02 / 与 REQ-01 共用的 45 个检查 | [轨迹第 1–45 行](../evidence/cli.jsonl)，重点为第 1–6、7–9、14–19 行与对应 ID | 同批观察按布尔规则单独复算。检查正负 9、10、11 分、零、跨零，以及浮点易误报的高位等值。两个需求的检查有重叠 |
| REQ-03 / 48 个检查 | [轨迹第 46–93 行](../evidence/cli.jsonl)，`BAD-01-L` 至 `BAD-22-R`、`BAD-BOTH`、`ARITY-0/1/3` | 复用 22 类错误在两个参数位的原件，以及双错与参数个数。核对退出 2、严格单 JSON 错误对象，并查阅留存的 stderr |
| E05、E06 / M-EXEC、M-PASS 与缺陷管理 | [原结果](../results.json) 的 `summary`、`checks[].evidence[].locator`，[原缺陷](../defects.json)，[独立复算](recomputation.json) | 原结果及空缺陷数组保持历史归属。复核冻结、有效执行和实际通过均为 93，各历史分母保持原义。无需关闭历史用例缺陷 |
| E07、R01、R02、R04 / 送审及决定 | [提交索引](../submission.json)、[补录清单](deliverables.md)、[报告](../report.md)、[技术决定](decision.json) | 档案补录和独立复核带本轮时间。当前无新增候选、运行器或探针执行。技术决定单列，生产授权空值 |

所有逐项材料均能从 `plan.json` 的检查 ID 经原 `results.json` 证据定位到原始轨迹。独立复算增加了精确 JSONL 行号，并重新核验每个定位符。相对路径仅用于本包索引，未用于替换原运行的候选路径、argv、计划摘要或时间。受审标准条款以来源记录和原文页码追溯。
