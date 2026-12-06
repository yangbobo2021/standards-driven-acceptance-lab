# 复跑冻结前盲测与独立接手

使用干净检出的正式 SKILL `cf71827ab5b2b3435fd67e5c9f7a660dd29b1225`、Python 3 和已登录的 Codex CLI。盲审和接手用独立的临时会话，使用 `gpt-6.2-sol` medium，工具关闭。脚本只传入该轮案卷或原样反馈，并保存实际提示、答复、会话身份及提示摘要。重跑模型属于新试验，可能得到不同回答。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B prefreeze-blind-recheck/run_trial.py "$skill" "$out/initial"
python3 -B prefreeze-blind-recheck/followup.py "$skill" "$out/initial" "$out/followup"
python3 -B prefreeze-blind-recheck/qualify_control.py "$skill" "$out/qualified-control"
```

初审和接手结果可能阻断后续步骤。`followup.py` 重放记录里那次给出明确子路径的馆藏反馈。完整复现一轮新盲测时，若响应不同，需先核实归一化前提仍满足。`--resume-scanner` 只在修正对照的最后回应已经存档且扫描回放未创建任何目录时使用，避免重新向模型发送已完成案卷。

使用已归档材料复算时，不再开启模型会话。复核会重跑本地草案探针及定向技术校验原件，并检查每次会话收到的材料。

```sh
root=prefreeze-blind-recheck
python3 -B "$root/run_trial.py" "$skill" "$root/runs" --verify-only
python3 -B "$root/followup.py" "$skill" "$root/runs" "$root/followup-runs" --verify-only
python3 -B "$root/qualify_control.py" "$skill" "$root/qualified-control" --verify-only
```

首轮的产品、计划、义务和评分口径分别位于 `packets`、`oracle.json` 与 `DESIGN.md`。`runs` 原样保留首轮结果，包括接手被阻断的记录。`followup-runs` 保存不重复模型会话的馆藏规范化重放、独立模拟批准、冻结、同次原件，以及对字幕初稿覆盖缺口的复核。`qualified-control` 存放最后一次独立正对照校准。定向正式复验只针对新增的馆藏检查。
