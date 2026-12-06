# 交付验收回归套件 v1

此版本保留为历史档案。后续 SKILL 质量回归请使用[当前统一入口](../../quality-evaluation/README.md)。

覆盖六个阶段的输入、结论、修正反馈和输出稳定性。回归资料含 21 个已有确定性用例、18 个语义案例、2 个定点修正对照和 1 个义务全漏边界对照。每个阶段有合格和阻断样本。 [设计与判据](DESIGN.md) · [语义输入](inputs.json) · [预期结果与最小整改](expected.json) · [定点修正输入](repairs.json)

## 已执行

- **确定性回归。** 21/21 达到预期。正常顺序两次、反转顺序一次的逐项结论、位置和诊断完全一致。已有校验器在义务与检查均被删除时仍会接受记录；外部批准义务集合的确定性比较找到了 2.1.2。 [运行结果](results.json)
- **修正回放。** 将不存在的证据字段指向冻结的实际导航原件后，审查包校验通过，技术资格恢复为可放行。将材料驳回记录的错误资格改成 `blocked` 后，审查包也校验通过，技术资格继续阻断。两项只改定位到的字段，未伪造或重跑产品证据。 [修正数据](repairs.json) · [运行结果](results.json)
- **语义评分工具。** 用结构化控制输出验证了正确且稳定、错误且稳定、以及误放行且跨轮变化的区分能力。18 个语义案例的参考判定和整改说明已冻结，真实模型重复评审次数为 0。 [语义预期](expected.json)

## 复现和归档下一轮

命令在实验仓库根目录运行，Python 3.10 或更新版本。确定性命令接受一个已提交的 Skill 检出目录。更换候选版本时另存结果并记录提交号。

```sh
python3 -B regression-suite/v1/run.py deterministic /path/to/standards-driven-acceptance
python3 -B regression-suite/v1/run.py packet canonical > /tmp/acceptance-v1-canonical.json
python3 -B regression-suite/v1/run.py packet reversed > /tmp/acceptance-v1-reversed.json
```

语义评审用两个全新的会话读取同一个 canonical 包，用第三个全新会话读取 reversed 包。评审会话只接收 Skill、导出的输入和格式说明。评分时，每轮结果文件包含 `run_id`、`skill_commit`、`model_id`、`environment_id`、`variant`、`packet_sha256` 和 `reviews` 数组。将导出的包按实际字节计算 SHA-256，填写 `packet_sha256`。结果对象按[输出约定](REVIEW.md)填写。保留原始答复、结构化结果和人工反馈核查，使用下述命令跨轮比较。

```sh
python3 -B regression-suite/v1/run.py score first.json second.json reversed.json
```

评分器比较决定、技术放行、实际授权、阶段状态及阻断依据、定位和动作。表达可以变化。人工复核每条反馈中的事实、影响、修正步骤和复验范围。比较同一 Skill 和模型环境的三轮结果，判定及阻断发现须一致。个案误放行、误拒绝或漏项应按用例登记，供后续版本回归。
