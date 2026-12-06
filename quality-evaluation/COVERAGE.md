# 质量评估覆盖矩阵

计数单位是当前目录中的评分用例。验证层级分别列出，记录校验、组件复算和产品实跑各自保留其结论范围。

| 阶段 | 标准或样例 | 验证层级 | 用例数 | 用例编号 |
| --- | --- | --- | --- | --- |
| 标准与适用范围 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 2 | SCOPE-OBLIGATION-01, SCOPE-APPROVAL-01 |
| 专用交付物 | 主仓库配置目录 | 配置目录结构检查 | 1 | PROFILE-INDEX-01 |
| 测试方法、计划及冻结 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 2 | SCOPE-STATE-01, PLAN-ASSERT-01 |
| 测试方法、计划及冻结 | 通用 / 高保证状态模型 | 模型覆盖组件重算 | 4 | MODEL-01, MODEL-02, MODEL-03, MODEL-04 |
| 执行、取证与复用 | WCAG 2.2 / 项目回执 | 实跑浏览器及正式放行 | 1 | REUSE-LIVE-01 |
| 执行、取证与复用 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 13 | REUSE-BUNDLE-01, REUSE-BUNDLE-02, REUSE-BUNDLE-03, REUSE-BUNDLE-04, REUSE-BUNDLE-05, REUSE-BUNDLE-06, REUSE-BUNDLE-07, REUSE-HTML-01, REUSE-HTML-02, REUSE-HTML-03, TDD-RELEASE-01, TDD-RELEASE-02, TDD-RELEASE-03 |
| 执行、取证与复用 | WCAG 2.2 / 项目回执 | 实跑开发测试 | 1 | TDD-LIVE-01 |
| 执行、取证与复用 | 通用 / ECU 本地样例 | 实跑执行门槛 | 6 | EXEC-01, EXEC-02, EXEC-03, EXEC-04, EXEC-05, EXEC-06 |
| 审查、归因与放行 | JR/T 0364 / 对账样例 | 结构化记录与复验校验 | 10 | JRT-01, JRT-02, JRT-03, JRT-04, JRT-05, JRT-06, JRT-07, JRT-08, JRT-09, FORMAT-02 |
| 审查、归因与放行 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 10 | DEPLOY-01, QUALITY-01, QUALITY-02, RUN-01, RUN-02, RUN-03, RUN-04, RUN-05, RUN-06, FORMAT-01 |
| 整改与复验关闭 | FAA / DO-178C 程序样例 | 结构化记录与复验校验 | 4 | FAA-CLOSE-01, FAA-CLOSE-02, FAA-CLOSE-03, FAA-CLOSE-04 |
| 整改与复验关闭 | ISO 26262 / ECU 样例 | 结构化记录与复验校验 | 5 | ECU-CLOSE-01, ECU-CLOSE-02, ECU-CLOSE-03, ECU-CLOSE-04, ECU-CLOSE-05 |
| 整改与复验关闭 | NASA-STD-8739.8B 样例 | 结构化记录与复验校验 | 8 | NASA-CLOSE-01, NASA-CLOSE-02, NASA-CLOSE-03, NASA-CLOSE-04, NASA-MIX-01, NASA-MIX-02, NASA-MIX-03, NASA-MIX-04 |
| 整改与复验关闭 | WCAG 2.2 / 项目回执 | 正式放行原件重放 | 2 | RECOVER-01, RECOVER-02 |
| 整改与复验关闭 | 通用 / ECU 本地样例 | 实跑精确材料整改 | 6 | REPAIR-01, REPAIR-02, REPAIR-03, REPAIR-04, REPAIR-05, REPAIR-06 |

## 尚未纳入当前分母

| 缺口 | 能力 | 待评估内容 |
| --- | --- | --- |
| GAP-PROFILE | 标准与专用交付物 | 首次选标准、版本适用性和条款映射，SLSA、DICOM、EPUB、FHIR 等的专用内容验收待用新项目材料评估。 |
| GAP-E2E | 从需求到验收 | Agent 从零产出标准化计划、交付物和最终决定的独立端到端评估未重做。 |
| GAP-METHOD | 选法及换方法 | 给定证据缺口时选择形式化证明、性能实测或人工观察，求解超时后的换法，以及发现漏计划义务待复测。 |
| GAP-REVIEW | 开放式证据审查 | 未登记的关键状态、矛盾原件和证据推导不足能否在新盲卷发现，整改说明能否让新接手者一次补对。 |
| GAP-MUTATION | 测试有效性 | 历史删减实验没有覆盖当前全部实现分支。当前基线给出代表案例覆盖，未重新测代码分支和规则变异杀伤率。 |
| GAP-PERFORMANCE | 质量合同专项 | P95、并发、账本持久化以及配置替换待迁移 v2 正式运行证据并复跑，当前放行质量验证以真实文件和键盘轨迹为主。 |
| GAP-ASSURANCE-RELEASE | 高保证 | FAA 等级及适用目标的新版完整正式放行与完整适航声明未重跑。现有 FAA、NASA、ECU 案例验证已整理的归因和关闭。 |
