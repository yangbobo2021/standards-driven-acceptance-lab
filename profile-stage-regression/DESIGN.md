# 标准配置 × 阶段 × 判定差异

锁定 Skill `51b440ede3d7c5733731b1e588a02309fe325f15`。分别使用原金融本地 CLI、两页预约及本地来源声明发布项目。每个项目只绑定一份配置，每份配置走六个验收环节。实验测试限定为项目内所述承诺。

| 配置 | 项目原件 | 本次实际取证 |
|---|---|---|
| JR/T 0364—2026 | [项目约定](../end-to-end-check/inputs/finance/PROJECT.md)、[业务判据](../end-to-end-check/inputs/finance/requirements.md)、[原冻结计划](../end-to-end-recheck/outputs/finance/acceptance/plan.json) | 复跑原 93 项；用同一阈值输入比较当前候选和原浮点候选。 |
| WCAG 2.2 键盘 | [项目约定](../end-to-end-check/inputs/accessibility/PROJECT.md)、[既有运行工具](../end-to-end-recheck/outputs/accessibility/tools/run-keyboard.cjs) | 用实际本地 Chrome 跑有备注与无备注；单独运行不显示确认结果的受控对照。 |
| SLSA v1.2 Build L1 | [项目约定](../end-to-end-check/inputs/provenance/PROJECT.md)、[既有运行工具](../end-to-end-recheck/outputs/provenance/tools/run.py) | 正常构建；在本机消费者渠道查看默认发布与补发；分别留实际 HTTP 响应、产物和声明。 |

每组冻结一个判据，以充分且满足的输入为基线。配对只改变一个判断事实。一类使用有依据、与对照候选或同阶段义务绑定的相反观察，另一类使该观察不可用，保留应补范围。阶段 1–4 的通过仅表示该阶段满足；阶段 5–6 的通过用于技术门槛。材料错误与违约按实际生效的项目约束分别归类。矩阵的 fail 表示已证实违反本组所用判据，包括已知不合格的范围、计划和记录，不能一概解释为产品功能违约。

脚本执行结构、原件与身份比对、HTTP 回应、覆盖单位匹配和结果断言。用独立冻结的 [预期](expected.json) 评分，按 [结构化输入](matrix.json) 输出判定。每条阻断输出包含期望与实际、来源、字段、修正动作，阶段 5–6 生成正式审查记录并验证字段、绑定引用和放行资格。另检查三组各自的阶段产物和最终合格记录。结论比较采用固定输入的两次正序和一次逆序。复算对照共享同一次取证，不把相同证据的重放当作多次产品独立验证。

用例中来自真实执行的值与受控变更的计划条目或假设值按来源分别标明。运行时记录的不达标、证据不足和取证工具断言各自核对。没有项目生产授权。更高保证范围以独立项目的适用标准和实际认可的证据为准。
