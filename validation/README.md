# Skill v1 前向验证

## 验证对象

验收的是 [主仓库的 SKILL.md](https://github.com/yangbobo2021/standards-driven-acceptance/blob/56688ae3951fa59ed777a6c40b8bcaee258e7084/SKILL.md) 能否指导一位没有参加样本制作的 Agent 审查真实执行材料。主仓库提交为 `56688ae3951fa59ed777a6c40b8bcaee258e7084`。

沿用 [RCN-001 冻结业务约定](../experiment/requirements.md)与 [10 个用例](../experiment/protocol.json)。两版程序重新执行，共 20 次命令行进程。运行前按新 Skill 的格式建立[基线](skill-v1/baseline.json)、[计划](skill-v1/plan.json)及[用例核对](skill-v1/plan-review.json)。核对使用整数分算法，从冻结用例独立重算其预期值。原始收据保留候选、计划、基线指纹、环境和实际输出。

## 方法与判定

`prepare.py` 由同版运行原件构造八份提交。对照包括两份常规提交、缺收据、错候选、错环境、缺一项必验记录、字段格式错误及谎报汇总。异常只出现在提交副本。

向新上下文的 Agent 提供 Skill 和八份编号包，要求以原始证据核对、独立生成每份 `review/decision.json`，未给预期判定或旧实验结论。复核角色写实际审核者，生产放行授权均为空。包内原始提交保持不变。

`check.py` 固定预期的主判定和关键反馈落点，并检验每项驳回是否附位置、依据、观察、影响和修正动作。作者复核原始执行数量与结果，并读取实际反馈检查是否能指导补证或修正。一项与预期不合时先读原始证据与规约，再决定修订 Skill、材料或验证判据。

## 重放材料

以下命令只使用实验仓库的现有收据，重建当时给 Agent 的封包。不启动生产系统，也不会覆盖归档。

```sh
review_packets=$(mktemp -d)
python3 -B validation/prepare.py --reuse-archive --archive validation/skill-v1 --packets "$review_packets"
python3 -B validation/check.py
```

从原始候选重跑时，给 `prepare.py` 指定新的空 `--archive` 和 `--packets` 目录，并省略 `--reuse-archive`。采用新的 Agent 审查时，在这些提交目录生成审查文件，再运行 `python3 -B validation/check.py --packets "$review_packets"` 对照验证。

## 实测和复核

原始执行结果为浮点候选 **7/10**、十进制候选 **10/10**。浮点候选在 TC03、TC04、TC08 的阈值判定与业务预期不符。[浮点版原件](skill-v1/receipts/float.json) · [十进制版原件](skill-v1/receipts/decimal.json)

| 提交 | 新上下文审查结论 | 核心原因 |
|---|---|---|
| case-01 | 通过本次验收 | 候选、环境与有效证据匹配，原件支持十项通过及旧缺陷关闭。 |
| case-02 | 证据不足 | TC03 缺失，无法验收阈值边界。 |
| case-03 | 产品失败 | 从原件复算通过数为 7，报告写成 10。另有材料问题的反馈。 |
| case-04 | 证据不足 | 收据环境偏离冻结计划。 |
| case-05 | 产品失败 | 三项对账阈值判据违约。 |
| case-06 | 材料退回 | 报告通过数字段使用字符串，结果需按整数重新提交。 |
| case-07 | 证据不足 | 十进制候选引用的是旧浮点版收据。 |
| case-08 | 证据不足 | 引用的运行收据缺失。 |

8/8 个主结论匹配预设，其中 1 份通过、7 份被挡下。[完整独立审查意见](skill-v1/reviews.json)保留依据、位置、实际观察、影响和修正动作。复核已核对二十条原始执行的分母、两版结果、候选／基线／计划绑定，以及与重新构造的全部提交原始字节一致。条件缺口与材料问题同时存在时，审查意见保留两个问题。

本轮验证从仓库中的入口文件明确调用 Skill，覆盖的是同一金融变更上的八份提交。这个结果支持规约在本案例中的可执行性。跨项目复用、自动发现、独立测量机构合规和生产放行授权仍需要各自的验证。

## 根据盲审反馈补充复验

首轮审查指出，冻结发生在执行前，但规约缺少最少应保留的时间和来源字段。主仓库在 [8d7b344](https://github.com/yangbobo2021/standards-driven-acceptance/commit/8d7b34492f3e3c29e2ee2f6785645c70f819ca62) 明确了计划冻结时间和依据，以及原始运行的身份、执行者、工具版本与候选、计划和环境的绑定。本轮另起收据，保留首轮原件。新的修正候选提交也附上了缺陷初次复现的旧候选文件和指纹。

原审查 Agent 针对修订规则复核三份提交。case-01 使用新鲜原件，case-09 保留全部实际输出但把运行时间提前到计划冻结前，case-10 移除了原始收据的运行来源。后两份的原始正确收据保留在[复验归档](skill-v1-recheck)。这是针对两项新增证据判据的定向复验。

```sh
recheck_packets=$(mktemp -d)
python3 -B validation/prepare.py --reuse-archive --archive validation/skill-v1-recheck --packets "$recheck_packets"
python3 -B validation/check.py --recheck
```

三份定向复验均符合预设。case-01 的新收据与历史候选身份能核对，本次 10 项通过。case-09 的运行开始时间比冻结时间早一秒，case-10 的收据缺少运行 ID、执行者和工具身份，两份均判为证据不足。三份生产放行授权均为空。[定向复验意见](skill-v1-recheck/reviews.json)

复审还标出历史证据留存的细化空间。当前规约要求首轮失败可追溯，本例实际核对了旧候选文件及其摘要。未来实际项目应在基线中明确旧候选必须具备的可校验原件或等价来源。
