# RCN-001 验收流程与复跑

按项目选择 JR/T 0364—2026，限定本地合成 CLI。首轮冻结 88 项并全部执行通过。独立复算和反例审查显示，首轮用例也会让原浮点阈值规则全通过，因此首轮判为证据不足。补四个精确为 ±0.10 且用浮点计算会越界的用例，重新冻结并全量执行。同一候选 92 项全部通过，审查结论为 `pass`，技术门槛满足。生产授权留空。

- **流程清楚。** 项目约定可直接命中配置。Skill 说明如何区分标准流程、项目值和 JSON 提交约定，也说明初轮即使全部通过，仍应尝试发现能逃过用例的错误实现。版本化保留原计划与复验后的放行记录可由现有字段衔接。
- **按项目自行选择。** 项目给出 Python CLI。用 Python 标准库编写执行器，保存原始输出及收据，以整数分冻结预期，再用有理数审查。用新建的本地工作目录及精简进程环境模拟项目规定的隔离执行。计划的命令、断言、收据及材料的详细子结构依项目补齐。同一实验执行者在规划、执行和审查阶段承担相应工作，审查程序独立复算并保留身份。
- **缺指引与恢复。** Skill 有提交字段表与质量判据，此拷贝未附可运行的校验器或收据示例。执行者因此编写执行、复算和反例程序。官方 PDF 首次下载超时且主机未安装 `pdftotext`，重取完整文件后使用系统 PDFKit 读取。来源记录含条款页码和原件摘要。
- **证据路径。** `round-1/acceptance/` 为首轮提交及判定。最终提交在 `acceptance/`。补证的原始输出、收据、旧计划摘要和四项浮点模拟值见 `acceptance/review/supplement.json`。具体阶段见 `run-summary.json`。

## 复跑与复核

在本文件所在目录运行下列命令。将 `scratch` 设为可写的本地临时目录，复跑写到暂存目录。原件由提交包保存。

```sh
scratch="$(mktemp -d)"
python3 -B acceptance/evidence/tools/run_plan.py --package acceptance --dest "$scratch/replay" --scratch "$scratch"
python3 -B acceptance/review/verify_submission.py acceptance
python3 -B acceptance/review/check_counterexamples.py acceptance
python3 -B round-1/acceptance/review/verify_submission.py round-1/acceptance
python3 -B round-1/acceptance/review/check_counterexamples.py round-1/acceptance
```

实际环境为 macOS 15.3.1 arm64 和 CPython 3.14.2。原始运行与最终复跑的退出码、stdout、stderr 和断言结果逐项一致。
