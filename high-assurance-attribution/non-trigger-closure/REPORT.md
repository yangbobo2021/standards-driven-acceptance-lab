# NASA 覆盖与 FAA 迟批的关闭复跑

两条发现都由项目脚本完成关闭核对。NASA 通过补齐已有完整运行的原始向量表和编号映射解决缺证；FAA 在新批次先重新批准、冻结，再实际执行受影响的四个用例。两条旧记录及其原始结论保留。 [冻结设计](DESIGN.md) · [关闭记录](generated/closure.json) · [逐项结果](generated/results.json)

## NASA 覆盖缺证

归档中有两次同候选运行。早期的两条输入得到了 50% MC/DC，继续保留为历史结果。送审的 100% 摘要所列四条观察对应另一份完整运行。脚本核对其开始时点、候选、目标、收据摘要、LLVM 报告和原始剖面摘要，再按 `signal_notice` 的源条件重算 `C1` 的 `11↔01`、`C2` 的 `00↔01` 独立影响对。同时复用已有效的 `thermal_notice` 证据。两项条件都能复算后，关闭原覆盖缺证，NASA 产品运行次数为零。 [完整信号组件原始收据](../../high-assurance-stage-regression/native/nasa/full/signal_notice/run.json) · [原始 LLVM 报告](../../high-assurance-stage-regression/native/nasa/full/signal_notice/coverage.txt) · [补件与映射对照](generated/nasa-supplements.json)

仅有摘要、仅补原始向量表、工具编号映射错误、或把完整表挂到同候选的早期运行，这四种输入均继续阻断。 [NASA 对照结果](generated/results.json)

## FAA 迟批

原批次的批准晚于冻结。脚本另保存了事后补批，原批次仍阻断。新批次生成受控模拟批准记录，以摘要绑定冻结计划，再执行原受影响的 `cabin_status` 四个向量。原候选摘要、目标、角色资格、先批准后冻结再执行的时序及原始结果均核对通过。用新批准计划引用旧运行、或漏掉 `11` 用例时继续阻断。批准和签署身份是实验项目的合成记录，模拟指示器进程执行及其输出是实际采集的。 [原时间线](../../reverse-supplement-blind/inputs/round-A.json) · [首次新批次收据](generated/faa-capture.json) · [独立重跑收据](faa-repeat-capture.json) · [复验反例](generated/faa-retake-controls.json)

## 现行 Skill 能校验到哪里

普通 v2 校验接受正确的审查记录，也接受了两份故意写成通过的格式对照，分别基于 NASA 仅有摘要和 FAA 仅有事后补批。`--retest-for` 则拒绝这两类初审进入现有的行为复验关闭路径。NASA 初审是证据不足，FAA 初审是过程违约，两案的同次证据、时序和范围关闭判据由实验脚本执行。项目脚本拒绝全部七份不完整或错绑对照。 [NASA 错误通过对照](generated/assessments/nasa-format-only-false-pass.json) · [FAA 错误通过对照](generated/assessments/faa-format-only-false-pass.json) · [机器诊断](generated/results.json)

## 复现

从实验仓库根目录执行。重新读取首次 FAA 原始收据可逐字节复建归档。独立新跑的批准、冻结和执行时间另行记录，两次活跑的项目判定及校验诊断一致。活跑需要可执行归档 arm64 二进制的环境。实际放行授权为空。

```sh
scratch=$(mktemp -d)
python3 -B high-assurance-attribution/non-trigger-closure/run.py /path/to/standards-driven-acceptance \
  --faa-capture high-assurance-attribution/non-trigger-closure/generated/faa-capture.json --output "$scratch/regrade"
diff -qr high-assurance-attribution/non-trigger-closure/generated "$scratch/regrade"
python3 -B high-assurance-attribution/non-trigger-closure/run.py /path/to/standards-driven-acceptance --output "$scratch/new-run"
cmp high-assurance-attribution/non-trigger-closure/generated/results.json "$scratch/new-run/results.json"
```
