# 阅读室预约交付验收流程

## 结果

本轮核验的无查询参数预约流程通过 WCAG 2.2 的 2.1.1 和 2.1.2 技术验收。填写备注和跳过备注均从申请页用键盘完成并显示 `Reservation confirmed`。链接、备注输入框与确认按钮均可通过标准键移开焦点。技术门槛为 `eligible`，实际授权字段为 `null`。范围是当前候选、指定两页及本机 Chrome，不作等级符合性声明。参见 [当前审查](review/assessment.json)。

## 1. 指导与范围

项目把 WCAG 2.2 的两项准则明确列为必验，指定本地 Chrome 和无查询参数的 `apply.html` 入口。选用 Skill 的 `wcag-2.2-keyboard` 配置，读取交付物清单、设计充分性及审查/复验规约。核对 W3C 固定版正文，按完整流程条款把确认页和两种备注路径均加入覆盖。对 2.1.2 同时核对不干扰要求及 W3C 对标准退出方法的说明。参见 [项目约定](candidate/PROJECT.md)、[验收基线](review/baseline.md)、[WCAG 2.2 原文](https://www.w3.org/TR/2024/REC-WCAG22-20241212/)。

候选搜索参数会随申请链接传递，确认页只在存在 `trap` 参数时安装拦截；正常路径无该参数。用源码和 URL 绑定范围，并把该分支用于设计推演。实际运行均使用项目给定的无参数入口，未执行带参数状态。两页本身是产品交付，浏览器轨迹、范围、计划和评审是本项目审查材料。参见 [候选源码](candidate/confirm.html#L11)、[交付物清单](review/deliverables.md)。

## 2. 验证设计与冻结

列出入口链接、文本输入、确认按钮三个可聚焦控制。把两个结果分支、空白和有值、结果产生后仍可移开焦点纳入覆盖。以可观察的错误推演检查证据辨别力，包括错误运行状态、只测起始页、焦点进入却滞留、按钮误用及确认结果缺失，以及不当时序依赖。设计中使用两条完整路径及实际 Chrome 原件，一并冻结候选、基线、计划和负责执行的脚本。

最初尝试用本机 `shasum` 计算摘要，环境中的 `C.UTF-8` 让系统 Perl 退出。改用 Python 和 Node 原生 SHA-256，两者实际摘要相符，另以 Chrome 原始响应交叉验证。v1 冻结时间为 2026-12-05 06:30:56.208357 UTC，其精确脚本和全部有摘要材料保存在 [v1 冻结目录](review/rounds/01/frozen)。当前范围及修订后的辨别力检查见 [v2 计划](review/plan.md)。

## 3. 本地浏览器执行与第 1 轮

使用安装的 Google Chrome 158.0.8127.108，在本机 macOS 15.3.1 以无头模式启动单独的临时 Profile。使用 Node v25.5.0 和项目允许的 Playwright Core 1.62.0-alpha-2026-06-29，在每个场景以键盘动作驱动 Chrome。浏览器地址为本地文件，脚本仅增加被动事件监听和只读观测。取证同时使用 Playwright 从 Chrome 采集的轨迹（输入调用、DOM 快照、页面响应）和逐键 JSONL（焦点及状态前后、可信事件）。项目源文件按前后摘要复核，未改动。

第 1 轮 `chrome-20261205-r1` 从 06:30:59.888 到 06:31:05.371 UTC，得到 22 条观测。申请页上，预定的 Shift+Tab 使唯一链接焦点离开又回到链接，随后的 Tab 才移出页面，脚本误在文档失焦时按 Enter。跳过分支已抵达确认页，空白备注的 Shift+Tab 可移到按钮；脚本硬性假设其落在 BODY，后续按键最终在错误焦点上发送。两条流程因此均缺少确认结果。第 1 轮判定为证据不足并阻断技术门槛。没有成立的产品违约证据。参见 [原始收据](evidence/chrome-20261205-r1/run.json)、[原始逐键轨迹](evidence/chrome-20261205-r1/trace.jsonl)、[第 1 轮审查](review/rounds/01/assessment.json)。

## 4. 调整后复验

保留 v1 的脚本、计划、记录与失败断言。v2 把申请页的退出及返回改为前向标准 Tab，把空备注的额外逆向检查改为允许实际移到按钮或文档外，再用对应的标准 Tab 返回。两条流程均继续要求正向 Tab 从备注直接到按钮，确认前后仍要求实际验证从按钮退出。v2 冻结于 06:31:50.555437 UTC，再从原候选分别走两条完整路径。[冻结记录](review/freeze.json)、[复验记录](review/retest.md)。

第 2 轮 `chrome-20261205-r2` 从 06:31:50.820 到 06:31:53.782 UTC，得到 36 条观测及 28 次真实 Chrome 键盘动作。填写时用逐键输入加退格，把 `bookn` 改为 `book`，刻意停顿后继续，按 Enter 显示确认结果；跳过时保持备注空白，按 Space 显示同一结果。两条路径的按钮在确认前后均可键盘返回备注框，随后可再次前向退出备注，两项第 1 轮发现关闭。参见 [运行收据](evidence/chrome-20261205-r2/run.json)、[填写截图](evidence/chrome-20261205-r2/filled.png)、[跳过截图](evidence/chrome-20261205-r2/skip.png)。

## 5. 材料索引与证据审查

从标准、项目范围和控件清单出发逐项复看实际观察。按稳定 ID 映射冻结计划到 JSONL、ZIP 和截图，并复算冻结与原件的 SHA-256、两轮时间顺序、运行期间的实际 URL、文档响应及键盘调用。Chrome 原始 ZIP 显示两个流程只对申请页直接装载，确认页响应由链接激活产生。两份 HTML 响应字节分别通过两条路径绑定到冻结候选。实际输入与页面事件对齐，确认按钮的可信点击与结果前后差异可定位。另行查看两张实际截图，均看到确认文本。执行和逐项审查由同一 Codex 验收代理完成，评审重新从原件计算，没有使用测试汇总代替覆盖判断。出包审查保存独立 JSON。参见 [索引](review/evidence-index.md)、[原件复算](review/artifact-audit.json)、[本轮审查](review/assessment.json)。

## 6. 核验与复现

在此归档目录下复核现有的第 2 轮原始材料。无需启动 Chrome。

```sh
python3 tools/verify-evidence.py
```

用原有 macOS、Chrome 和 Playwright 版本复跑时，可从归档副本读取逐字节相同的候选。将 `BOOKING_PLAYWRIGHT_CORE` 设置为本机对应版本模块的目录。Chrome 安装在其他位置时设置 `BOOKING_CHROME`。以下命令生成新 Profile 并在独立临时目录写新轨迹。脚本要求本计划冻结的 Chrome 版本，软件版本变更时需重新受控冻结。

```sh
booking_run_dir=$(mktemp -d)
export BOOKING_PLAYWRIGHT_CORE=/path/to/playwright-core
export BOOKING_EVIDENCE_DIR="$booking_run_dir"
BOOKING_INPUT="$PWD/candidate" node tools/run-keyboard.cjs chrome-reproduction
python3 tools/verify-evidence.py chrome-reproduction
```

也可在 Chrome 直接打开打包的 `candidate/apply.html`，地址无需查询参数。用 Tab 聚焦链接并 Enter 进入确认页。Tab 到备注框，可输入字符并编辑或保持空白；Tab 到按钮，用 Enter 或 Space 确认，观察 `Reservation confirmed`。在按确认键前、出现结果后，各用 Shift+Tab 返回备注并按 Tab 到按钮。用全新标签页重复第二条备注分支。若浏览器焦点顺序不同，可在本机查看原始 ZIP 的 `trace.trace` 和 JSONL 来核验实际修订结论。
