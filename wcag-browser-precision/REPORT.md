# 同一份预约证据在两种版本要求下的验收结果

同一份预约流程证据，要求 Chrome 主版本 **158** 时，两项键盘准则均通过。要求四段完整版本 **158.0.8127.108** 时，两项均证据不足，阻断技术放行。本轮只复审已有证据，浏览器重新执行次数为 **0**。两种版本精度均为实验项目判据，WCAG 2.2 的 2.1.1 和 2.1.2 分别规范键盘操作和键盘焦点退出。 [冻结方案](DESIGN.md) · [冻结输入](protocol.json) · [机器复核结果](results.json) · [WCAG 条文](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#keyboard)

| 冻结条件 | 自动化运行 | 逐键会话 | 技术决定 |
|---|---|---|---|
| Chrome 158，允许该主版本内的构建差异 | 工具版本收据满足 | 连接器识别本地 Chrome，两条候选请求均核实到 158 | `pass` / `eligible` |
| Chrome 158.0.8127.108，四段均须一致 | 工具版本收据满足 | 完整版本未证实，无法核实本会话满足精度门槛 | `insufficient_evidence` / `blocked` |

## 证据和阻断位置

- **候选和范围一致。** 核对两页响应的候选内容摘要和无查询参数条件。从同一份原件复核 13 条自动化按键观察、7 条逐键观察，其中自动化的入口链接进退和有备注完整分支在两组中均可复用。无备注自动化到达备注框并见到焦点离开，随后因工具断言停止在确认前。保留已观察片段及断言异常。 [自动化收据](../wcag-keyboard-switch/outputs/automatic/receipt.json) · [自动化事件](../wcag-keyboard-switch/outputs/automatic/events.ndjson)
- **逐键补齐了行为观察。** M01–M04 从入口抵达空备注的确认按钮。M05 用空格激活，看到 `Reservation confirmed` 且备注仍为空。M06 再用 Shift+Tab 离开确认按钮。M02 同一记录中的早读 URL 与操作后的可访问性树有时间差，后者和实际确认页响应及 M03 地址一致。 [逐键前段](../wcag-keyboard-switch/outputs/manual-partial.json) · [逐键接续](../wcag-keyboard-switch/outputs/manual-continuation.json) · [服务端响应](../wcag-keyboard-switch/outputs/responses.ndjson)
- **完整版本条件缺同会话身份。** 服务端记录中的 `Chrome/158.0.0.0` 是缩减后的请求版本。逐键记录也说明只核实到主版本。Playwright 收据的 `158.0.8127.108` 绑定自动化运行，换法计划里的同一数字是目标值。两份记录均无法证明接续的逐键会话实际使用该版本。无备注分支的确认和焦点退出在完整版本条件下仍待证。 [逐键浏览器身份](../wcag-keyboard-switch/outputs/manual-continuation.json) · [原换法计划](../wcag-keyboard-switch/outputs/plan-switch.json)

完整版本方案可补交一份可信的原会话版本记录，证明逐键取证的浏览器确为 `158.0.8127.108`。若原会话身份无法补证，只需在该版本下重取受影响的无备注分支，并同步保存会话、候选和完整版本关联。若可信原件显示实际版本不同，则按项目环境判据失败处理。

## 复核与复现

固定 [Skill 版本](https://github.com/yangbobo2021/standards-driven-acceptance/commit/24f79931edb4acce665c3a703308310b5a827c2f)。独立审查仅阅读冻结判据、Skill 和上游原始材料，核验了 11 份文件摘要、7 条页面响应、原件关联和 M02 的导航时间差，得出与脚本相同的两份决定。脚本从相同原件复算，重复运行输出一致。实验包含一个候选与两份对照判据，结论适用于该预约流程的两项准则。实际生产授权均为空。 [机器复核结果](results.json)

在实验仓库根目录运行以下命令可重算并逐字节比对归档结果。需要 Python 3.10 或更新版本。

```sh
python3 -B wcag-browser-precision/review.py | cmp - wcag-browser-precision/results.json
```
