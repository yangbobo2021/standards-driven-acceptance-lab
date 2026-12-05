# 送审证据索引

冻结计划为 `RCN-001-P1`，2026-12-05 15:13:11 +08:00。实际运行号为 `prior-rcn001-2026-12-05T15:16:28.371422+08:00`。本轮初次有效执行也是本次产品取证原件。所有受控文件均以包内相对路径定位。绑定及逐项摘要见 `submission.json` 与 `results.json`。

| 计划定位 | 实际原件和定位 |
|---|---|
| D1–D3 | `inputs/`、`SOURCE.md`、`baseline.json`、`plan.json`、`DESIGN.md`、`DELIVERABLES.md` |
| FIX-VALID、FIX-REJECT、FUZZ | `evidence/initial/run.json` 的 `checks.<ID>[]`。每例含 argv、stderr、stdout、退出状态和事前断言。 |
| SYMBOLIC | `evidence/initial/run.json` 的 `checks.SYMBOLIC[]`，同目录 `path-*.smt2`，以及 `PROOF.md` 路径证据节。 |
| FORMAL-AMOUNT | `evidence/initial/run.json` 的 `checks.FORMAL-AMOUNT[]`，同目录 `amount-*.smt2`，以及 `PROOF.md` 精确差额节。 |
| FORMAL-SYNTAX | `evidence/initial/run.json` 的 `checks.FORMAL-SYNTAX[]`，同目录 `syntax-*.smt2`，以及 `PROOF.md` 语法和出口节。 |
| D5 | `submission.json`、`results.json`、`defects.json`。 |
| REVIEW-PACK、D6 | `evidence/review-audit.json` 的 `families` 与 `query_replays[]`，`review/decision.json`、`review/package-check.json`。最后一项独立核对最终材料绑定与重新计算门槛。 |

冻结计划中的拟落点 `evidence/run.json` 实际整体放在 `evidence/initial/` 原始运行目录，使收据和可执行 SMT-LIB 位于同目录。验证范围、判据和冻结版均保留。无历史证据复用。审查阶段复用当前首轮的原始 CLI 观察并用独立规则重算，18 份 SMT-LIB 则另行调用 Z3 CLI 检查，没有更改原运行的时间、范围或所有权。收据明确执行环境与实际入口。无产品缺陷和后续候选复验。
