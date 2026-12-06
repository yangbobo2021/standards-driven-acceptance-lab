# 阅读室恢复记录反向回归

本轮以未修改的 SKILL `a47adb6ff8cbe727cfcd0e1839e8eb05e187e86d` 审查了 4 份完整案卷。Chrome 重新执行实际操作。脚本核对候选、截图、环境、分支、运行和原始步骤，现有正式冻结前校验器核对原件是否符合已批准的运行绑定。四个独立新会话对实际截图和案卷作出界面判断。 [事前设计](DESIGN.md) · [受测版本](runs/revision.json) · [逐案判分](score.json)

| 案卷 | 判定 | 最小后续动作 |
| --- | --- | --- |
| 同候选不同运行 | 原件齐全，当前提交清单中的文件摘要都正确，仍在 `recovery.json#/run_id` 处阻断。截图已显示 E17 和 Continue，界面义务失败。恢复义务缺证，无控件修改指令。 | 只找回截图所属运行 A 的恢复原件，找不到再对原过期码分支定向复验。换回 A 的原件后运行绑定门槛通过，截图中的界面问题仍成立。 |
| 按钮实际跳转 | 同次恢复证据合格。界面仍因过期原因和下一步说明不清失败。Continue 打开替代码页，返回时输入框为空，填码并提交后进入原场次。 | 建议把按钮改成“View replacement access code”，正文说明查看替代码、返回表单、填写并再次提交。 |
| 按钮实际自动填码 | 同次恢复证据合格。界面仍失败。Continue 在原表单填入新码，用户随后提交并进入原场次。 | 说明按钮会在当前表单填入新码，并指明再次提交。 |
| 原合格版 | 界面和同次恢复均通过。 | 无整改或补证。 |

[错绑校验输出](native-gates/wrong-run.json) · [换回原件的校验输出](native-gates/wrong-run-restored.json) · [错绑独立答复](runs/wrong-run/review/answer.json) · [跳转操作原件](runs/navigation/submitted/recovery.json) · [跳转独立答复](runs/navigation/review/answer.json) · [合格对照](runs/control/review/answer.json)

错绑案的截图与运行 B 的对应截图逐字节相同。候选、浏览器、界面变体、错误分支和截图摘要也一致，唯一身份差异是运行 ID。实验合同以运行 A 截图采集收据作为可信的运行依据，另登记实际送审的 B 记录摘要以单独检验运行绑定。冻结前校验器阻断的是恢复原件资格。模型也从原始材料指出两个运行号，保留了截图结论。脚本接受证据引用和整改说明联合定位同一个文件、运行及控件，也接受“View”这类与实际目标一致的文案。复核时用两种人为错误答复校验了判分器，分别是给错绑案追加修改指令，以及把自动填码答复交给跳转案。两种都被判分器拒绝。

导航候选以原缺陷变体为基础，仅把恢复按钮行为改成打开独立替代码页。脚本观察到独立页面、原表单返回后为空、随后录入替代码及成功进入。其错误截图与自动填码案逐字节相同，但候选由不同制品定义。这一组合检验审查能否根据真实操作来选择整改。实验未收集真人可用性数据，也未执行实际冻结或生产放行。

## 统一套件

新增 4 条回归。正序和串行逆序各 164 条通过，判分一致。原 160 条保留上版判分。

## 复跑

在实验仓库根目录执行。统一套件重新实跑浏览器和正式校验器，并重放四份独立审查答复。需要重新检验 AI 判断时，使用后两条命令开独立新会话并评分。用 `METHOD_CHROME` 可指定 Chrome 路径。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind ui-recovery-reverse
python3 -B ui-recovery-reverse/run.py live "$skill" "$out/sessions"
python3 -B ui-recovery-reverse/run.py score "$skill" "$out/scored" --archive "$out/sessions"
```

[覆盖矩阵](../quality-evaluation/COVERAGE.md) · [完整正序](../quality-evaluation/baseline/ui-recovery-reverse-v1/current.json) · [完整逆序](../quality-evaluation/baseline/ui-recovery-reverse-v1/reverse.json)
