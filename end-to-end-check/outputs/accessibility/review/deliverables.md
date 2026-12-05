# 无障碍验收交付物清单与执行计划

- 选定配置 `wcag-2.2-keyboard`，基线见候选目录 `PROJECT.md`。依据 WCAG 2.2（W3C Recommendation，2024-12-12）2.1.1 和 2.1.2。§5.2.3 用于全流程覆盖检查。适用条件为项目指定的无查询参数入口和本地 Chrome。[2.1.1](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#keyboard) · [2.1.2](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#no-keyboard-trap) · [§5.2.3](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#cc3)
- 页面与状态为申请页初始与继续链接焦点，确认页初始与输入/按钮焦点，备注空白或已输入，提交前后的结果区域。实际结果是确认页内文字。两页均为静态 HTML 与内联 JavaScript。项目入口无查询参数，源文件中的查询参数分支属于不同运行状态。文件检查发现没有必填或错误分支，也没有结果后的额外控件。
- 以页面与项目约定文件的 SHA-256 固定候选，详见下表。用 Chrome 读取原输入目录下的 `file:` URL，记录精确版本、运行模式、OS、实际导航路由和查询字符串。使用 Playwright Core 的 `page.keyboard.press` 驱动真实 Chrome。选用带界面的独立浏览器实例及全新上下文，并在条件限制时明确记录 headless 模式。浏览器内 JS 读取现状，交互用浏览器键盘事件。

| 输入原件 | SHA-256 |
| --- | --- |
| `PROJECT.md` | `9f2ec90a4ce3062c31425ca2bda766eaceb99dcd356e843cecbe88bbe0a7a61e` |
| `apply.html` | `d761db9501514a4a3ec62b74c4f8eff4bcf7efac2411e8977ee2fc41c1533bd5` |
| `confirm.html` | `ba1614e6d659061289e750094561ec29910db7877c61891f2e7d8811687f8155` |

## 交付物

| 材料、角色、用途 | 依据与必需程度 | 产出与原生格式及位置 | 质量判据及实际引用 |
| --- | --- | --- | --- |
| 两页实际候选，项目提供，下游交付物 | 项目约定必需 | 只读项目原生 HTML 和 `PROJECT.md`，通过原路径打开 | 浏览器运行路径与候选一致，前后哈希相同，主文档响应有可取字节时核对响应 SHA-256。原候选定位和验证字节记录于 `raw/observations.json` |
| 流程/交互覆盖与身份清单，审查证据 | Skill 配置必需 | 本计划记基线和状态，实际观察由 Playwright 生成 JSON | 每页全量列出可交互组件，每步可定位到具体路径、版本和应覆盖状态。实际引用 `raw/observations.json` 的 `cases[].entryState`、`cases[].steps`、`environment`、`candidate` |
| 逐步浏览器运行与可见结果，审查证据 | 项目与 Skill 配置必需 | Chrome/Playwright 原生轨迹 ZIP、逐步 JSON、结果 PNG、复跑脚本 | 每个键盘动作记录前后焦点、页面及状态，不强制覆盖断言失败，保留结果原件。实际引用 `raw/filled-trace.zip`、`raw/blank-trace.zip`、`raw/link_exit-trace.zip`、`raw/observations.json`、`raw/filled-result.png`、`raw/blank-result.png` 和 `run-keyboard.cjs` |
| 证据充分性及技术门槛，审查输出 | Skill 约定必需 | 审查者输出 UTF-8 JSON | 逐项判定、准确定位证据、审查反例和范围，授权单列。实际引用 `review/assessment.json`、`run-summary.json` |
| 等级符合性声明 | §5.3 下有条件适用，项目仅要求两项准则 | 本次适用范围为两项准则的审查报告 | [§5.3](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#conformance-claims) |

## 执行前固定判据

| 用例 | 键盘动作与预期状态 | 验证目的 |
| --- | --- | --- |
| `filled` | 申请页以 Tab 到继续链接，Enter 进入无查询参数的确认页。Tab 到备注，再 Tab 到按钮，Shift+Tab 回备注。以逐键输入填写 `Desk7`，Tab 到按钮，Enter 确认，显示且可读取 `Reservation confirmed`。提交后用 Shift+Tab 到备注，之后 Tab 回按钮。 | 验证转页、可选文字输入、有备注时提交和可见结果。记录备注和按钮进入/退出，以及结果显示后的焦点可正常移动。 |
| `blank` | 独立上下文从同一申请入口 Tab/Enter 到确认页，Tab 到备注且值为空，Tab 到按钮，用 Space 确认，显示且可读取同一确认文字。 | 验证跳过备注的完整分支和另一标准按钮激活方式。 |
| `link_exit` | 单独一次打开申请页，以 Tab 到唯一链接，再 Tab 从链接离开。 | 核实链接在无须激活时也能正常退出。记录页面焦点状态和当前元素，浏览器界面接收焦点时无需为页面制造第二个控件。 |

判据 2.1.1 要求在上述两个完整分支中以键盘完成全部功能，并核对实现是否对按键时序有要求。逐键输入采用明显不等的间隔，提交前保留普通停顿，并复核候选源代码。交互不涉及必须沿特定轨迹移动的功能。

判据 2.1.2 要求链接、备注、确认按钮及提交前后各相关状态都能通过标准按键离开焦点。若标准退出键无法离开某组件，进一步查明该路径的其他退出方式和提示后判定。单次常用键无效只记录为待核实。

审查区分候选行为不满足、仍缺少实质证据、材料提交格式异常。完成两个分支后按证据逐项决定，附证据范围与缺口，并记录技术门槛。项目发布主管另行给出实际授权。
