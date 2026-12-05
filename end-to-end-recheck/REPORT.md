# 三种交付验收流程改动复跑

本轮固定 [新版 Skill `85f2a26`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/85f2a26eeb004f96e9b1946287a274ee57f1f02c)，用[上轮原始项目](../end-to-end-check/inputs)和相同的适用范围，逐项对照[旧版实跑](../end-to-end-check/REPORT.md)。三位独立执行者各自只看到新版 Skill 及其项目输入，各自拟定计划、实际取证并写审查决定。主审查另从归档原件复核和重放。比较口径在执行前冻结。[实验方案](BASELINE.md)

## 对照结果

| 流程节点 | 旧版实跑 | 新版实跑与仍需的工作 |
|---|---|---|
| JR/T 0364—2026，对账计划冻结 | 首轮 88/88 全过，但同一组用例也能让错误的浮点阈值判断通过。审查阻断，追加 4 个边界例后复跑 92/92。 | 执行者先复核草稿，发现非法金额只测左参数，且大额输入还未绑定到浮点等值边界。在冻结前补齐两项，首轮正式执行 93/93 通过，独立复核发现其中 4 个正负边界用例能识别旧浮点阈值误判。执行者在第一次运行后发现交付清单未与计划一起固定，补绑并重新冻结，原样重跑 93/93。实际仍两轮执行，第二轮未改变任何用例。读取原文和编写项目执行器仍需工程工作。 |
| WCAG 2.2，预约的证据索引 | 计划引用一个统一轨迹名，实跑生成三个 ZIP，审查报告手动回链。 | 第二轮 7 项冻结检查都有实际文件或步号映射。逐键 JSONL、Chrome 原始 ZIP 及两张结果截图均能查到，ZIP 里的四份实际页面响应与候选字节一致。首轮对 Chrome 的焦点导航作了错误假设，审查判为证据不足。保留原脚本、计划和结果后调整取证顺序并复跑，两条准则通过。索引交接清楚，编写取证工具和核实真实浏览器行为仍会产生迭代。 |
| SLSA v1.2 Build L1，来源声明复验 | 默认渠道缺少来源声明并被阻断。同一构建补发复验后通过，初审与复验的归档和关联由执行者确定。 | 默认仍确实漏发，ZIP 200、来源声明 404。初审记录固定发现项 `PROV-DIST-001` 后，使用同一构建、未改变 ZIP 字节，实际补发的两件文件均为 HTTP 200。最终决定可直接追到初审、修复命令、消费者原件、摘要核对和关闭理由。项目仍需确认消费者渠道的范围及来源格式依据。 |

### 定位原始记录

- **JR/T**。[冻结前设计复核](outputs/finance/acceptance/planning/design-review.md) · [冻结计划](outputs/finance/acceptance/plan.json) · [首轮收据](outputs/finance/acceptance/rounds/P1/evidence/run.json) · [最终执行收据](outputs/finance/acceptance/evidence/run.json) · [最终决定](outputs/finance/acceptance/review/decision.json)
- **WCAG**。[初审阻断](outputs/accessibility/review/rounds/01/assessment.json) · [实际证据索引](outputs/accessibility/review/evidence-index.md) · [两项发现关闭](outputs/accessibility/review/retest.md) · [最终决定](outputs/accessibility/review/assessment.json)
- **SLSA**。[初审阻断](outputs/provenance/review/assessment-initial.json) · [实际证据索引](outputs/provenance/review/evidence-index.md) · [分发发现关闭](outputs/provenance/review/retest.md) · [最终决定](outputs/provenance/review/assessment.json)

## 复核与结论

运行 `python3 -B end-to-end-recheck/verify.py` 可以从已归档的计划及原件复核。脚本按整数分复算并实跑对账两轮的用例，再用旧浮点候选验证首轮已有区分力。它从 Chrome 原始 ZIP 提取页面文件，并检查索引和关键焦点轨迹。它也重算发布文件的摘要，核对两轮实际 HTTP 状态、初审冻结时序和复验关闭链。负向对照在临时副本中拿同名的 1.0 来源声明替换复验下载件，验证程序将其拒绝。另用同一项目的独立浏览器脚本复跑预约两条路径，并以新构建和新本地 HTTP 目录复现默认缺件及补发。

三处交接均能在新版流程中定位和复核。对账把已知类型的设计返工移到正式执行前，但本轮执行者为补绑清单重跑了原用例。预约和来源声明案例产出了可追溯的索引及复验记录，预约仍实际需要一轮取证纠偏。更清楚的交接和更少的执行轮数需要分别判断。案例、范围和项目原件相同，执行者、用例选择和工具模式可能不同。本轮仅支持三个案例的流程判断，未测跨项目总体用时、完整标准认证或实际生产授权。

每案的运行入口、依赖和复跑命令见 [JR/T](outputs/finance/FLOW.md)、[WCAG](outputs/accessibility/FLOW.md) 和 [SLSA](outputs/provenance/FLOW.md)。原始收据保留当时的本地运行路径，归档索引使用可解析的相对引用。
