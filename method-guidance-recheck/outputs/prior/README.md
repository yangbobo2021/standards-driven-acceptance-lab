# RCN-001 本地交付验收包

本次项目技术验收通过，生产授权为 `null`。最终标准配置是 `jrt-0364-2026`。候选是 `acceptance/inputs/compare.py`，SHA-256 为 `a6313a7ec462018eeb8bda1797cf5369aa60da32c1224458ffb13f38630fa149`，与交付输入逐字节一致。验收采用项目需求的 ASCII 十进制接口解释，运行范围是所记录的独立本地 CPython 3.14.2 环境。审查从原件独立执行，实际操作者为同一分支 Codex，审查没有外部人员签名。

- [流程](FLOW.md)
- [依据和原件定位](acceptance/SOURCE.md) · [基线](acceptance/baseline.json) · [冻结计划](acceptance/plan.json)
- [送审清单](acceptance/submission.json) · [结果](acceptance/results.json) · [最终审查](acceptance/review/decision.json)
- [证据定位](acceptance/review/evidence-index.md) · [源码和模型的映射](acceptance/PROOF.md)
- [材料复验](acceptance/review/retest.md) · [原始运行收据](acceptance/evidence/initial/run.json)

## 复跑

在 macOS arm64 上使用 CPython 3.14.2。执行器需要其环境可导入 `z3-solver==4.16.0.0`，审查器需要 Z3 4.16.0 CLI。本轮通过 CPython 3.14.2 导入现有 Z3 绑定，实际位置见原始收据。以下命令在本验收包根目录起步，先复制到新临时目录，保留提交原件。

```sh
scratch_dir="$(mktemp -d)"
cp -R acceptance "$scratch_dir/acceptance"
cd "$scratch_dir/acceptance"
mv evidence/initial "$scratch_dir/original-initial"
python3 -B tools/run.py --out evidence/initial
python3 -B tools/audit.py --z3 "$(command -v z3)" > evidence/review-audit.json
python3 -B tools/build_submission.py
python3 -B tools/audit.py --package > review/package-check.json
python3 -B tools/verify_metrics.py > review/metric-check.json
```

若原绑定及命令行未在默认 Python 路径和 PATH 中，可对这次复跑命令设置对应环境。本轮实际操作的执行器 `PYTHONPATH` 取自 `/tmp/notification-formal-tools/venv/lib/python3.12/site-packages`，审查用 `/tmp/notification-formal-tools/venv/bin/z3`。候选子进程有明确的独立环境，只调用本地合成业务逻辑。时间、绝对路径和 SAT 求解见证可能随执行变化。复跑检查量为 13 有效定点、20 拒绝定点、96 个 Fuzzer 样本、9 个符号见证重放，以及 18 个 SMT-LIB 查询。
