# 复跑与复算

从实验仓库根目录执行。正式 SKILL 使用 `98f9e95ecf1b706363c3024749ec3666cbd03e27`。使用 Python、Node 25.5.0、Chrome for Testing 149.0.7827.55 和可调用 gpt-6.2-sol 的 Codex CLI。原案例和 W5 候选由本实验仓库提供，浏览器仅访问本地文件。所有角色和批准均为合成实验角色。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-repair
python3 -B booking-repair-handoff/handoff.py "$skill" "$out"
python3 -B booking-repair-handoff/close_cases.py "$skill" "$out"
python3 -B review-originals-recheck/legacy.py "$skill" "$out"
python3 -B booking-repair-handoff/audit.py "$out" --skill "$skill"
```

`close_cases.py` 遇到已保存的正式执行收据先重核原件，再恢复余下流程。保持原审查、原案卷和原运行字节。用例的 `submission` 存本轮计划、指令和回执；`historical-run` 保留复用来源；`release` 含正式校验材料。会话记录保存实际输入、原答复和元数据。

复核公开归档时不需启动浏览器或模型。

```sh
python3 -B booking-repair-handoff/audit.py booking-repair-handoff/runs
```

加 `--skill` 还会再次运行两案正式放行门槛，在临时目录生成核验快照。时间戳和模型表述会变化，历史归档保留原貌。
