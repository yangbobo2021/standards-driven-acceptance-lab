# 多文件预约的正式放行回归

**正式放行已能在只改回执模板时复用旧键盘证据。** 三个回执场景都按新候选重新批准、冻结并实际下载。正式键盘复验为 0 次。旧的键盘观察、运行身份、候选、批准、冻结和指令全部保留。校验器从旧轨迹复算原判据，再核对实际要启动的新候选文件。审批角色在实验中模拟，浏览器和下载均实际执行。 [通过原件](runs/template-only/results.json) · [执行及原件复算](runs/audit.json)

| 原七案 | 正式决定与依据 |
| --- | --- |
| [首轮同候选](runs/baseline/results.json) | 通过。四项均来自该候选。 |
| [只改回执模板](runs/template-only/results.json) | 通过。新旧文件集合相同，唯一变化是已批准的纯数据前缀，旧键盘可复用。 |
| [单独补跑键盘](runs/template-fresh/results.json) | 通过。使用三份相同的新回执原件，另补当前候选的合格键盘轨迹。 |
| [共享脚本变化](runs/script-changed/results.json) | 阻断并定位 `shared/steps.js`。实际键盘导航中「确认」出现在「详情」之前。 |
| [共享样式变化](runs/style-changed/results.json) | 阻断并定位 `shared/focus.css`。页面和焦点 ID 全绿，实际焦点描边由 3px 变为 0px。 |
| [整份清单缺失](runs/missing-list/results.json) | 阻断并指明应恢复的独立批准清单。 |
| [依赖清单漏掉共享样式](runs/incomplete-list/results.json) | 阻断并报出 `shared/focus.css`。测试副本重新固定了漏项清单的摘要，完整性检查仍识别出缺项。 |

缺清单两案找回独立渠道已有的批准材料后，用原件重新校验即通过，无需重新运行产品。另对新合格包注入三个变化，分别在旧归档目录加入未列出的文件、在质量合同中改掉获准清单摘要、在待启动目录替换共享样式，正式放行全部阻断。 [归档额外文件](runs/controls/archive-extra-file/results.json) · [质量合同错绑](runs/controls/contract-wrong-list/results.json) · [启动制品被替换](runs/controls/staged-style-replaced/results.json)

## 复核与适用范围

两轮完整实跑的判定、次数和浏览器诊断一致。原七套归档材料也逐件用新版正式 CLI 重放，结论与新取证一致。复核还从回执实际字节重算摘要，检查旧键盘四份原件和先批准再冻结后执行的时序。单一 HTML 的原十案保持原结论。 [同候选及旧回执兼容对照](runs/single-html-compatibility.json)

当前内置验证范围是完整清单所覆盖的静态文件候选，以及独立确认专用于下载正文的 `receipt.json` 纯文本前缀。动态依赖或数据可能影响键盘的项目仍需适用的验证方法或当前候选的定向复验。本次放行快照用于本地验证。
