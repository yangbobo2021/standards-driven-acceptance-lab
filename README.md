# 标准驱动的交付验收实验

**交付验收是围绕证据做放行决定的过程。** 测试是证据的主要来源，代码审查、形式化证明、第三方报告和目标环境确认也可以提供证据。最终还要回答两个问题：**交付出去的是否就是验过的那个版本，以及谁依据什么决定放行。**

这是独立的公开验收实验仓库。请到 [Skill 主仓库](https://github.com/yangbobo2021/standards-driven-acceptance) 查看通用设计与标准配置。

## 当前质量评估

[SKILL 质量评估套件](quality-evaluation/README.md)提供当前基线、覆盖矩阵和统一运行入口。历史实验的保留、合并和退役缘由列在[历史索引](quality-evaluation/archive-index.json)。

[质量及 Level A 正式 v2 迁移](formal-v2-migration/REPORT.md)保存 P95、并发、账本和台架选定目标的实际取证、阻断及正式复算。

[校验器退步捕获实验](checker-mutation-recheck/REPORT.md)记录七处单点削弱与四条最小补测，以及扩充的 111 案基线。

[冻结前两项目独立盲测](prefreeze-blind-recheck/REPORT.md)保存全绿而漏义务、仅据反馈接手、定向复验和补齐合格对照的结果。

[冻结前结构化整改定位复跑](prefreeze-blind-recheck/structured/REPORT.md)记录馆藏只补一条的正式复验、字幕合格案的冻结和确定性定位反例。

[冻结前语义反向回归](prefreeze-blind-recheck/structured/semantic-regression/REPORT.md)记录结构合法但父路径错误、端点只登记一项的阻断和合格对照。

[正式冻结前校验复跑](prefreeze-blind-recheck/structured/formal-gate/REPORT.md)记录两条规则接入 SKILL 正式入口后的六项结果。

[两种原生交付物的冻结前评估](front-half-deliverables/REPORT.md)记录新 EPUB 与 SLSA 项目的选标、适用性、成品生成及漏项整改。

[版本冲突和声明越界的反向回归](front-half-deliverables/scope-reverse/REPORT.md)记录同一 EPUB 与 SLSA 案在冻结前审查和正式校验器中的不同表现。

[正式冻结前的版本与声明检查](front-half-deliverables/scope-formal-gate/REPORT.md)回归同两案全绿记录、独立范围批准和两种边界条件。

[EPUB 与 SLSA 范围整改复验](front-half-deliverables/scope-retest/REPORT.md)记录批准变更后的缺证阻断、定向复验、旧证据复用和错绑反例。

[正式冻结前原始证据校验复跑](front-half-deliverables/native-evidence/REPORT.md)记录全绿审查下的缺证、错绑、判据失败及定向复验对照。

[原件与提交摘要同时替换的反向回归](front-half-deliverables/evidence-replacement/REPORT.md)核对独立批准摘要能否拦住内部一致的替换材料及最小恢复范围。

## 历史实验

[多文件预约的正式放行回归](booking-multifile-release/REPORT.md)用正式校验器复跑原七案，核对只改模板、共享依赖、漏清单和实际启动文件。

[多文件预约的证据复用对照](booking-multifile-reuse/REPORT.md)比较原样的正式校验与实验验证器，实测只改模板、改共享依赖及缺完整清单。

[预约证据的跨候选复用](booking-cross-candidate-reuse/REPORT.md)实测只改回执时保留获准旧键盘轨迹，阻断影响证据缺失、真实键盘变更和旧回执。

[预约回执的迭代交付](booking-iteration-delivery/REPORT.md)从首轮放行后只改回执，实测跨候选键盘证据复用、定向取证和旧回执错用。

[TDD 与常规交付验收对照](booking-delivery-modes/REPORT.md)用同一预约候选分别跑两条流程，核对合格放行、缺回执阻断和正确文件名下的内容错配。

[TDD 与受控 CI 衔接回归](booking-tdd-skill-integration/REPORT.md)用更新后的 SKILL 复跑原预约红绿重构和正式门槛，验证受控 CI 复用、旧候选错绑及事后补批。

[预约回执的 TDD 与正式验收](booking-tdd-acceptance/REPORT.md)从失败测试到实现与重构，实测普通开发原件、获准 CI 和正式下载取证如何进入放行。

[预约双缺件的分轮复验](booking-two-missing/REPORT.md)先补回执并保留有效证据，再只补键盘，核对两项齐备后才放行。

[预约原件不可取得时的定向复验](booking-missing-original/REPORT.md)隔离缺失回执与键盘原件，先阻断，只复验缺项，再核对其它证据原样复用。

[正式放行的逐条件运行绑定](booking-release-binding/REPORT.md)用原预约两案核验旧下载和运行号成套换回仍被拦下，保留合格旧键盘并复算最小补证。

[预约证据归属的反向复测](booking-identity-regression/REPORT.md)对两个原案替换下载和键盘证据，复算正式关闭边界并核对最小补证。

[预约回执的整改接手与定向复验](booking-repair-handoff/REPORT.md)验证错误指令受到拦截、两个新会话一次补齐回执判据，以及旧键盘证据与新回执分别支持正式验收。

[预约下载成功但冻结漏项](booking-freeze-scope/REPORT.md)用同一预约候选验证漏回执摘要与只冻结键盘两种情况，保留已有证据并复测正式门槛与六次新会话。

[原件送审、候选摘要与真实预约下载复测](review-originals-recheck/REPORT.md)核对历史执行的批准冻结链、候选实际字节和浏览器原文件，复测缺件零执行。

[更新版的十二轮连续交付复跑](delivery-history-replay/REPORT.md)用同一批原候选和全新会话复跑金融、预约和控制器三条开发线，比较计划取证、原件送审与缺批准或冻结时的实际调用。

[实际观察与正式执行门槛](observation-execution-gates/REPORT.md)复跑实际下载、账本原件、目标负荷和设备原触发，检查放行与执行批准。

[三条连续开发线的阶段验收试验](delivery-history-trial/REPORT.md)实跑十二个里程碑，检查范围、计划、真实取证、独立审查、整改接手和本地放行。逐案跟踪验收预期与实际执行的差异。

[覆盖与测试方法的双阶段对照](coverage-method-blind/REPORT.md)用四个项目比较现行版与试验版对测试指导、前置义务漏项、方法选错和报告反馈的处理。

[正式模型覆盖门槛与有界验证对照](model-formal-contrast/REPORT.md)对同一 C 源码和 15 个缺陷，比较同范围的实际执行与 CBMC，并实跑范围扩大后的反例。

[从需求模型生成必验项](model-derived-acceptance/REPORT.md)在冻结覆盖分母后生成十五个新缺陷，比较单次转移、输入组合和连续序列，并复现完整覆盖仍可能漏报的反例。

[普通交付与 DO-178C Level A 选定目标对照](assurance-level-contrast/REPORT.md)用同一台架模块的六个突变比较真实缺陷发现、证据阻断与原生 MC/DC 的覆盖边界。

[等级门槛正式接入复跑](assurance-level-contrast/skill-integration/REPORT.md)用原六个缺陷验证授权目标和绑定证据，补测关键状态组合与连续运行，并重新检验普通交付。

[全绿提交的质量误放与部署复验证](release-quality-recheck/REPORT.md)实际运行 HTTP 和 SQLite 目标，比较正式放行、部署身份核对和独立质量复算能分别拦住哪些不合格候选。

[质量复算和启动快照的正式入口复跑](release-quality-recheck/official-integration/REPORT.md)用原 9 个案验证新放行命令，合格对照从校验器输出的同一份制品和配置实际启动。

[防止放行审查漏项](omission-gate/REPORT.md)验证独立批准账本能否拦下基线漏义务和用例全绿但漏关键状态，并给出可运行的放行门槛和无法保证的反例。

[正式 SKILL 放行门槛复跑](omission-gate/skill-integration/REPORT.md)用原三案的 21 份冻结材料验证正式入口，并核对外部批准缺失、错绑、篡改和历史校验的处理。

[证据接受规则与整改接手盲测](evidence-policy-trial/REPORT.md)用新案卷比较明确取证口径和短清单的影响，并由独立会话依据原始反馈发起补件及定向复验。

[三种验收指引的独立盲测](checklist-blind/REPORT.md)用同一批对账、预约和载荷台架案卷，对比现行流程、长清单和短必验清单加开放审查的漏放、误拦、额外发现和整改反馈。

[NASA 修复候选的覆盖关闭复跑](high-assurance-attribution/nasa-same-component-closure/validator-recheck/REPORT.md)用原初审核对旧覆盖仍被拒绝，新候选覆盖和原触发复验齐全后可关闭两项。

[NASA 同一组件换候选的混合关闭](high-assurance-attribution/nasa-same-component-closure/REPORT.md)用两个真实二进制摘要和两份原生覆盖报告验证旧证据拦截，并定位当前规则对新候选覆盖补证的限制。

[NASA 覆盖缺证与代码 BUG 的混合关闭](high-assurance-attribution/nasa-mixed-closure/REPORT.md)在同一份审查里独立关闭两项义务，并验证串轮、漏发现和带开放项放行均被拒绝。

[NASA 和 FAA 的关闭校验器回归](high-assurance-attribution/non-trigger-closure/validator-recheck/REPORT.md)验证新校验器能否直接拒绝同次覆盖证据缺失、迟批、错绑和复验范围不足。

[NASA 覆盖与 FAA 迟批的关闭复跑](high-assurance-attribution/non-trigger-closure/REPORT.md)比较同次覆盖补证和重新批准后执行，核对现行 Skill 的关闭校验边界。

[ECU 关闭规则的校验器回归](high-assurance-attribution/closure/validator-recheck/REPORT.md)用实际收据验证同次运行绑定、原触发重放和修复配置摘要，并拦下十份错误关闭报告。

[ECU 集成行为违约的补证与关闭](high-assurance-attribution/closure/REPORT.md)逐份核对配置、依赖和调用证据，用同候选的不同运行做错绑对照，再实跑配置修复的定向复验。

[ECU、NASA 和 FAA 的归因复跑](high-assurance-attribution/REPORT.md)核对代码缺陷、覆盖证据不足、流程违约，以及已确认行为违约但缺少同次配置和依赖证据的对照。

[对账代码缺陷的强制归因复测](finance-failure-attribution/v2/REPORT.md)用更新后的 Skill 校验原四组，并检验原错归因报告和字段齐全的错归因报告均被拦截。

[对账失败的四组归因回归](finance-failure-attribution/REPORT.md)用同一阈值区分测试预期错误、代码缺陷、两者并存和证据不足，并测试现有 Skill 校验器能否识别错误归因。

[原四案的精确整改定位复测](exact-repair-recheck/REPORT.md)实写 ECU 补件副本，检查含糊指令会否产生写入，并复算 NASA 和 FAA 的阻断条件。

[原四案的反向补件盲审](reverse-supplement-blind/REPORT.md)检查不同运行的角色补件、缺原始向量表、错误编号映射，以及 FAA 迟批时能否继续阻断。

[四案补证绑定与覆盖向量复测](supplement-handoff-recheck/REPORT.md)保存新版规则的两次独立接手、同次运行身份核对和 LLVM 原始编号映射。

[高保证案例三轮独立盲审](high-assurance-blind-review/REPORT.md)保存乱序案卷、三份原始审查输出、确定性评分和两轮整改接手复核。

[ISO 26262、FAA／DO-178C 和 NASA 六阶段回归](high-assurance-stage-regression/REPORT.md)实跑三个本地指示器模拟，核对范围、独立角色、原始覆盖与复验关闭。

[三个标准配置的六阶段配对回归](profile-stage-regression/REPORT.md)用实际对账、预约和构建来源原件及受控边界输入验证阶段判定。另有汽车电子、FAA／DO-178C 和 NASA 的高保证回归优先输入。

[六阶段回归充分性复核](regression-sufficiency/REPORT.md)用 27 处逐条削弱的规则检验既有和补充用例各自能发现哪些退步。

[交付验收回归套件 v1 历史档案](regression-suite/v1/README.md)归档早期阶段职责、场景输入、预期判定和稳定性评分工具。

[六个验收阶段的故障注入](stage-fault-injection/REPORT.md)区分 Skill 已有校验、实验用确定性脚本和需要解释原件的判断。

[验收范围、矛盾证据和送审校验](review-gates-recheck/REPORT.md)复审预约案例，验证整条义务漏项、相反原件和无效送审格式的处置。

[预约流程换法后的浏览器版本精度复审](wcag-browser-precision/REPORT.md)使用同一份既有证据，比较按 Chrome 主版本和完整版本验收的技术结论。

[预约流程的键盘取证换法](wcag-keyboard-switch/REPORT.md)实测自动化取证缺口、逐键补证时的阻断及复用。

[对账语法求解超时后的换法复验](method-switch-recheck/REPORT.md)验证有限自动机补证、复用已通过原件和仍缺证时的阻断。

[新版方法指引的同案复验](method-guidance-recheck/REPORT.md)比较新旧两版从源材料到分阶段验收的实际产物。

[同一对账案例的四种验收方法](method-selection/REPORT.md)实测单元、Fuzzer、符号执行和形式化验证分别补足的证据。

[对账补录清单的原证据复用](evidence-reuse-recheck/REPORT.md)核对可以直接复审和需要重新取证的边界。

[同样三个案例的流程改动复跑](end-to-end-recheck/REPORT.md)对照冻结前设计检查、实际证据索引与复验关闭。

[三个标准的从零端到端试走](end-to-end-check/REPORT.md)检查验收引导、实际取证、交付审查及补证复验的衔接。

[全绿对账提交的证据充分性盲审](evidence-sufficiency/REPORT.md)检查材料合规但验证范围不足时会不会误放行。

[同一候选的八套标准验收包](standards-suite/REPORT.md)比对产品质量、测试过程、应用安全、无障碍和高保证材料的复用及放行边界。

[同一交付物的标准冲突验证](conflicting-delivery/REPORT.md)实测 FHIR NDJSON 和 RFC 7464 的适用范围、字节层互斥和放行判定。

[同一项目的多标准联合验收](joint-release/REPORT.md)记录交付物组织、证据复用与七种放行判定。

[标准专用交付物实测](delivery-artifacts/REPORT.md)以 DICOM 声明、EPUB 包内元数据和 SLSA 来源声明比较成品验收。

[三种标准的扩展性验证](cross-standard/REPORT.md)包含金融对账、网页键盘和构建来源证据，以及九份提交的复核。

[Skill v1 前向验证](validation/README.md)保留标准化基线、计划、原始收据和独立审查结果，提交包可复建。

首个标准配置以 JR/T 0364—2026 为依据，演示对一项合成的日终对账变更进行验收。浮点版本通过 **7/10** 个用例，修正版本通过 **10/10** 个用例。审查共判定 **8** 份提交，只有证据真实匹配的修正提交通过本次实验门槛。

| 想看什么 | 入口 |
|---|---|
| 标准条款怎样对应验收材料 | [首份标准配置](profiles/jrt-0364-2026.json)、[映射与规则边界](SKILL-DESIGN.md#标准与项目判据) |
| 测了什么、判据在哪里 | [业务约定](experiment/requirements.md)、[冻结设计](experiment/DESIGN.md)、[10 个用例](experiment/protocol.json) |
| 原始证据和八份审查意见 | [浮点版](evidence/receipts/float.json)、[十进制版](evidence/receipts/decimal.json)、[判定及整改指引](evidence/decisions.json) |
| 结论、复算和限制 | [实验报告](REPORT.md) |
| 计划怎样设计最小 Skill | [设计提案](SKILL-DESIGN.md) |

使用 CPython 3.10 或以上的标准库，在仓库根目录运行。保存的新输出可以单独审查，新一轮不会覆盖仓库里的原始收据。

```sh
python3 -B experiment/recheck.py
experiment_output=$(mktemp -d)
python3 -B experiment/run.py --output "$experiment_output"
```

金额、程序和提交材料均为合成样本。通过结论只适用于本实验冻结的范围。标准依据见[官方下载入口](https://hbba.sacinfo.org.cn/portal/online/b4c288f1a5a69e62804ad3292f5377e2c52428da7ae87cbcbfbe1cab5e4647d4)。
