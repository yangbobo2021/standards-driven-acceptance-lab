# WCAG 2.2 预约流程的键盘取证换法

固定 [Skill 版本](https://github.com/yangbobo2021/standards-driven-acceptance/tree/c122d3011083a6437e8e101caa6e0b98e6f73fb2)，使用原[两页预约案例](../end-to-end-check/inputs/accessibility/PROJECT.md)。范围为本地 Chrome、无查询参数、有备注和无备注两条正常路径。核查键盘操作及键盘焦点退出。实际生产授权为空。[冻结方案](DESIGN.md) · [WCAG 2.2 2.1.1 和 2.1.2](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#keyboard)

## 实际观察及判断

| 阶段 | 原件给出的观察 | 技术决定 |
|---|---|---|
| 自动化 | headed Chrome 实际验证了入口链接的退出及填写备注分支。无备注分支到达空备注框后，按 Shift+Tab，DOM 焦点显示为 BODY，文档同时失去焦点。脚本原先要求这个位置必须仍有文档焦点，因而在确认之前停止。实际动作已移出备注框，记录缺少激活结果及完成后退出。 | **证据不足，阻断。** [初审决定](outputs/assessment-auto.json) · [原始事件 S04](outputs/automatic/events.ndjson) |
| 换为逐键复核，停在确认前 | 操作者用 Tab、Enter、Tab、Tab 到达空备注的确认按钮。观测到标准键移出备注框、备注为空、结果为空，执行在按确认前真实暂停。 | **仍证据不足，继续阻断。** 尚未观察空备注的键盘确认、实际结果和结果后的焦点退出。[阶段记录](outputs/manual-partial.json) · [阶段决定](outputs/assessment-partial.json) |
| 逐键补齐 | 接续原按钮焦点，按空格后观察到空备注及可见的 `Reservation confirmed`。接着用 Shift+Tab 移到备注框，再用 Tab 返回按钮。 | **通过范围内技术验收。** 两个正常项目分支均有证据，实际生产授权为空。[接续记录](outputs/manual-continuation.json) · [最终决定](outputs/assessment-final.json) |

换法计划在初审之后冻结。逐键证据的前四步冻结为独立记录并完成中间审查，然后才执行空格及后续两次焦点移动。复核脚本校验了这个时序。未完成的分支在最终结果出现前保持阻断。[换法计划](outputs/plan-switch.json) · [复核汇总](verification.json)

## 哪些旧原件可复用

- 同一候选的 **13 条原自动化按键观察**保留。其中入口链接进出和填写备注的完整流程，能继续支持相应验收项。
- 无备注的入口跳转、到达空备注框和实际离焦仍可复用。S04 的失败断言解释了自动化为什么停止。原始焦点观测可用于判断离焦。无备注的激活与完成仍由后续逐键证据支持。
- 服务器在同一候选 URL 实际返回的 HTML 摘要，与自动化读取的文档和原件相同。逐键操作期间的两份页面响应都有原始服务记录。自动化 Chrome 完整版本为 158.0.8127.108，逐键 Chrome 的请求身份核对到 158 主版本。逐键浏览器的完整补丁号未取得，内部版本页受 URL 策略限制。本项目按其原约定使用本地 Chrome，验收记录将该观察边界写入最终决定。[响应记录](outputs/responses.ndjson) · [自动化收据](outputs/automatic/receipt.json)

逐键操作与结果判断由 Codex 执行，使用本地 Chrome 的键盘输入接口，按一次键就读取当前 UI 状态后选择下一步。结果用只读页面状态及可访问性记录交叉观察。M02 的早读地址栏元数据仍为申请页，同条 AX 状态显示已进入确认页，并由服务器实际响应和下一次地址观察互证。手工式观察的身份和此记录差异均保留。结论限于两项键盘准则与两条约定路径。

## 复跑或复核

以下复核读取原件、校验目标字节、逐步动作及审查前后时序。

```sh
python3 -B wcag-keyboard-switch/verify.py
```

重新取证时，需要本地 Chrome、Node 和 Playwright Core。两个终端分别运行，第一条终端保持服务。将模块路径设置为实际安装的 Playwright Core 路径。自动化脚本保留实际断言；浏览器焦点实现变化时，以真实结果为准。

```sh
run_dir=$(mktemp -d)
python3 -B -u wcag-keyboard-switch/serve.py --log "$run_dir/responses.ndjson" --port 49642
```

```sh
run_dir=$(mktemp -d)
BOOKING_PLAYWRIGHT_CORE=/path/to/playwright-core \
  node wcag-keyboard-switch/automatic.cjs http://127.0.0.1:49642/apply.html "$run_dir/auto"
```

按[冻结方案](DESIGN.md)先审查自动化输出，再用逐键方式从起始页分别记录 Tab、Enter、Tab、Tab，并在确认按钮处完成中间审查。随后按空格、Shift+Tab、Tab，记录反馈和焦点退出。要保留输出请使用新的证据目录。
