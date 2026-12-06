# 复跑与核对

从独立实验仓库根目录执行。使用 Python、Node 25.5.0 和 Chrome for Testing 149.0.7827.55。正式 SKILL 固定为干净检出的 `30804100e4405764af04ea7205f37b15b32214f3`。浏览器只打开隔离目录里的本地候选。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-tdd
python3 -B booking-tdd-acceptance/develop.py red "$out" --source-revision 805bf05
python3 -B booking-tdd-acceptance/develop.py green "$out" --source-revision 6bd62ba
python3 -B booking-tdd-acceptance/develop.py refactor "$out" --source-revision 190c5f2
python3 -B booking-tdd-acceptance/acceptance.py "$skill" "$out"
python3 -B booking-tdd-acceptance/audit.py "$skill" "$out"
```

对档案复核仅需要 Python、Node 和上述 SKILL，不打开浏览器。

```sh
python3 -B booking-tdd-acceptance/audit.py "$skill" booking-tdd-acceptance/runs
```

`runs/red`、`green`、`refactor` 分别保存候选、组件测试和真实开发下载。相同需求与测试贯穿三个阶段。`executions` 存放受控 CI 和正式回执的原始批准、冻结、运行与原件。`keyboard-only`、`controls` 与 `final` 保存实际送审材料。`audit.py` 将各案复制到临时目录复算正式放行，另验证引用后来当次审批的旧运行时间会被拒绝。这些快照限本地核验。
