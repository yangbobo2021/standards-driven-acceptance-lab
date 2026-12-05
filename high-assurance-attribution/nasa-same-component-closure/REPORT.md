# signal_notice 同组件换候选的混合关闭

**旧候选覆盖证据被拦下，修复候选的完整新证据也无法关闭原混合记录。** 当前 NASA 关闭规则要求完整覆盖收据的候选摘要同时等于当前候选和初审候选。代码修复使摘要改变后，这条条件无法满足。修复候选的代码复验和覆盖证据分别通过了独立核对，合并申请只在这一个候选条件上被拒绝。 [逐项诊断](generated/results.json) · [当前候选条件](https://github.com/yangbobo2021/standards-driven-acceptance/blob/327caae008bd6fb0f1202c8f0a4ea10476dd90d2/scripts/validate_assurance_retest.py#L130-L135)

两项义务都作用于 `signal_notice`。本轮用 `valid && enabled` 作为同组件的旧对照，原归档修复制品使用 `!valid && enabled`。旧对照保留原 `11→1` 错误，且能实际生成有效的双条件 MC/DC 证据。两份候选均执行四个输入，均有原生 100% MC/DC 报告，源条件和输入映射各自核实。两份制品摘要不同，新候选在原触发 `11` 的原始输出是 `0`。 [冻结设计](DESIGN.md) · [原混合初审](generated/mixed-initial.json) · [新旧运行收据](generated/runs.json) · [旧 LLVM 原表](generated/old/coverage.txt) · [新 LLVM 原表](generated/fixed/coverage.txt)

| 送审情况 | 实际判定 |
| --- | --- |
| [旧候选补齐其原表和映射](generated/assessments/old-coverage-only.json) | 覆盖项可关闭；旧代码缺陷仍开放，交付阻断。 |
| [修复候选复验原触发及三个相邻状态](generated/assessments/fixed-code-only.json) | 代码缺陷关闭；原覆盖发现仍开放，交付阻断。 |
| [把旧候选覆盖证据提交给修复候选](generated/assessments/old-evidence-on-fixed.json) | 拒绝。即使闭合计划写了修复候选，原始覆盖收据仍绑定旧摘要。复用整个旧计划也在候选校验处被拒绝。 |
| [修复候选重做覆盖并补齐原触发](generated/assessments/both-with-fixed-evidence.json) | 拒绝。新收据对应当前候选，当前覆盖规则还要求其对应初审旧候选。诊断只出现在覆盖收据字段。 |
| [新覆盖证据的独立对照](generated/assessments/fixed-coverage-independent.json) | 接受。从修复候选自身的覆盖缺证初审出发，同一份新收据、原表和映射成功复算。本项通过的范围仅为新候选覆盖，原混合初审仍阻断。 |

省略原触发时，校验器另在行为复验中指出缺少 `original`。脚本同时保留正序、逆序稳定性检查。两轮独立执行均重新跑两份候选各四个向量，输出判定一致；重读已归档的制品和原始收据可逐字节复建报告。实际放行授权为空。 [复验计划](generated/plans.json) · [映射证据](generated/mappings.json)

## 复现

从实验仓库根目录执行，使用冻结 Skill。活跑需要支持 MC/DC 的 LLVM 和可执行归档 arm64 制品的环境。

```sh
scratch=$(mktemp -d)
case_path=high-assurance-attribution/nasa-same-component-closure
python3 -B "$case_path/run.py" /path/to/standards-driven-acceptance \
  --evidence "$case_path/generated" --output "$scratch/regrade"
diff -qr "$case_path/generated" "$scratch/regrade"
```
