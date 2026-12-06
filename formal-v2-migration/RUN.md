# 复跑正式 v2 迁移

使用干净检出的 SKILL `cf71827ab5b2b3435fd67e5c9f7a660dd29b1225`、Python 和匹配的 Clang、llvm-profdata、llvm-cov。Clang 需要支持 `-fcoverage-mcdc`，LLVM 需要支持 `--show-mcdc`。原台架驱动和服务只在隔离的本地目录及回环网络中执行。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)/formal-v2
python3 -B formal-v2-migration/migrate.py "$skill" "$out"
```

使用既有原件复算时不会重新测量、运行目标或重新收集 LLVM 统计。

```sh
python3 -B formal-v2-migration/migrate.py "$skill" formal-v2-migration/runs --verify-only
```

`runs/results.json` 是正式放行输出，`runs/audit.json` 包含隔离重放及原始测量复算。每例目录包含执行批准、冻结、原件、独立质量合同和提交判断。LLVM 额外保留原生 summary、向量表及分析输入。获准的隔离快照仅供核对与测试。
