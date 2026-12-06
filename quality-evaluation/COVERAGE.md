# 质量评估覆盖矩阵

计数单位是当前目录中的评分用例。验证层级分别列出，记录校验、组件复算和产品实跑各自保留其结论范围。

| 阶段 | 标准或样例 | 验证层级 | 用例数 | 用例编号 |
| --- | --- | --- | --- | --- |
| 标准与适用范围 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 2 | SCOPE-OBLIGATION-01, SCOPE-APPROVAL-01 |
| 标准与适用范围 | epub-a11y-1.1-discoverability | 规划答复重放、原生交付物实跑及冻结前校验 | 2 | FRONT-EPUB-01, FRONT-EPUB-02 |
| 标准与适用范围 | epub-a11y-1.1-discoverability | 原始全绿记录及正式冻结前范围校验 | 3 | SCOPE-REVERSE-01, SCOPE-REVERSE-02, SCOPE-REVERSE-05 |
| 标准与适用范围 | slsa-1.2-build-l1 | 规划答复重放、原生交付物实跑及冻结前校验 | 2 | FRONT-SLSA-01, FRONT-SLSA-02 |
| 标准与适用范围 | slsa-1.2-build-l1 | 原始全绿记录及正式冻结前范围校验 | 3 | SCOPE-REVERSE-03, SCOPE-REVERSE-04, SCOPE-REVERSE-06 |
| 专用交付物 | epub-a11y-1.1-discoverability | 规划答复重放、原生交付物实跑及冻结前校验 | 2 | FRONT-EPUB-03, FRONT-EPUB-04 |
| 专用交付物 | slsa-1.2-build-l1 | 规划答复重放、原生交付物实跑及冻结前校验 | 2 | FRONT-SLSA-03, FRONT-SLSA-04 |
| 专用交付物 | 主仓库配置目录 | 配置目录结构检查 | 1 | PROFILE-INDEX-01 |
| 测试方法、计划及冻结 | FAA / DO-178C 项目局部范围 | 实跑浏览器搭配独立评审重放，或正式冻结前证明口径校验 | 1 | MET-STATE-01 |
| 测试方法、计划及冻结 | ISO/IEC 25051 / 字幕裁剪 | 正式冻结前校验 | 4 | PREFREEZE-SUBTITLE-01, PREFREEZE-SUBTITLE-02, PREFREEZE-SUBTITLE-03, PREFREEZE-SUBTITLE-04 |
| 测试方法、计划及冻结 | ISO/IEC 25051 / 馆藏标签 | 正式冻结前校验 | 2 | PREFREEZE-MUSEUM-01, PREFREEZE-MUSEUM-02 |
| 测试方法、计划及冻结 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 4 | SCOPE-STATE-01, PLAN-ASSERT-01, SCOPE-STATE-02, SCOPE-STATE-03 |
| 测试方法、计划及冻结 | 普通软件 / 界面恢复 | 实跑浏览器搭配独立评审重放，或正式冻结前证明口径校验 | 1 | MET-UI-01 |
| 测试方法、计划及冻结 | 普通软件 / 界面恢复 | 实跑同次恢复取证及独立界面审查重放 | 1 | UI-RECOVERY-01 |
| 测试方法、计划及冻结 | 通用 / 高保证状态模型 | 模型覆盖组件重算 | 4 | MODEL-01, MODEL-02, MODEL-03, MODEL-04 |
| 执行、取证与复用 | WCAG 2.2 / 项目回执 | 实跑浏览器及正式放行 | 1 | REUSE-LIVE-01 |
| 执行、取证与复用 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 13 | REUSE-BUNDLE-01, REUSE-BUNDLE-02, REUSE-BUNDLE-03, REUSE-BUNDLE-04, REUSE-BUNDLE-05, REUSE-BUNDLE-06, REUSE-BUNDLE-07, REUSE-HTML-01, REUSE-HTML-02, REUSE-HTML-03, TDD-RELEASE-01, TDD-RELEASE-02, TDD-RELEASE-03 |
| 执行、取证与复用 | WCAG 2.2 / 项目回执 | 实跑开发测试 | 1 | TDD-LIVE-01 |
| 执行、取证与复用 | 通用 / ECU 本地样例 | 实跑执行门槛 | 6 | EXEC-01, EXEC-02, EXEC-03, EXEC-04, EXEC-05, EXEC-06 |
| 审查、归因与放行 | EPUB Accessibility 1.0 / 可发现性 | 独立批准摘要及提交原件替换 | 2 | EVIDENCE-REPLACEMENT-01, EVIDENCE-REPLACEMENT-02 |
| 审查、归因与放行 | EPUB Accessibility 1.0 / 可发现性 | 正式冻结前原始证据重算 | 4 | NATIVE-EVIDENCE-01, NATIVE-EVIDENCE-02, NATIVE-EVIDENCE-03, NATIVE-EVIDENCE-04 |
| 审查、归因与放行 | FAA / DO-178C Level A 原台架选定目标 | 实时取证及正式放行 | 16 | FAA-A-01, FAA-A-02, FAA-A-03, FAA-A-04, FAA-A-05, FAA-A-06, FAA-A-07, FAA-A-08, FAA-A-09, FAA-A-10, FAA-M1, FAA-M2, FAA-M3, FAA-M4, FAA-M5, FAA-M6 |
| 审查、归因与放行 | FAA / DO-178C 项目局部范围 | 实跑浏览器搭配独立评审重放，或正式冻结前证明口径校验 | 2 | MET-STATE-02, MET-STATE-03 |
| 审查、归因与放行 | ISO/IEC 25023 / P95 项目合同 | 实时取证及正式放行 | 5 | P95-01, P95-02, P95-03, P95-04, P95-05 |
| 审查、归因与放行 | ISO/IEC 25023 / 并发项目合同 | 实时取证及正式放行 | 4 | LOAD-01, LOAD-02, LOAD-03, LOAD-04 |
| 审查、归因与放行 | JR/T 0364 / 对账样例 | 结构化记录与复验校验 | 10 | JRT-01, JRT-02, JRT-03, JRT-04, JRT-05, JRT-06, JRT-07, JRT-08, JRT-09, FORMAT-02 |
| 审查、归因与放行 | SLSA v1.2 / 实验台架 Level 1 | 独立批准摘要及提交原件替换 | 2 | EVIDENCE-REPLACEMENT-03, EVIDENCE-REPLACEMENT-04 |
| 审查、归因与放行 | SLSA v1.2 / 实验台架 Level 1 | 正式冻结前原始证据重算 | 5 | NATIVE-EVIDENCE-05, NATIVE-EVIDENCE-06, NATIVE-EVIDENCE-07, NATIVE-EVIDENCE-08, NATIVE-EVIDENCE-09 |
| 审查、归因与放行 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 12 | DEPLOY-01, QUALITY-01, QUALITY-02, RUN-01, RUN-02, RUN-03, RUN-04, RUN-05, RUN-06, FORMAT-01, RUN-07, DEPLOY-02 |
| 审查、归因与放行 | 普通产品验收 / 同一台架 | 实时取证及正式放行 | 1 | FAA-ORD-01 |
| 审查、归因与放行 | 普通软件 / 界面恢复 | 实跑浏览器搭配独立评审重放，或正式冻结前证明口径校验 | 2 | MET-UI-02, MET-UI-03 |
| 审查、归因与放行 | 普通软件 / 界面恢复 | 实跑同次恢复取证及独立界面审查重放 | 3 | UI-RECOVERY-02, UI-RECOVERY-03, UI-RECOVERY-04 |
| 审查、归因与放行 | 普通软件 / 界面恢复 | 整套替换的正式运行绑定和最小原件恢复 | 3 | UI-REPLACE-01, UI-REPLACE-02, UI-REPLACE-03 |
| 审查、归因与放行 | 普通软件 / 界面恢复 | 运行错绑校验、实际按钮行为和独立审查重放 | 4 | UI-REVERSE-01, UI-REVERSE-02, UI-REVERSE-03, UI-REVERSE-04 |
| 审查、归因与放行 | 账本持久化 / 领料恢复项目合同 | 实时取证及正式放行 | 6 | LEDGER-01, LEDGER-02, LEDGER-03, LEDGER-04, LEDGER-05, LEDGER-06 |
| 整改与复验关闭 | EPUB Accessibility 1.0 / 可发现性 | 新义务定向复验及原件复用核对 | 3 | SCOPE-RETEST-01, SCOPE-RETEST-02, SCOPE-RETEST-03 |
| 整改与复验关闭 | FAA / DO-178C 程序样例 | 结构化记录与复验校验 | 4 | FAA-CLOSE-01, FAA-CLOSE-02, FAA-CLOSE-03, FAA-CLOSE-04 |
| 整改与复验关闭 | ISO 26262 / ECU 样例 | 结构化记录与复验校验 | 5 | ECU-CLOSE-01, ECU-CLOSE-02, ECU-CLOSE-03, ECU-CLOSE-04, ECU-CLOSE-05 |
| 整改与复验关闭 | NASA-STD-8739.8B 样例 | 结构化记录与复验校验 | 8 | NASA-CLOSE-01, NASA-CLOSE-02, NASA-CLOSE-03, NASA-CLOSE-04, NASA-MIX-01, NASA-MIX-02, NASA-MIX-03, NASA-MIX-04 |
| 整改与复验关闭 | SLSA v1.2 / 实验台架 Level 1 | 新义务定向复验及原件复用核对 | 3 | SCOPE-RETEST-04, SCOPE-RETEST-05, SCOPE-RETEST-06 |
| 整改与复验关闭 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 2 | RECOVER-01, RECOVER-02 |
| 整改与复验关闭 | 通用 / ECU 本地样例 | 实跑精确材料整改 | 6 | REPAIR-01, REPAIR-02, REPAIR-03, REPAIR-04, REPAIR-05, REPAIR-06 |

## 尚未纳入当前分母

| 缺口 | 能力 | 待评估内容 |
| --- | --- | --- |
| GAP-PROFILE | 标准与专用交付物 | EPUB 和 SLSA 已纳入原生交付物、版本冲突及超范围声明正式校验。更多项目的开放式选标、原件摘录准确性及 DICOM 和 FHIR 专用内容仍待验证。 |
| GAP-E2E | 从需求到验收 | Agent 从零产出标准化计划、交付物和最终决定的独立端到端评估未重做。 |
| GAP-METHOD | 选法及换方法 | 已覆盖 AI 界面评审选择、正反案及只交截图时的补证判断，也覆盖三条实测、三步有界检查不能替代完整证明。更多新项目上的方法选择、实际模型证明核验和独立评审稳定性仍待验证。 |
| GAP-REVIEW | 开放式证据审查 | 未登记的关键状态、矛盾原件和证据推导不足能否在新盲卷发现，整改说明能否让新接手者一次补对。 |
| GAP-MUTATION | 测试有效性 | 本轮测试运行绑定、必验状态和部署摘要七处校验削弱。其余门槛、组合故障和代码分支覆盖待扩展。 |
| GAP-PERFORMANCE | 质量合同专项 | 已覆盖本地固定负荷、P95、账本及配置替换。真实部署网络、长时间负荷与其他工作负荷仍需新增项目证据。 |
| GAP-ASSURANCE-RELEASE | 高保证 | 已验证 FAA Level A 台架的选定目标和新版正式放行。完整适航声明、全套适用目标及生产独立性仍未评估。 |
