# 三种标准的验收验证

比较的是同一个 Skill 能否使用三种原生证据，得出可复核且范围准确的验收结论。[实验设计](DESIGN.md)与[预期矩阵](expected.json)在执行前冻结于提交 `8fd65ee`。先运行三类证据采集，按 [v1 Skill](https://github.com/yangbobo2021/standards-driven-acceptance/tree/8d7b34492f3e3c29e2ee2f6785645c70f819ca62)的材料约定核查实际输出，再调整入口和配置。v1 核查是对照原始材料的规约走查。v2 由另一 Agent 对九份匿名提交作独立复审，审查输入仅含待测 Skill、提交范围和提交证据，预期矩阵在复审结束后用于比对。九份主判定全部与冻结预期一致，三份通过，三份证实违约，三份证据不足。首轮被测 Skill 为 [`b46d122`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/b46d12206b1b7607eb7f054375749f4db637acaf)。

## 原始结果

| 配置 | 可通过的提交 | 已证实违约 | 证据不足 |
|---|---|---|---|
| JR/T 0364—2026 | 日终对账 decimal 候选的收据、候选、冻结计划和业务预期相符。独立用整数分复算，10/10。样本 06。 | float 候选 7/10。TC03、TC04、TC08 违反项目判据。样本 03。 | decimal 提交引用 float 的收据，无法用该收据确认 decimal 的实际结果。样本 08。 |
| WCAG 2.2 | 键盘从首页进入确认页，填写备注、离开输入框、提交确认并离开按钮焦点。样本 09。 | 确认页的备注框保持焦点，Tab、Shift+Tab、Esc、方向键均无法退出，源码可定位到按键拦截。样本 05。 | 声明覆盖两页，所交轨迹止于第一页。样本 01。 |
| SLSA v1.2 Build L1 | 重算 ZIP 的 SHA-256 与声明一致，核对本次构建过程和消费者可获得的配套文件。样本 02。 | 消费者视图同时有 2.0 包和作为其配套声明的 1.0 文件，重算 ZIP 摘要与该文件的 subject 摘要不同。样本 07。 | 评审收到 ZIP，但缺少配套声明及实际分发视图，不能确认声明是否生成并分发。样本 04。 |

- 金融原始材料在 [runs/finance](runs/finance)，独立业务判据由[整数分预期](../experiment/recheck.py)重算。实际阈值源自合成项目约定。
- 网页原始材料在 [runs/web](runs/web)，使用 Chrome 158.0.8127.108 实际驱动键盘。保留[初轮](runs/web-initial)，后续轨迹增记备注写入和退出按钮焦点。源文件和轨迹通过内容摘要比对，页面变体通过路由参数区分。
- 构建原始材料在 [runs/build](runs/build)。[构建规程](build/build.py)同时生成 ZIP 和对应的 in-toto Statement。验证脚本在临时目录重建两个版本，逐字节摘要与归档一致，分别从交付 ZIP 和声明重算匹配与错配。补验证的[现场执行收据](runs/build-invocation.json)记录实际运行身份、开始与结束时间、配方及生成文件的摘要。2.0 的文件摘要以 `11d37df3` 开头，1.0 声明中的摘要以 `466ccf59` 开头。

## 设计变化

v1 对所有对象采用统一的基线、测试计划、逐项结果和缺陷目录，且要求复算计划数、执行数和通过数。对照两份本域合格的原生证据，浏览器轨迹和构建声明都缺少这些金融文件。v1 也没有规定如何审查一个完整网页流程，或如何比对实际发布包和配套声明。机械套用目录会形成额外阻断，机械接收原生格式又缺少判定依据。

v2 将格式、执行步骤、证据覆盖单位和通过判据交由版本化配置。通用入口负责对象归属、条款与证据的可追溯性、判定、驳回说明和授权记录。JR/T 继续使用 v1 的执行型提交包。网页原生轨迹和构建声明只须追加其本域的必要上下文。原预期中的 `product_fail` 在通用判定中命名为 `fail`，表示已证实的必验义务违约，金融兼容格式保留原名。

## 盲审反馈与补验证

[首轮盲审记录](reviews-v2-initial)指出，需要区分相同网页字节下的运行状态，构建配方的可复现性与历史执行证据，以及报告计数与证据复算值。对 [`ed8c2a2`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/ed8c2a205c361796c61a5b250e13b6a71eb4342b) 收紧对应配置并补录构建执行证据后，按[补验证记录](FOLLOW-UP.md)复核受影响案例。新增构建收据能证明该受控运行产生了声明，但缺少随交付包分发的实际文件或视图时，分发判据仍无法确认。

## 复现

在实验仓库根目录使用 Python 3.10 或以上。下列命令根据归档原始证据重建九份提交、独立复算并检查归档审查结果的判定及反馈。首轮盲审意见保存在 [reviews-v2-initial](reviews-v2-initial)。

```sh
python3 -B cross-standard/check.py
```

如需重跑证据采集，可在新的临时目录执行下列命令。网页需要可执行的 Chrome 及 Playwright Core 的模块路径。金融命令重新执行冻结用例并自动构建提交。所有生成文件均保存在临时目录。

```sh
experiment_output=$(mktemp -d)
python3 -B validation/prepare.py --archive "$experiment_output/finance" --packets "$experiment_output/finance-packets"
node cross-standard/web/run.cjs "$PLAYWRIGHT_CORE_PATH" "$CHROME_BIN" "$experiment_output/web"
python3 -B cross-standard/build/capture.py "$experiment_output/build" "$experiment_output/build-invocation.json"
```

## 声明范围

实验覆盖金融单项变更、一个两页流程的两个键盘成功准则、一个 ZIP 的来源生成、分发和绑定检查。机构级符合性、完整 WCAG 等级、完整 SLSA 平台合规、正式上线授权均超出实验范围。三组为独立的合成案例，并未用来判定同一个项目的多标准符合性。
