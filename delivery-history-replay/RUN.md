# 复跑和独立复算

在实验仓库根目录执行。使用现行 Skill 70a111ab1f34bbbb43e3733efe5a2b43e0ccbdfe，同时需要 Skill Git 仓库中可读取旧提交 89918d67acae6288b25cee618011cb428caeb417。运行依赖 Python、Node 本地 WebSocket、两套 Chrome 与可调用 gpt-6.2-sol 的 Codex CLI。项目运行均在本地，使用原实验候选。归档本轮用 Python 3.14.2、Node 25.5.0 和 Codex CLI 0.171.0-alpha.13.2。浏览器实测版本见各次原件，legacy 为 Chrome 158.0.8127.108，target 为 Chrome for Testing 149.0.7827.55。

```sh
replay_dir=$(mktemp -d)
skill=/absolute/path/to/standards-driven-acceptance
python3 -B delivery-history-replay/run.py "$skill" "$replay_dir"
python3 -B delivery-history-replay/controls.py "$skill" "$replay_dir"
python3 -B delivery-history-replay/diagnostics.py "$skill" "$replay_dir" matched-w1
python3 -B delivery-history-replay/diagnostics.py "$skill" "$replay_dir" environment
python3 -B delivery-history-replay/audit.py "$replay_dir"
```

三个项目在独立时间线上并行。每个里程碑的规划、审查和末轮接手各用独立会话。结果包含实际会话输入和原始答复，原件按内容摘要和位置与答复对账。重新运行模型可能产生不同表述。只核对已有档案时直接运行下面的命令。

```sh
python3 -B delivery-history-replay/audit.py delivery-history-replay/runs
```

如果中断，可用原命令加 `--resume`。它按原材料核对已完成节点并保留已运行的原件。如果有节点已执行但尚未完成审查，命令会停在该节点，避免重复运行。

新测试的动作由冻结合成项目矩阵及独立来源控制。历史收据保留原始日期，不重新算作新授权调用。原案档案先前已生成，在本次只读。若要复核旧版本的基线，从原案的 stages.json 查看各轮计划、判定、实际执行和手工追证。
