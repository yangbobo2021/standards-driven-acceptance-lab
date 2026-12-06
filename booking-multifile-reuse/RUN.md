# 复跑多文件预约实验

使用干净检出的 SKILL `90f600d8b3bdf1735596eb8075fe80f045d0c136`。真实浏览器执行需要 Python、支持 WebSocket 的 Node 和 Chrome for Testing 149.0.7827.55。测试从本机 HTTP 服务器加载已核对的制品文件。浏览器下载在隔离目录完成。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-multifile-reuse
python3 -B booking-multifile-reuse/multifile.py "$skill" "$out"
```

从归档原件复算时仅调用正式和试验放行脚本，无需浏览器。

```sh
python3 -B booking-multifile-reuse/multifile.py "$skill" booking-multifile-reuse/runs --verify-only
```

[试验入口](trial_gate.py)只替换独立 Python 进程中的影响验证方法与其质量合同核对，复用正式 CLI 的其余检查。`runs/candidates` 保留实际制品及清单。各案例的 `release` 保留审批、质量合同和送审原件，`executions` 保留许可和真实执行。`results.json` 保留两种门槛的退出码与原始诊断，`audit.json` 保留从归档原件计算的执行次数、按键影响与找回清单的结果。试验快照只用于核查输出。
