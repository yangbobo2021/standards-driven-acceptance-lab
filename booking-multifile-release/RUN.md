# 复跑正式多文件放行

在独立实验仓库根目录执行。使用干净检出的正式 SKILL `cf71827ab5b2b3435fd67e5c9f7a660dd29b1225`、Python、支持 WebSocket 的 Node 和 Chrome for Testing 149.0.7827.55。浏览器只从本地服务器读取已核对的制品文件。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-multifile-release
python3 -B booking-multifile-release/formal_replay.py "$skill" "$out"
```

只使用归档原件复算时，不会调用浏览器。

```sh
python3 -B booking-multifile-release/formal_replay.py "$skill" booking-multifile-release/runs --verify-only
```

`runs/results.json` 是七案实测的正式退出码和诊断原文。`runs/audit.json` 包含新旧材料放行复算、找回清单的控制、当前和首轮键盘原件核对与附加三案。各案 `executions` 留存实际批准、事前冻结、运行和回执文件。`release` 保留逐条件批准、质量合同、原件与待启动文件。合格快照用于核对，未部署到生产环境。原单 HTML 十案的无浏览器兼容结果保存在 `runs/single-html-compatibility.json`。
