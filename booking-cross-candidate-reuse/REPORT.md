# 预约回执变化后的跨候选复用

**只改回执正文时，三个回执场景重新批准、冻结并执行，键盘执行零次，正式放行通过。** 旧键盘原件仍记载首轮候选和运行，原批准、指令、冻结和观察与首轮完全相同。新版放行校验从旧键盘轨迹重新比较页面次序与焦点，再核对新候选的实际部署字节。

使用与 [上轮实验](../booking-iteration-delivery/REPORT.md) 相同的新旧候选。TDD 的三个场景在旧候选上因缺少回执前缀失败，最小修改后三项通过。正例采用独立复用批准、质量合同与实际新旧制品，校验器只接受下载正文前缀差异。审批角色为实验模拟。 [正例批准](runs/receipt-only/release/independent-approval.json) · [影响证据](runs/receipt-only/release/submission/review/keyboard-impact.json) · [正例放行](runs/receipt-only/result.json)

| 对照 | 正式决定 | 校验依据 |
| --- | --- | --- |
| [首轮基线](runs/baseline/result.json) | 通过 | 原材料仍满足同候选放行条件。 |
| [只改回执](runs/receipt-only/result.json) | 通过 | 逐项授权并核对实际制品，旧键盘轨迹复算通过，三个回执来自新候选。 |
| [缺旧制品证据](runs/missing-impact-artifact/result.json)、[提交者自审](runs/unapproved-reviewer/result.json)、[证据错绑运行](runs/wrong-impact-run/result.json) | 阻断 | 找回实际制品并独立固定其摘要，或补来自独立复核身份、绑定正确原运行的影响记录。仍缺时定向复验该项。 |
| [质量合同未授权](runs/contract-disallows/result.json) | 阻断 | 发布批准之外，还需当前条件的独立质量合同允许该验证方法。 |
| [实际改变键盘导航](runs/keyboard-changed/result.json) | 阻断 | 三个新回执仍成功下载，实际浏览器中「确认」出现在「详情」之前。影响记录声称键盘不变也无法通过实际制品差异核验。 [浏览器原始轨迹](runs/keyboard-changed/keyboard-diagnostic.json) |
| [换回旧回执和旧运行](runs/old-receipt-run/result.json)、[只替换旧回执文件](runs/old-receipt-file/result.json) | 阻断 | 分别因候选归属和实际回执字节不符合本轮批准而阻断。 |
| [旧键盘原件内容改动](runs/altered-keyboard-trace/result.json) | 阻断 | 即使故障注入副本更新了原件摘要，重新计算轨迹仍查出页面次序不符合判据。 |

## 复核与适用范围

十案有两组通过、八组阻断。独立脚本核对旧键盘四份原件字节、新回执摘要、批准冻结执行时序和新快照，逐案在隔离目录重跑正式校验，复核无新增浏览器调用。另复跑归档的两条交付进入方式，以及逐条件放行的 22 案和人工证据复核对照。历史质量套件在更新前后均因仍生成正式放行已弃用的审批格式 v1，在第一例停止。该套件未作为质量兼容通过的依据。 [执行结果](runs/results.json) · [原件复算](runs/audit.json) · [运行绑定兼容回放](runs/binding-compatibility.json) · [历史格式对照](runs/historical-quality-schema.json)

本次自动判定范围为单一自包含 HTML 的键盘页面路径与焦点观察，以及受支持下载函数的静态文本前缀差异。采用该方法前还须由独立审查者确认目标环境和实际依赖，以及前缀变化的效果限于下载正文。超出验证边界的条件需要适用的验证方法或当前候选的新证据。
