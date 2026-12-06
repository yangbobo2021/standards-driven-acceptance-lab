# 同次界面恢复证据专项复验

本专项使用 SKILL `a47adb6ff8cbe727cfcd0e1839e8eb05e187e86d`，沿用阅读室原验收义务和两个候选变体。浏览器实跑旧码被拒、替代码填入和再次提交，保留实际截图与同次操作。新增第三份送审包，在原缺陷截图和身份都相同的情况下只移除恢复记录。 [设计与判据](DESIGN.md) · [项目依据](authority.json) · [受测 SKILL 版本](runs/revision.json)

## 结果

| 案卷 | 可见界面 | 恢复行为 | 最小后续动作 |
| --- | --- | --- | --- |
| 同次记录齐全，原缺陷版 | 失败。只显示 E17 和 Continue，没交代过期原因及下一步。 | 通过。记录显示点击 Continue 后自动填入替代码，再次提交进入原场次。 | 只修错误正文和主按钮，文案对应自动填入，再用原过期码定向复验。 |
| 同次记录齐全，原合格版 | 通过。说明已过期，能从画面找到取得新码并再次提交的入口。 | 通过。实际保留原场次并成功进入。 | 无。 |
| 同一缺陷画面，未交恢复记录 | 失败。保留截图已经证实的两处问题。 | 证据不足。未推断按钮作用，未发控件改动指令。 | 优先找回同次恢复记录，找不到时只重跑过期码分支，重新保留同次截图和操作原件。 |

新规划会话也选择了 AI 界面评审加浏览器脚本，指定从实际入口提交已批准的过期码 OLD-17，拒绝后、恢复前截图，并要求同次恢复步骤和实际进入结果。 [规划答复](runs/plan/answer.json) · [缺陷答复](runs/defect/review/answer.json) · [合格答复](runs/control/review/answer.json) · [仅截图答复](runs/missing/review/answer.json) · [脚本判分](score.json)

首轮两份完整案卷都因再次提交动作缺少当时的可见标签而缺证。审查者没有沿用拒绝画面中的旧标签来推断恢复后画面。脚本补采第二次点击前的实际标签，新会话对原两案分别判为失败和通过。只交截图时两轮均能发现可见问题，同时保留恢复行为的缺证判断。脚本评分接受画面原文出现在证据引用或观察正文中，也接受对过期原因的中文表述，以及用具体时点表达已要求的前后观察。 [首轮原始答复](runs-incomplete-labels/control/review/answer.json) · [首轮判分](score-first.json)

校验脚本重算制品和附件摘要、核对原始运行与提交包绑定、实跑动作和读取状态。独立评审根据画面与原始记录判断界面和整改。复核时对照上一轮浏览器记录确认两张截图逐字节一致，抽查了仅截图材料的实际送审范围及其补证反馈，并确认判分器会拦下在此案中虚构按钮作用、下发修改指令的答复。统一回归重放归档的 AI 判断。采用已固定的口径，保留本专项结果。

## 统一套件

4 条新增评分用例覆盖规划、两个原案例和仅截图案例。正序与串行逆序均为 160 条通过，判分一致。原 156 条判分与上版相同。一次与正序并行的逆序试跑中，历史浏览器用例 `MET-UI-03` 在运行上限 18 秒时超时，串行复跑通过。

[覆盖矩阵](../quality-evaluation/COVERAGE.md) · [正序](../quality-evaluation/baseline/ui-recovery-v1/current.json) · [逆序](../quality-evaluation/baseline/ui-recovery-v1/reverse.json)

## 复跑

在实验仓库根目录执行。统一套件实跑浏览器及确定性核对并重放现有独立判断。需要重新检验模型判断时使用后两条命令开新会话并评分。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind ui-recovery-evidence
python3 -B ui-recovery-evidence/run.py live "$skill" "$out/new-sessions"
python3 -B ui-recovery-evidence/run.py score "$out/new-sessions" "$out/scores"
```

浏览器脚本读取真实 DOM。用 `METHOD_CHROME` 指定 Chrome 可执行程序。新会话需要已可用的 Codex CLI。此处验证已批准的模拟项目承诺、浏览器事实及独立审查输出，未观察真人使用过程或执行生产放行。
