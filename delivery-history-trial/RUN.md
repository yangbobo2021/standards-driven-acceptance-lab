# 运行与复算

主试验固定 SKILL 89918d67acae6288b25cee618011cb428caeb417。首次开跑前的主要实验脚本及样本冻结于实验仓库提交 9c96f30。后续新增对照独立标记，无须重写主试验原始记录。使用 Python 3、Node 25（内置 WebSocket）、本机 Chrome、Playwright 缓存中的 Chrome for Testing，以及支持 gpt-6.2-sol 的 Codex CLI。主流程中的候选和数据为合成，实际运行限制在本机。实验当前档案位于 runs。

从本目录执行，先生成独立目录。

```sh
lifecycle_run=$(mktemp -d)
skill_checkout=/absolute/path/to/standards-driven-acceptance
python3 -B run.py "$skill_checkout" "$lifecycle_run"
python3 -B audit.py "$lifecycle_run" "$lifecycle_run/audit.json"
python3 -B controls.py "$lifecycle_run" "$skill_checkout"
python3 -B diagnostics.py "$lifecycle_run" "$skill_checkout"
python3 -B ledger_diagnostic.py "$lifecycle_run" "$skill_checkout"
python3 -B download_diagnostic.py "$lifecycle_run"
python3 -B close_diagnostics.py "$lifecycle_run" "$skill_checkout"
```

只从已有档案复算，无须模型、浏览器或联网。

```sh
scratch_report=$(mktemp -d)
python3 -B audit.py runs "$scratch_report/audit.json"
cmp runs/audit.json "$scratch_report/audit.json"
```

每个初始审查和复验都有输入、结构化原始回复和会话摘要。通过候选名可进入 records/ 下的运行原件、计划下达实际执行日志、补件日志和阶段索引。原始 HTTP 时延、浏览器完整版本和模型措辞可能随环境或会话改变。固定审查输入的乱序复核比较的是原件和决策语义。

另外复跑了 Skill 本身的既有正式放行校验回归，可从实验仓库根目录执行。

```sh
formal_recheck=$(mktemp -d)
python3 -B release-quality-recheck/official-integration/recheck.py "$skill_checkout" "$formal_recheck/results.json"
```

连续开发主试验使用只允许通过技术与授权判定并校验字节后启动的本地实验门槛。正式 CLI 的覆盖以独立回归为准。
