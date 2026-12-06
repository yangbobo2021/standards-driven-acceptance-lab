# 复跑预约逐条件放行

在独立实验仓库根目录执行。SKILL 使用干净检出的 `30804100e4405764af04ea7205f37b15b32214f3`。全程从公开归档的旧实验读取候选与证据，只依赖 Python。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-binding
python3 -B booking-release-binding/replay.py "$skill" "$out"
python3 -B booking-release-binding/compatibility.py "$skill" "$out"
python3 -B booking-release-binding/audit.py "$out"
```

单独核对固定归档。

```sh
python3 -B booking-release-binding/audit.py booking-release-binding/runs
```

各案的 `submission` 内保留执行指令、冻结、送审记录和同次原件。独立执行批准位于送审根外的 `run-approvals`，发布用的独立批准在同级。每份 `result.json` 保留正式退出码、阻断位置和恢复结果。`previous-scope-checks.json` 核对旧案在批准范围检查中的行为。恢复和 scope 检查使用临时目录，不修改旧实验档案。合格快照仅用于核验，不部署。
