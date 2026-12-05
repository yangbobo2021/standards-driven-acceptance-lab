# 一个项目的多标准联合交付验收

Reading Room Guide 由部署用的静态网页和一份可下载的 EPUB 组成。构建输出为 `reading-room.zip` 及其 in-toto Statement。使用真实 Chrome 和本地 HTTP 渠道验证同一次交付。项目同时采用 WCAG 2.2 的两项键盘准则、EPUB Accessibility 1.1 §2.2–2.3，以及 SLSA v1.2 Build L1 中选定的来源生成、分发和产物绑定义务。

[验收基线](BASELINE.md)和[七份提交的判定预期](expected.json)冻结于 `6b6c814`。构建三个候选并重新用 Chrome 158.0.8127.108 执行。对每个候选抓取两页的 HTTP 内容指纹，记录 13 个键盘操作或焦点观察，保存实际下载的 EPUB。另观察四个消费者渠道视图，含一个确证未分发来源声明的渠道。另两个候选分别移除 EPUB 中建议性的摘要和强制的风险字段。

[独立盲审](reviews.json)使用 [Skill `6f20491`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/6f2049178b8fdebc6dadd75099fcf44c836c9068)和单案允许引用的原件，七份结论与直接复算一致。对照结果后，在 [Skill `b897e4c`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/b897e4c0aa8929dced73f6452715b812a1ee3d50/references/assessment-record.md)明确联合审查的复用规则和独立的技术放行状态字段。清洁输出目录里重建产物、重跑 Chrome 及分发观察，三版交付物字节和七份判定均复现。

## 交付物和证据怎么放

| 位置 | 放什么 | 核对方式 |
|---|---|---|
| [runs/deliverables/](runs/deliverables) | 每个版本的部署 ZIP 和构建生成的来源声明。网页和 EPUB 内嵌在 ZIP 中。 | 产物、包内成员和声明保持原生格式。实际接收情况由对应渠道记录核对。 |
| [runs/evidence/](runs/evidence) | 每版一份构建收据、Chrome 轨迹、浏览器实收的 EPUB、部署方渠道抓取。 | 原件登记一次。每个验收项引用文件、字段或包内路径，并对照候选摘要。 |
| [runs/cases.json](runs/cases.json) | 七份送审范围及各自允许使用的材料引用。 | 索引区分实际没有分发和本次没有提供分发材料。上一版的轨迹只在它能支撑的范围使用。 |
| [runs/decisions.json](runs/decisions.json) | 按三项标准生成的逐项结果、整体技术门槛和实际授权状态。 | 原始证据验证与审查结果分别保留，对同一候选聚合。 |

## 同一份证据怎么复用

以 [1.0.0 浏览器轨迹](runs/evidence/1.0.0/browser.json)为例，WCAG 引用逐键焦点和实际下载事件，证明用户可以仅用键盘进入两页、下载并返回。EPUB 审查使用同一轨迹的下载摘要和下载原件，确认解析的是用户收到的版本，再沿 `META-INF/container.xml` 找到 `OPS/guide.opf` 验证必需字段。SLSA 使用同一发布 ZIP 的字节独立复算摘要，与消费者收到的声明 `subject` 比对，并查构建收据及消费者分发记录。其摘要匹配不能替代前两项内容检查。

基准版本的 ZIP 摘要为 `1955e97c5687…`，浏览器实收 EPUB 摘要为 `db7bd01b2945…`，与 ZIP 内 EPUB 原始字节一致。R06 缺浏览器证据、R07 错引另一版浏览器证据，两者都可依据当前版本的消费者 ZIP 独立检查包内 EPUB。键盘完成仍保留缺证。R07 两页 HTML 能有相同字节，下载的 EPUB 和整版候选却不同，故旧轨迹无法证明此次下载流程全程完成。

## 放行判定

| 提交 | 变更或缺失 | WCAG | EPUB | SLSA | 技术门槛 |
|---|---|---|---|---|---|
| R01 | 全部必验项有证据 | 通过 | 通过 | 通过 | 满足 |
| R02 | 缺建议性的 `accessibilitySummary` | 通过 | 通过，记录建议缺项 | 通过 | 满足 |
| R03 | 实收 EPUB 缺强制字段 `accessibilityHazard` | 通过 | 违约 | 通过 | 阻断 |
| R04 | 唯一消费者渠道的目录无来源声明，实抓 URL 返回 404 | 通过 | 通过 | 违约 | 阻断 |
| R05 | 审查人没有收到消费者渠道的分发证据 | 通过 | 通过 | 缺证 | 阻断 |
| R06 | 未提交浏览器键盘轨迹，成品 ZIP 已确认 | 缺证 | 通过 | 通过 | 阻断 |
| R07 | 错交 1.0.0 的运行轨迹，当前候选为 1.0.1 | 缺证 | 通过 | 通过 | 阻断 |

项目规定三项必验义务须全部通过。证实违约时修复产品或交付路径后复验受影响义务。未能验证时补原始证据或用本次候选重测。发布负责人授权单独留存，本次实验未实际执行上线授权。

## 复现

默认验证归档原件及独立审查结论。重跑实测需要 Python 3.10 或以上、Node、Chrome 和 Playwright Core，并指定新的输出目录。仓库的原始证据保留。

```sh
python3 -B joint-release/verify.py
joint_output=$(mktemp -d)
python3 -B joint-release/run.py "$joint_output/runs" "$PLAYWRIGHT_CORE_PATH" "$CHROME_BIN"
python3 -B joint-release/verify.py --runs "$joint_output/runs" --raw-only
```

测试环境为本机 HTTP 发布场景。通过限于项目冻结的条款和使用范围。该项目的真实生产发布、完整 WCAG 等级、EPUB Accessibility 全标准及 SLSA 平台合规不在本次范围。
