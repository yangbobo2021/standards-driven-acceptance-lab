# 复跑和核对

在独立实验仓库根目录执行。使用干净检出的 SKILL `30804100e4405764af04ea7205f37b15b32214f3`，需要 Python、带 WebSocket 的 Node 及 Chrome for Testing 149.0.7827.55。用的是仓库内的真实预约实验候选，浏览器只打开隔离目录里的字节副本。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-missing-original
python3 -B booking-missing-original/targeted.py "$skill" "$out"
python3 -B booking-missing-original/audit.py "$out" --skill "$skill"
```

如果取证失败且无可用执行收据，使用同一路径加 `--resume`。脚本把未完成的尝试另存，保留已通过案例，并仅重新安排缺失项。归档已有收据时脚本拒绝直接重跑，由使用者先核实其状态。

复核发布的归档时无需启动浏览器或模型。

```sh
python3 -B booking-missing-original/audit.py booking-missing-original/runs
```

加 `--skill` 可在隔离临时目录实际重跑各阶段放行校验，原归档不改写。查找只覆盖每案 `availability-policy.json` 中列出的目录。`new-execution` 保留被批准的精确动作及新运行原件，`pending`、`waiting-for-original`、`final` 对应三个正式送审阶段。退回的协议和收据仍留在 `attempts` 中。
