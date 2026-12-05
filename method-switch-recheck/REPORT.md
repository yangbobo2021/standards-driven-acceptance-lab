# 对账语法求解超时后，换方法与证据复用的实测

用同一 RCN-001 候选、原项目及已验收的全域实验义务，按 [新版 Skill](https://github.com/yangbobo2021/standards-driven-acceptance/blob/c122d3011083a6437e8e101caa6e0b98e6f73fb2/references/verification-methods.md) 完成初审、换法和两套复审。先固定[范围与判据](DESIGN.md)，再执行原查询。原查询、旧测试和原证明均保留其原始身份。[证据索引](outputs/evidence-index.md)

## 实际结果

| 阶段 | 实测 | 技术决定 |
|---|---|---|
| 原语法求解 | 运行相同 SMT-LIB 字节，Z3 4.16.0，配置 6 秒预算、随机种子 0。实际约 **6.06 秒**返回 `unknown`，原因为 `timeout`。原业务测试和算术证据仍可用。 | 全域语法义务缺证，`insufficient_evidence` / `blocked`。[求解记录](outputs/solver-observation.json) · [初审决定](outputs/assessment-before-switch.json) |
| 换成有限自动机，限制展开 | 真实运行最多展开 **6 个状态对、30 条转移**。已检查部分没有接受性差异，仍有 **2 个状态对**等待展开。 | 相同义务仍缺证，`insufficient_evidence` / `blocked`。[限额证书](outputs/dfa-partial.json) · [阻断决定](outputs/assessment-partial.json) |
| 同一方法完整取证 | 穷尽 **18 个可达状态对、90 条转移**，前沿为零，全部接受性相同。结合原来的四类守卫及实际见证，关闭同一全域语法与拒绝义务。 | `pass` / `eligible`。实际生产授权为空。[完整证书](outputs/dfa-complete.json) · [最终决定](outputs/assessment-complete.json) |

[换法计划](outputs/plan-switch.json)是在原查询完成并记录初审后冻结的。候选、语法判据和声明范围保持一致。在这个实验中，换方法只需要补齐语言等价。四类拒绝路径与原 CLI 见证仍属于同一候选。紧缩 DFA 使用的状态表示与上轮试验的前缀机不同，状态数可以不同。两份证明都用完整的可达闭包覆盖声明的语法。[源码和模型对应](MODEL.md)

## 复用与复核

本轮重新核对了 **35 条定点记录、120 条生成式记录、6 项算术 UNSAT 结果**，并核对候选、冻结计划、原始收据、数值模型和环境。保留四类 guard 的实际见证，原证明包中既有的词法结论及依赖该结论的整条通过判定未纳入本轮语法门槛。新增 **0 次候选 CLI 执行，0 次算术 SMT 求解**。自动机前沿证书与原有 155 条 CLI 记录进行了对应核对。[复用核查](outputs/reuse-audit.json) · [复核汇总](verification.json)

限额分支使用实际中止的遍历。审查复算已提供的状态、接受性和出边，并确认仍有未展开的后继。这个分支的判断只依据自己的证书，闭包证书稍后才生成。完整分支使用同样的门槛，区分了「暂未看到差异」和「已核实整个范围」。结论适用于此次试验定义的全域语法目标与本地 CLI 环境。

## 复跑

从实验仓库根目录执行。复核绑定原项目的 macOS ARM64、CPython 3.14.2 和 Decimal 环境。重跑原查询还需安装 Z3 Python 包 4.16.0.0，约束来自 [原方法实验](../method-selection/requirements.txt)。本轮求解子进程在 macOS 禁网隔离中运行。脚本记录最长 30 秒的外层进程限制及求解器自己的 6 秒限制。两个自动机分支使用 Python 标准库。

```sh
python3.14 -B method-switch-recheck/verify.py
run_dir=$(mktemp -d)
python3.14 -B method-switch-recheck/reuse.py > "$run_dir/reuse-audit.json"
python3.14 -B -c 'import subprocess, sys; raise SystemExit(subprocess.run([sys.executable, "-B", *sys.argv[1:]], timeout=30).returncode)' \
  method-switch-recheck/solve.py --plan method-switch-recheck/plan-initial.json --output "$run_dir/solver-observation.json"
python3.14 -B method-switch-recheck/decisions.py "$run_dir"
python3.14 -B method-switch-recheck/verify.py --output-dir "$run_dir"
```

另在新的输出目录重跑了原语法查询和两个自动机分支，并核对复用结果及三个审查决定。复核脚本只读原始记录验证绑定和结论，不额外执行候选或算术求解。
