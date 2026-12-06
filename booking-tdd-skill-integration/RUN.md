# 复跑与复核

在独立实验仓库根目录执行。SKILL 使用干净检出的 `c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6`。需要 Python、Node 25.5.0 和 Chrome for Testing 149.0.7827.55。浏览器只打开隔离目录里的本地预约候选。

```sh
skill=/absolute/path/to/standards-driven-acceptance
revision=c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6
out=$(mktemp -d)/booking-tdd-integration
python3 -B booking-tdd-acceptance/develop.py red "$out" --source-revision 805bf05
python3 -B booking-tdd-acceptance/develop.py green "$out" --source-revision 6bd62ba
python3 -B booking-tdd-acceptance/develop.py refactor "$out" --source-revision 190c5f2
python3 -B booking-tdd-acceptance/acceptance.py "$skill" "$out" --skill-revision "$revision"
python3 -B booking-tdd-acceptance/audit.py "$skill" "$out"
```

已有归档复核不启动浏览器。

```sh
python3 -B booking-tdd-acceptance/audit.py "$skill" booking-tdd-skill-integration/runs
```

运行时间与运行编号随实际执行变化。放行对照在临时目录复算，保留送审包的历史身份与字节。事后批准对照的结果在 `runs/audit.json`，其余正式门槛结果在 `runs/acceptance.json`。
