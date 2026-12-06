# 复跑两条验收流程

在独立实验仓库根目录执行。正式 SKILL 使用干净检出的 `c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6`。需要 Python、支持 WebSocket 的 Node 和 Chrome for Testing 149.0.7827.55。浏览器只访问隔离目录内的本地预约候选。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-delivery-modes
python3 -B booking-delivery-modes/compare.py "$skill" "$out"
python3 -B booking-delivery-modes/verify.py "$skill" "$out"
```

复算发布的档案时无需启动浏览器。

```sh
python3 -B booking-delivery-modes/verify.py "$skill" booking-delivery-modes/runs
```

`tdd` 包含三次开发阶段记录和独立的正式运行。`standard` 从 `intake.json` 所列同一发布候选和项目条件开始。两条路径都有 `keyboard-only`、`wrong-receipt` 和 `final` 的送审包及门槛结果。通过时生成的快照仅用于核验。
