# 复跑预约迭代交付

从独立实验仓库根目录执行。正式 SKILL 一律使用干净检出的 `c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6`。首次通过包来自 `bdbab43607b53d7513d95cdabcfee9cf192a0df2`。完整复跑需要 Python、支持 WebSocket 的 Node 和上一轮所用的 Chrome for Testing 149.0.7827.55。浏览器只访问隔离的本地预约文件。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-iteration-delivery
python3 -B booking-iteration-delivery/iteration.py "$skill" "$out"
python3 -B booking-iteration-delivery/verify.py "$skill" "$out"
```

从归档原件复算，无需运行浏览器或再次执行产品测试。

```sh
python3 -B booking-iteration-delivery/verify.py "$skill" booking-iteration-delivery/runs
```

`development` 保存红、绿灯的候选、用例和原始 TAP 输出。`intake.json` 与 `impact-review.json` 保存本轮普通验收的受理范围。`executions` 按预约样例和键盘条件记录独立批准、冻结和运行原件。编号目录保存实际送审包和正式校验退出日志。`results.json` 汇总执行，`audit.json` 汇总原件复算、隔离放行复跑与恢复对照。通过包下的部署快照仅用于验证。
