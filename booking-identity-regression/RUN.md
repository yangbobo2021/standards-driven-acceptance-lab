# 复跑与核对

从独立实验仓库根目录运行。将正式 SKILL 检出到干净的 `98f9e95ecf1b706363c3024749ec3666cbd03e27`。需要 Python、Node 25.5.0、两个本地 Chrome（149.0.7827.55 的 target 和 158.0.8127.108 的 legacy）和能启动 gpt-6.2-sol 的 Codex CLI。浏览器只读取仓库内的本地预约候选；每个键盘来源只实际采集一次。所有放行快照限本地隔离目录，不用于部署。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-identity
python3 -B booking-identity-regression/replay.py "$skill" "$out"
python3 -B booking-identity-regression/restore.py "$skill" "$out"
python3 -B booking-identity-regression/audit.py "$out"
```

只核对归档数据无须浏览器或新会话。

```sh
python3 -B booking-identity-regression/audit.py booking-identity-regression/runs
```

每个变体的 `release` 保留送审目录、根外批准、独立质量合同和待启动候选。`gates.json` 保留正式命令结果，`reconciliation.json` 是独立按原关闭记录对账。`restore.py` 在临时目录仅恢复受影响项并复跑正式门槛。`runs/sessions` 保留隔离新会话实际收到的输入、答复及调用元数据。具体反馈内容从答复逐份核对。
