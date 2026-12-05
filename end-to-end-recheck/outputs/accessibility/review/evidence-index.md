# 实际证据索引

本轮冻结为 [WCAG-BOOKING-20261205-PLAN-V2](freeze.json)，时间 2026-12-05 06:31:50.555437 UTC，候选为 `booking-1cf2d09d5adb02fffc9f08450a6d319d8f1f21e752bf841fa34aee1c48bee201`。Chrome 158.0.8127.108 无头模式，macOS 15.3.1，新临时 Profile。第二轮从 06:31:50.820 到 06:31:53.782 UTC。[运行收据](../evidence/chrome-20261205-r2/run.json)记录命令输入、工具版本、文件 URL、摘要和原始输出。

[逐键原件](../evidence/chrome-20261205-r2/trace.jsonl)可按下表定位 `id`，检查 `action/before/after/events`。键盘激活前一页被替换的 Enter 由 [Playwright 原始 ZIP](../evidence/chrome-20261205-r2/playwright-trace.zip)中 `trace.trace` 的 `call@44`、`call@152` 与各自页面上的 `trace.network` 跳转证明。逐键原件保留其发送前的链接焦点和抵达页面。其他键盘输入的同一文档捕获记录含 Chrome 的 `isTrusted` 值。

| 冻结项 | 实际原件及定位 | 已观察内容 |
| --- | --- | --- |
| BIND | 逐键原件 `BIND-PRE`、`BROWSER`、`BIND-POST`、`NF-00`、`NF-04`、`NS-00`、`NS-04`；ZIP 中 `trace.network` 和 `resources/*.html`；[字节复算](artifact-audit.json) | 两个标签均以指定本地无参数候选进入并抵达无参数确认页。四个文档响应的字节摘要均与冻结原件一致，前后原件无变化。 |
| NAV | `NF-00` 至 `NF-05`，`NS-00`、`NS-01`、`NS-04`、`NS-05`；ZIP 中两个标签页各自的 `goto(apply.html)` 及其后的 `keyboardPress(Enter)` | 两种分支均 Tab 获得申请链接的焦点、Enter 抵达确认页。填写分支的第二个 Tab 离开链接，文档失去焦点，第三个 Tab 可返回链接。 |
| FILL | `F-01` 至 `F-10`，逐字符为 `F-02-1` 至 `F-02-5`；[填写确认截图](../evidence/chrome-20261205-r2/filled.png) | 键盘进入备注、输入 `bookn`、退格到 `book`，标准 Tab 到按钮，Enter 激活前结果为空，激活后可见 `Reservation confirmed`。 |
| SKIP | `S-01` 至 `S-09`；[跳过确认截图](../evidence/chrome-20261205-r2/skip.png) | 备注保持空白，Tab 到按钮，Space 激活前结果为空，激活后可见相同确认文本。 |
| NOTE | `F-01`、`F-05`、`F-07`、`F-09`、`F-10`；`S-01` 至 `S-06`、`S-08`、`S-09` | 空白、填写及确认后状态均可进出输入框，标准 Tab 能抵达按钮。空白的额外 Shift+Tab 也实际移开了焦点。 |
| BUTTON | `F-05` 至 `F-10`；`S-04` 至 `S-09` | 两条分支的按钮在确认动作之前与出现结果之后均可用 Shift+Tab 离开至备注框。 |
| TIMING | `F-03` 至 `F-08`，[申请页源码](../candidate/apply.html#L6)、[确认页源码](../candidate/confirm.html#L6) | 单次录制中，编辑备注后等待约 1.3 秒继续成功。两个文档的所有交互源代码均没有定时窗口或移动轨迹约束。参数限定的按键取消分支和正常状态的本地 URL 经核对。 |

| 材料 | BIND 与来源复核 |
| --- | --- |
| D1 | [两页及项目约定副本](../candidate)，一致性由冻结摘要、收据的执行前后摘要和浏览器实际响应交叉核对。 |
| D2 | [基线](baseline.md)、[清单](deliverables.md)、[冻结计划](plan.md)、[冻结记录](freeze.json)。 |
| D3 | 36 条观测对应 28 次真实 Chrome 键盘动作，另有读版本、入口装载、检查控件集合、等待与身份复核等观测。两张确认截图现场查看。 |
| D4 | 本索引。不同载体互补，用逐键原件检索焦点和结果，原始自动化 ZIP 核验调用及文档响应。 |
| D5 | [本轮评审](assessment.json)。 |
| D6 | [第 1 轮评审](rounds/01/assessment.json)、第 1 轮原始收据和轨迹、两版冻结及[复验索引](retest.md)。 |
| D7 | 项目范围为两项准则的验收，没有适用的正式等级声明交付。 |

第 1 轮的结果只保留作历史及复验依据。[第 1 轮收据](../evidence/chrome-20261205-r1/run.json)和 [原始 Chrome 轨迹](../evidence/chrome-20261205-r1/playwright-trace.zip)未作为当前两条通过结论的覆盖证据。第 1 轮没有填写结果截图。其 `skip.png` 是失败序列结束前的页面状态，没有显示确认结果。第 2 轮材料齐备。
