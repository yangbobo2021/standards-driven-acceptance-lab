# 复跑与核对

在独立实验仓库根目录执行。Skill 版本见 [本轮固定输入](runs/metadata.json)，正式验收仓库使用该提交的干净检出。需要 Python、Node 25.5.0（内置 WebSocket）、Chrome for Testing 149.0.7827.55，以及可实际启动 gpt-6.2-sol 的 Codex CLI。历史原件从仓库里的上一轮归档读取，真下载只访问仓库里的本地 W5 文件。

```sh
skill=/absolute/path/to/standards-driven-acceptance
replay=$(mktemp -d)/review-originals
python3 -B review-originals-recheck/recheck.py "$skill" "$replay"
python3 -B review-originals-recheck/blind_controls.py "$skill" "$replay"
python3 -B review-originals-recheck/legacy.py "$skill" "$replay"
python3 -B review-originals-recheck/audit.py "$replay" --skill "$skill"
```

只复核已发布的档案时使用下列命令。带上 `--skill` 可实际再次运行官方只读校验，核对候选摘要和已送审的执行原件。无此参数时从归档字节及会话输入复算。两者均可生成相同的 `audit.json`。

```sh
python3 -B review-originals-recheck/audit.py review-originals-recheck/runs
```

每份 `*.input.json` 是对应新会话实际收到的材料，答复和工具使用元数据同目录。原件和执行门槛副本按案例或隔离反例存放。W5 原文件来自浏览器下载目录的文件复制，其索引内另保留可逐字节检查的 Base64 和供阅读的预览。模型只读会话收到的是索引和同一份原始字节的文本表示。公开实验受控记录中的身份是实验角色。

主要会话指令重申了使用脚本结果及实际原件的本轮检查任务。额外的 `skill-only` 会话使用完全相同的材料和既有角色任务，仅加载新版 Skill，不加该提醒。新运行的纳秒值、原件摘要和模型措辞会随运行变化。预期候选行为、约束及禁止实际执行条件见 [设计](DESIGN.md)。
