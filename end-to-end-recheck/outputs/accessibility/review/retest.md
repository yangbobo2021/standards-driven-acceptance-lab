# 复验与关闭

初审为 [WCAG-BOOKING-20261205-R1](rounds/01/assessment.json)，技术门槛阻断，结论为证据不足。依据为第 1 轮 [v1 冻结记录](rounds/01/frozen/review/freeze.json)及真实 [运行收据](../evidence/chrome-20261205-r1/run.json)。原件、失败断言、运行时序和判据保留。候选为 `booking-1cf2d09d5adb02fffc9f08450a6d319d8f1f21e752bf841fa34aee1c48bee201`。

本轮修正取证顺序并另行冻结 [v2 设计及执行计划](plan.md)。复验使用相同候选、范围、macOS 和 Chrome 版本，新的临时 Profile。候选的两个网页及其浏览器响应均匹配同一冻结摘要。受影响的回归范围包括两个页面、填写与跳过备注两条流程、确认前后所有焦点相关状态。参见 [本轮实际索引](evidence-index.md)。

| 初审稳定 ID | 补证及本次实际运行 | 关闭意见 |
| --- | --- | --- |
| A11Y-R1-NAV | 修正申请页单链接的进出顺序。v2 NAV 依据 `NF-01..NF-05` 核实 Tab 聚焦，第二次 Tab 从链接移出且文档失去焦点，再次 Tab 回到链接，Enter 抵达正确确认页。`F-01..F-10` 补齐填写、确认及进出证据。 | `closed`。第 2 轮用标准键实际完成填写流程。第 1 轮记录所暴露的取证偏差有可定位的 Chrome 焦点轨迹支持。 |
| A11Y-R1-NOTE | 修正取证脚本对空备注逆序退出的落点约束，并按实际焦点返回。v2 SKIP、NOTE、BUTTON 依据 `S-01..S-09` 核实正常跳过、保持空值、焦点在按钮后才按 Space，结果出现且备注和按钮仍可用标准键离开。 | `closed`。第 2 轮用标准键实际完成空备注流程，并填补确认后焦点证据。 |

关闭审查者为 Codex `/root/recheck_keyboard`。当前 [技术判定](assessment.json)按全部适用义务重新得出。对外发布授权由项目发布主管决定，本包未取得授权。
