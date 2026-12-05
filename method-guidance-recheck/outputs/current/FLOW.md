# RCN-001 本地交付验收

**技术验收通过**。三条项目义务和两项实验全域目标均满足。最终 7/7 个冻结检查组有效执行并通过，实际生产授权为空。主件为 [审查决定](acceptance/review/decision.json)、[送审包](acceptance/submission.json) 和 [证据索引](acceptance/review/evidence-index.md)。

| 阶段 | 实际工作与决定 |
|---|---|
| 需求及计划 | 由原始 PDF 核对 JR/T 0364—2026 的项目级流程、证据、材料和度量。用项目业务规则定义可见结果及全域目标；金额语法按 ASCII 解释，含前导零和负零。冻结 7 组检查以及设计复核。 |
| 定点与生成式运行 | 原样候选的真实 CLI 通过定点 35/35，生成式 120/120。阶段一先留存证据不足决定，原因是有限采样无法说明全域差额/阈值和接受/拒绝语法。 |
| 补证 | Z3 4.16.0.0 的六个违约查询均为 UNSAT。语法 DFA 穷尽 99 个状态对及 396 条转移，没有对称差。四个守卫分区与实际 CLI 见证对应。通用符号执行对本程序的简单可达分支未引入新增证据。 |
| 送审 | 审查从冻结判据、原始 stdout/退出码和 SMT-LIB 复算，闭合前一轮两项全域缺口。技术复核由同一执行代理承担；项目真实签署与生产授权仍空。 |

实际摩擦发生在标准抽取和证据定位。`pdftotext` 不在可执行路径，改用本地 `pypdf` 抽取原文，再按 PDF 页引用。主机原 `C.UTF-8` 使 `shasum` 失败，固定 `LC_ALL=C` 复取哈希。首次冻结后发现源码对应的行号偏移，正式执行前更正为 v2，保留未执行的 v1 和有变的两份材料。Z3 已安装在 Python 3.12 环境，复用其本地包并以和候选同版的 CPython 3.14.2 运行证明工具。执行使用最小子进程环境和纯合成数据。

## 复跑

从该包的 `acceptance/` 目录运行，证据写入新的目录，原始运行收据维持历史归属。依赖为 CPython 3.14.2 与已安装的 `z3-solver==4.16.0.0`。原环境的实际版本和命令可从三份执行收据查看。命令中 `python3` 应选到能导入该版本 Z3 的环境。

```sh
replay_dir="$(mktemp -d)"
python3 -B tools/run_cases.py point "$replay_dir"
python3 -B tools/run_cases.py fuzz "$replay_dir"
python3 -B tools/prove.py "$replay_dir" "$replay_dir"
python3 -B tools/review_raw.py "$replay_dir" --formal
```

预期 CLI 行为记录 155 条，35/35 定点和 120/120 生成式通过；最终复算 7/7，并报告六次 UNSAT、99/396 的语法状态/转移计数及四个守卫分区。此保证绑定本地候选、声明语法和 CPython 运行时，并以上述合成 CLI 场景为验收范围。
