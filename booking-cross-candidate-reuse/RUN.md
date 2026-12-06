# 复跑和复算

在独立实验仓库根目录运行。使用 Python、支持 WebSocket 的 Node、原实验的 Chrome for Testing 149.0.7827.55，及干净检出的 SKILL `90f600d8b3bdf1735596eb8075fe80f045d0c136`。所有浏览器访问限定在本地预约候选。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-cross-candidate-reuse
python3 -B booking-cross-candidate-reuse/cross_candidate.py "$skill" "$out"
```

原件复算和放行回放无需浏览器。

```sh
python3 -B booking-cross-candidate-reuse/cross_candidate.py "$skill" booking-cross-candidate-reuse/runs --verify-only
```

兼容回归另需干净检出上一版 SKILL `c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6`，用它复现历史质量套件的审批格式边界。

```sh
before=/absolute/path/to/previous-standards-driven-acceptance
python3 -B booking-cross-candidate-reuse/compatibility.py "$skill" "$before" "$out"
```

`results.json` 保留十案正式脚本日志和退出码。`audit.json` 核对首轮键盘原件、新回执文件、批准冻结时序及隔离回放。`receipt-only/executions` 与 `keyboard-changed/executions` 各自存放对应制品的三次回执执行。`keyboard-changed/keyboard-diagnostic.json` 存放反例的额外真实键盘试跑。所有快照只用于本地校验。
