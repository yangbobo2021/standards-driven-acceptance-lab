# 复跑和核对

从独立实验仓库根目录运行。正式 SKILL 为干净检出的 `30804100e4405764af04ea7205f37b15b32214f3`。使用 Python、Node 25.5.0 和 Chrome for Testing 149.0.7827.55。浏览器仅打开隔离目录的本地预约候选，实际键盘与下载取证均走正式执行门槛。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/booking-two-missing
python3 -B booking-two-missing/sequential.py "$skill" "$out"
python3 -B booking-two-missing/verify.py "$skill" "$out"
```

仅从归档复算时无需浏览器。

```sh
python3 -B booking-two-missing/verify.py "$skill" booking-two-missing/runs
```

`round-*/lookup.json` 为各轮搜索的文件清单核对结果，`pending` 是该轮开始的送审包，`waiting-for-original` 保留批准冻结后尚无新原件时的状态，`final` 是该轮补齐后的送审包。`new-execution` 留存单项批准、冻结、原始运行和取证。最终放行通过时生成的快照仅用于本地核验。单项复算复用生产绑定和质量函数，正式放行由完整 CLI 决定。
