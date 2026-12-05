# 阅读室预约键盘交付验收基线

- 标识为 WCAG-BOOKING-20261205。项目依据为 [PROJECT.md](../candidate/PROJECT.md)。
- 采用 W3C《Web Content Accessibility Guidelines (WCAG) 2.2》，2024-12-12 Recommendation。选用 Skill 配置 `wcag-2.2-keyboard`。
- 目标为本机 Google Chrome，分配新的浏览器 Profile，打开 `input/apply.html` 的文件 URL，查询参数和片段均为空。按页面链接进入 `confirm.html`，该页查询参数和片段也须为空。以键盘填写或跳过可选备注，再确认并从页面获知结果。
- 可交互清单为申请页的链接 `#next`，确认页的原生输入框 `#note` 和原生按钮 `#confirm`。确认前结果为空，确认后可见结果出现在 `#outcome`。备注分空值、已填写及确认后回访状态。当前页面无必填校验、错误对话框、额外子流程或需要输入移动轨迹的功能。当前基线由上述两页按完整流程确定。
- `?trap` 运行状态需要 URL 中存在 `trap` 参数，项目规定入口无查询参数，正常链接不会引入该状态。该分支仅用于验证设计推演。项目范围包含两页在无查询参数时的全部网页控件及相关交互状态。复核实际 URL 和候选条件源码，避免把不同运行状态的记录归入本轮。
- K1（必验）要求全部范围内功能可只用键盘完成，单次按键无特定时序要求。本流程无基于运动路径的功能例外。依据 [WCAG 2.2 SC 2.1.1 Keyboard](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#keyboard)。
- K2（必验）要求所有可用键盘进入的组件和相关状态可用键盘移开焦点。若依赖非常规退出方式，页面须告知用户且方式实际有效。依据 [WCAG 2.2 SC 2.1.2 No Keyboard Trap](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#no-keyboard-trap)、[§5.2.5 Non-Interference](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#cc5)。标准退出方式的环境解释参考 [W3C Understanding 2.1.2](https://www.w3.org/WAI/WCAG22/Understanding/no-keyboard-trap.html)。
- C（覆盖门槛）以实际申请页、确认页、两种备注分支及可见确认结果核对完整流程。依据 [WCAG 2.2 §5.2.3 Complete Processes](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#cc3) 和项目约定。
- 技术门槛要求 K1、K2 证据充分并通过，同时满足 C。项目发布主管另行决定实际发布。当前工作为两项准则的限定范围核查，项目未要求按等级给出自愿符合性声明。依据 [WCAG 2.2 §5.3](https://www.w3.org/TR/2024/REC-WCAG22-20241212/#conformance-claims)。
