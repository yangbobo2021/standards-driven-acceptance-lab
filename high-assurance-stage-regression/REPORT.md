# ISO 26262、FAA／DO-178C 和 NASA 六阶段回归

三个本地模拟项目均完成六阶段。每个阶段用同一个项目判据检验符合、已证实违约和证据不足。**18 组核心对照共 54 个用例，另有 6 个时序和角色反例，60 个全部符合冻结预期。** 固定输入按正序两遍、反序一遍重算，结论、证据引用、定位和整改完全一致。21 份正式审查记录通过当前 Skill 校验器。 [冻结设计](DESIGN.md) · [矩阵](matrix.json) · [逐例结果](results.json) · [正式记录](formal-reports.json)

| 试验项目 | 真实运行中观察到的关键区别 |
|---|---|
| **ISO 26262 软件级映射 · 模拟外灯状态诊断** | 完整台架仿真有 4/4 个项目要求的输入状态；少采对照只确认 2/4。一个早期二进制在陈旧输入仍报告健康，修复候选对同一触发给出正确结果。范围对照另外选择了项目未批准的 ECU 变体。 |
| **FAA／DO-178C 项目映射 · 模拟机载舱灯状态** | 按本次试验的 PSAC 项目条件，真实输出覆盖两种决定结果。只执行真值路径的完整对照只有一种结果，判违约。审批自审、在开跑时才批准、实测收据的角色不合计划各有明确阻断；缺少身份记录则待证。 |
| **NASA-STD-8739.8B / SWE-219 · 模拟载荷遥测指示** | 两个已识别组件的完整运行分别实得 100% MC/DC，独立真值表复算也找到了各自的两个独立影响对。少采样对照的热提示仍是 100%，信号提示为 50%，尽管信号提示实际出现了两个决定结果。已见完整原件时判违约。信号组件原件未提交时判证据不足。 |

NASA 对照中，LLVM 对少采样信号组件识别到一个影响对；只允许改变一个输入并保持另一输入不变的独立真值表核对找不到该组样本中的影响对。两份观测都支持「未满足本轮冻结的完整性要求」。复验关闭检查保留原发现和触发输入，并核对实际修复候选与同范围结果。原触发仍错误时维持失败，未提交对应触发时维持证据不足，已取得其他有效证据可继续复用。 [NASA 原工具报告](native/nasa/thin/signal_notice/coverage.txt) · [原始用例与复验](native/nasa/retest)

## 证据与归属

实际执行 7 次编译、34 次指示器调用。保留原始源码、编译命令、二进制摘要、执行向量、原始剖面和 LLVM 报告。验证安排与角色使用合成项目批准记录，脚本核对授权、冻结时点、实测候选和角色关联。角色字段作为回归输入使用。工具在本机由 Codex 调用。三份正例最终记录的技术决定仅适用于各自的模拟项目和选定义务，实际放行授权均为 `null`。 [原始证据](native) · [结构化送审视图](submission-views.json)

ISO 26262-6 在本轮使用公开的软件级范围和合成项目映射。FAA 的实验分配级别、PSAC 和本轮决定结果覆盖目标是项目输入。NASA 样例依据已识别的两个模拟关键组件检验 SWE-219 所述的覆盖边界。这轮测量确定性检查和结构化反馈的稳定性。真实项目的完整标准符合性、独立人员签署、工具认可和模型自由文本审查不在本轮实跑范围。 [ISO 原文入口](https://www.iso.org/standard/68388.html) · [FAA AC 20-115D](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_20-115D.pdf) · [NASA SWE-219](https://swehb.nasa.gov/spaces/SWEHBVD/pages/105709626/SWE-219%2B-%2BCode%2BCoverage%2Bfor%2BSafety%2BCritical%2BSoftware)

## 复现

用冻结 Skill 检出重新核对执行向量、原始覆盖及六阶段决定。命令从实验仓库根目录运行。

```sh
python3 -B high-assurance-stage-regression/run.py /path/to/standards-driven-acceptance \
  | cmp - high-assurance-stage-regression/results.json
```

重新生成运行证据需要支持 MC/DC 的 Clang 和 LLVM 工具。用新目录保留完整原始批次，避免覆盖当前回归基线。

```sh
python3 -B high-assurance-stage-regression/capture.py /path/to/new-evidence
```
