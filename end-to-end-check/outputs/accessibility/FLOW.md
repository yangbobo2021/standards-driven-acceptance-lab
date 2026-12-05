# 无障碍验收 Skill 从零试用

本地 Chrome 158.0.8127.108 完成两页预约流程的有备注和无备注分支。两项指定准则的技术验收通过，项目发布主管的上线授权记录为 `null`。结论限于无查询参数入口的候选、上述浏览器和 WCAG 2.2 的 2.1.1、2.1.2。

## 顺畅

- 从 `PROJECT.md` 的条款范围和配置目录直接选到 `wcag-2.2-keyboard`。配置内的权威链接、完整流程条款、控件进出与运行状态要求，足以读原文并制定计划。对候选源码的只读检查与两个页面的实际 URL 相互确认了查询参数边界。
- 通用清单和审查 JSON 约定给出固定导航，能把计划、原始观察、证据充分性与技术放行写成可复审的材料。通过前按控件和状态检查覆盖，从而独立验证了申请链接退出、备注与按钮之间的焦点移动。

## 需自选工具与格式

- 项目允许自动化。我选用带界面的 Chrome 与 Playwright Core，以原生 ZIP 保留真实键盘动作和页面快照。另用逐步 JSON 记录前后焦点、URL、查询参数、结果文字，用 PNG 留存可见结果。使用浏览器主文档响应和测试前后文件的 SHA-256 绑定候选。配置允许这类格式，具体脚本、步骤 ID 和引用方式由执行者确定。
- 申请页只有一个可聚焦链接。第二个 Tab 后页面失去焦点，`activeElement` 退回 `BODY`。我以失焦判断是否离开组件。页面记录仅能证明焦点离开链接和文档，浏览器界面内的具体落点不在页面证据范围内。

## 欠缺指引与执行阻断

- 配置列出轨迹最低内容，缺一份可直接使用的最小取证脚本或逐步记录样例。执行者仍需选定记录浏览器焦点、候选响应身份和跨页状态的方法。
- 取证无阻断。本机 `shasum` 第一次因环境的 `C.UTF-8` locale 失败，改用 `LC_ALL=C` 成功。Chrome 使用项目允许的独立真实浏览器实例成功执行。

## 复跑

从包含 `inputs/accessibility` 和 `outputs/accessibility` 的试验根目录执行。脚本默认启动带界面的本机 Chrome。使用新的工作子目录，保留首轮原件。

```sh
mkdir -p work/accessibility/tmp work/accessibility/replay
env TMPDIR="$PWD/work/accessibility/tmp" \
  PLAYWRIGHT_CORE="$PLAYWRIGHT_CORE_PATH" \
  node outputs/accessibility/run-keyboard.cjs inputs/accessibility work/accessibility/replay
```

以 `raw/observations.json` 的 `cases[].steps[].id` 定位审查引用，再按各 ZIP 中 `keyboardPress` 的先后次序复核同名用例。用例 `filled`、`blank`、`link_exit` 分别有 14、5、2 个真实键盘动作。两张结果截图来自对应确认动作之后。
