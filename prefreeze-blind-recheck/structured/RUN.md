# 复跑结构化整改定位

在本实验仓库根目录运行。准备干净检出的 SKILL `234501bfd0b784d5b75b44e708a10fe017058fd2`。从归档重算需要 Python 3，新实验需要已登录的 Codex CLI。

```sh
skill=/absolute/path/to/standards-driven-acceptance
trial=prefreeze-blind-recheck/structured
python3 -B "$trial/run.py" "$skill" "$trial/results" --verify-only
out=$(mktemp -d)
python3 -B "$trial/run.py" "$skill" "$out/new-run"
```

第一条命令重跑草案探针、定位预检及馆藏隔离故障对照，重放定向放行校验，并对照两个案卷的提示、独立会话答复和原始记录重算结论。首次计算通过时生成的审批、冻结和原件仍保留归档。第二条命令另开会话，输出目录全新，同一判据下可能得到不同答复。

早期两轮用各自实验提交中的入口和指定的 SKILL，输出目录参数指向本版的归档目录，再加 `--verify-only`。

| 归档目录 | 实验提交 | SKILL 提交 |
| --- | --- | --- |
| `first-results` | `dcb86227aca9950fde113ec29d5e3d0fe034377e` | `9ef810128e72d12d48742968b301271de4fa12f8` |
| `second-results` | `b89f3b9f4cb83439a11c247fbcfd33a2b0512e54` | `abb09bd7400339e4599f7cd4f198d3d3eae6a770` |
