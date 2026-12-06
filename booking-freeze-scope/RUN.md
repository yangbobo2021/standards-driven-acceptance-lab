# 复跑与独立复算

在实验仓库根目录执行。使用干净的 SKILL 提交 `38aa2414034eb0b0c9e5a9cb599cc96f5ad5ce7e`。本次用 Python 3.14.2、Node 25.5.0、Chrome for Testing 149.0.7827.55、Codex CLI 和 gpt-6.2-sol。预约候选沿用仓库里的 W5。浏览器只访问本地候选。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-freeze
python3 -B booking-freeze-scope/replay.py "$skill" "$out"
python3 -B booking-freeze-scope/audit.py "$out" --skill "$skill"
```

直接核对已发布记录，无需浏览器和模型。

```sh
python3 -B booking-freeze-scope/audit.py booking-freeze-scope/runs
```

附加 `--skill` 可从已归档的审批、计划、真实文件和当前待启动候选重新运行正式放行检查，快照写入临时目录。报告里的反馈实用性另对照每份原答复，脚本复算判定、原件和低层可观察结果。 `runs/sessions` 保存各场新会话实际收到的输入、原答复和元数据。用例的 `submission` 保存原始冻结、下载及运行；`release` 保存送正式校验器的材料及允许生成的本地快照。
