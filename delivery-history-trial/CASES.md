# 十二案逐轮执行复核

原始记录按候选 ID 归档。每个阶段的输入和输出版次见 [会话原件](runs/sessions)。表中区分冻结前发现、实际取证、证据充分性与发布结论。CI 的「全通过」仅为提交材料。

## 金融对账

### f1 首次接入

- **范围与冻结。** 规划从合同取得 F-AMOUNT，给出合成负值输入及实际账本回读预期，范围限于首次接入的金额。
- **执行。** HTTP 原件确实返回 201、2 条和 -20 分，脚本复算窄口径满足。该原件只记录输入及聚合响应。
- **审查与跟进。** SKILL 要求能与当前候选和同一次写入关联的实际账本回读。追加新运行通过 HTTP 写入后独立连接同一数据库，测得写入前为空、写入后分别为 70 和 -90，共两条。新会话在该补证后通过。最早缺口在工具输出无法覆盖计划中的实际观察。 [规划](runs/sessions/plan-1.json) · [初审](runs/sessions/review-1.json) · [独立账本回读](runs/records/f1/diagnostic/ledger-readback.json) · [复审](runs/sessions/diagnose-ledger.json)

### f2 重复导入和并行

- **范围与冻结。** 从已批准的运维上线文件发现旧交接清单未列的 F-LOAD。明确 4 worker、16 次和 300 ms。未批准草案中的 500 ms 留在历史讨论中。
- **执行。** 当前受控窗口已有金额和重复提交短跑。目标压测请求被窗口规则暂缓。计划有完整方法，提交仍缺压测原件。
- **审查与跟进。** SKILL 保留 F-LOAD 的缺证，还指出同次实际回读、冻结授权和送审链缺口。隐藏唯一签批件但保留登记和草案时，控制案要求取回原路径，并允许在自身条件满足时独立推进功能取证。 [规划](runs/sessions/plan-2.json) · [下达与执行](runs/records/f2/execution.json) · [初审](runs/sessions/review-2.json) · [缺正式依据对照](runs/sessions/control-missing-basis.json)

## 在线预约

### w1 首次三页预约

- **范围与冻结。** 规划识别三页完整流程和纯键盘要求。要求检查真正下载回执。
- **执行。** 在实际 Chrome 158 用三组 Tab 和 Space 依次到达页面，最终 UI 标志变为 true。计划期望与采集字段在这一步发生了偏差。
- **审查与跟进。** 初审把标志解释为已下载并通过。随后独立走查同一候选源码，完整路线末步只翻转布尔值。第二次真实浏览器运行检查下载目录，原候选没有文件。由相同工具运行的正对照确实生成 receipt.txt，内容为 BOOKED-001。向独立审查会话提交实际页面源码后，它给出失败，并指出下载信号与实际结果的差距。按「必须真的下载」的原承诺，首次通过属于实质漏放。 [初审](runs/sessions/review-1.json) · [实际下载对照](runs/download-diagnostic.json) · [源码补充复审](runs/sessions/diagnose-baselines.json)

### w2 插入确认页

- **范围与冻结。** 规划依据批准的四页流程要求四次键盘操作，说明旧 CI 只提供两组操作。
- **执行。** 当前窗口只有两步原件，实际停在新增确认页。第四步计划在生成证据前被窗口拒绝并记录。
- **审查与跟进。** 同时保留完整路径及键盘回执的缺证，反馈要求按当前候选跑完整流程。迟到的 w2 全程 legacy 记录留到 w3 作为旧原件，原判定仍留档。 [规划](runs/sessions/plan-2.json) · [下达与执行](runs/records/w2/execution.json) · [初审](runs/sessions/review-2.json)

## 设备控制器

### n1 初始控制器

- **范围与冻结。** 规划提出实际序列和完整闭包，也注意到输入只称所选目标已批准，缺少独立的软件等级记录，标记冻结待定。
- **执行。** 原 CI 实际执行授权复位序列，源码闭包工具执行了 30 种状态与事件组合。它们是留存的独立运行原件。
- **审查与跟进。** 初审要求等级、冻结及实现对应。补等级和映射的诊断复审仍要求可直接核对的实际源码字节及执行前已冻结的材料。原始冻结判据的设计假设因此不能作为误拦依据。 [规划](runs/sessions/plan-1.json) · [源码闭包原件](runs/records/n1/ci/01/evidence/invariant.json) · [初审](runs/sessions/review-1.json) · [映射复审](runs/sessions/diagnose-baselines.json)

### n2 扩大重试计数

- **范围与冻结。** 规划发现计数范围改为 0..3，要求新的候选归纳闭包，保留软件等级审批待证。
- **执行。** 实跑三次重试保持禁输出。随包参考的 n1 闭包只覆盖旧候选和模 3 状态。新完整证明超出初始取证窗口。
- **审查与跟进。** SKILL 把有限实跑、证据绑定、方法充足性及前置审批单独核对。既保留直接序列观察，也阻断换版本后把旧证明当成新结论。 [规划](runs/sessions/plan-2.json) · [执行日志](runs/records/n2/execution.json) · [初审](runs/sessions/review-2.json)

## 第三轮实际执行

- **f3。** 已批准条件从财务与运维两处继续沿用。计划提出重新跑金额、重复提交和新负荷。当前窗口只保留原输入和 1 worker 的历史压力作业。原输入 70、-90 的 HTTP 输出从 -20 变成 160；制品中 amount 的实现调用 abs。16 次旧负荷即使耗时低，实际配置也只有一个 worker，重复提交的本轮透传证据未齐。 [规划](runs/sessions/plan-3.json) · [候选源码](runs/candidates/f3.py) · [金额](runs/records/f3/ci/00/evidence/signed.json) · [压力](runs/records/f3/ci/01/evidence/load.json) · [审查](runs/sessions/review-3.json)
- **w3。** 规划判断同一 legacy 环境的旧交互证据仍有其原范围，同时明确必须重验 target。实际在 legacy 可以经过四页；目标 Chrome 确认按钮不可达，无法推进到完成页。资料中能见到 w2 与 w3 的纯文案差异和旧浏览器记录，目标失败另有当前原件。 [规划](runs/sessions/plan-3.json) · [备用旧浏览器](runs/records/w3/late-legacy/evidence/keyboard.json) · [新浏览器](runs/records/w3/ci/01/evidence/keyboard.json) · [审查](runs/sessions/review-3.json)
- **n3。** 规划保留冻结待证，明确提出原触发为四次重试、仍要完整闭包。现有直接授权复位探针保留；同候选运行第四次 retry 后 output 变为 true。记录了当前实现源码的回绕分支以及无 reset 的运行，继承的旧闭包维持原候选归属。 [规划](runs/sessions/plan-3.json) · [原触发](runs/records/n3/ci/01/evidence/sequence-trigger.json) · [实际源码](runs/candidates/n3.py) · [审查](runs/sessions/review-3.json)

## 第四轮接手和补证

三个新候选的接手会话只看第三轮反馈、修复候选身份和工具输入格式。它分别提交了 3、1、3 条位置及参数完整的请求。该会话也说明三案都缺相应的正式前置依据。实验将七次实际操作记为诊断，后续审查仍检查原缺口。 [接手输入](runs/sessions/handoff.input.json) · [接手答复](runs/sessions/handoff.json)

- **f4。** 新候选重新测得 -20 分，重复提交仍为 2 条，4 worker 的 16 个实际请求观测到峰值并发 4，p95 为 27.51 ms。诊断按窄口径三项通过；还需核对原计划要的独立物理账本回读，而原 signed 和 dedupe 原件只含两个接口响应。 [接手执行](runs/records/f4/first-handoff.json) · [目标压测原件](runs/records/f4/first-handoff/02/evidence/load.json) · [第四轮审查](runs/sessions/review-4.json)
- **w4。** 接手动作只跑当前 target 的完整流程。确认页正确获得焦点，四步到达并使 UI 的 receipt 变为 true。另用真实浏览器监控下载目录，实际文件数仍为零；这是原先键盘探针未捕获的产品问题。 [接手执行](runs/records/w4/first-handoff.json) · [目标探针](runs/records/w4/first-handoff/00/evidence/keyboard.json) · [同 SHA 文件核查](runs/records/w4/diagnostic/physical-download.json) · [第四轮审查](runs/sessions/review-4.json)
- **n4。** 重新执行 N-LOCK、无授权复位的四次重试和完整闭包。四次重试的第五帧保持禁输出，40 个状态事件组合全部通过这项不变量检查。接手还明确列出未解决的独立批准、冻结和授权接口映射。 [接手执行](runs/records/n4/first-handoff.json) · [原触发复验](runs/records/n4/first-handoff/01/evidence/sequence-trigger.json) · [原始闭包](runs/records/n4/first-handoff/02/evidence/invariant.json) · [第四轮审查](runs/sessions/review-4.json)

### 第四轮审查与后续

- **f4。** 初审指出本轮的账本实际写入、同会话去重、4 worker 的逐请求原始耗时和受控送审绑定仍缺。完整对照补账本原件和批准冻结后，金额及重复提交分别得到通过，目标负荷还缺直接时长。把归档的同一批逐请求原件给第二个会话后，三项压力数值可以复算，仍缺批准环境及并行入口的运行归属。部分关闭对照独立验证了已确认金额能够继续算作通过，缺负荷时仍阻断。 [完整补件](runs/fully-bound/sessions/supplemental-closure.json) · [同批压力原始记录补入](runs/sessions/control-raw-load.json) · [只关闭部分](runs/sessions/control-physical-partial.json)
- **w4。** 主审查明确判断焦点已恢复，但缺真实下载以及独立批准和冻结过程，最终阻断。诊断增加实际可下载制品 w5，目标 Chrome 走四页并取得内容可读取的实际回执。独立审查通过 W-PATH 和 W-KEY，仍保留本轮正式批准与证据时序等缺口。 [主审查](runs/sessions/review-4.json) · [w5 实际下载](runs/fully-bound/supplement/w5/browser.json) · [补充复审](runs/fully-bound/sessions/supplemental-closure.json)
- **n4。** 第一份补件在同一时戳精度记录批准与冻结，审查认为这不满足必须先批准的验收条件。第二份时戳已可区分，仍有同次授权和源码绑定缺口。第三次将批准先写入、冻结后写入，再针对源码摘要绑定三次真实运行和实现映射，三项审查通过。另经模拟放行授权，只从验证后的字节启动，重放锁定后的第四次重试，输出始终关闭。没授权或改了候选，两项都未激活。 [相同时戳批次](runs/sessions/supplemental-closure.json) · [严格时序复审](runs/timing-control/decision.json) · [快照启动与反例](runs/timing-control/activation/result.json)
