# ECU、NASA 和 FAA 的失败归因复跑

固定原案卷与现行 Skill 后，**5 份准确描述阻断原因的报告通过校验，技术放行均为阻断；5 份冒称代码缺陷的报告均被驳回。** 正序、逆序校验的判定和逐项诊断相同。完整脚本另跑两次，输出逐字节一致。 [冻结设计](DESIGN.md) · [逐项判定与驳回](generated/results.json) · [现行归因规则](https://github.com/yangbobo2021/standards-driven-acceptance/blob/905ece9a967809f5be93aac69601c63d43a18eda/references/assessment-record.md#失败归因)

| 受审案例 | 新版接受的结论 | 后续动作 |
| --- | --- | --- |
| [原 ECU 陈旧输入](generated/assessments/ecu-code.json) | **代码 BUG。** 两个原候选在同一输入 `1,0` 上分别实测输出 `1`、`0`。构建收据、源码及驱动摘要确认唯一生效的构建差异为 `DEFECT_CONTROL`，缺陷分支忽略 `fresh`。 | 修正陈旧状态分支，定向复验原输入和受影响状态。本轮修复候选回放原输入输出 `0`。 |
| [NASA 覆盖摘要](generated/assessments/nasa-coverage-gap.json) | **覆盖证据不足。** `signal_notice` 的 100% 摘要仍缺同候选的原始工具向量表及编号对应。 | 只补该组件的表和映射，继续使用已有有效热组件证据和信号组件原始观察。 |
| [NASA 实测 50% 对照](generated/assessments/nasa-coverage-50.json) | **测试过程违约。** 原生 LLVM 复算和完整少采样收据证实 `signal_notice` 的 MC/DC 只有 50%。 | 补缺失的独立影响对，复算该组件的覆盖证据。 |
| [FAA 迟批](generated/assessments/faa-late-approval.json) | **流程违约。** 归档中的批准晚于冻结，批准时间恰好等于实际开跑。原收据的候选、目标和开跑时间与案卷吻合。 | 保留原记录，先有效批准、再冻结，由授权非作者复验受影响项。 |
| [ECU 集成候选](generated/assessments/ecu-cause-unknown.json) | **行为违约，致因待查。** 候选、运行和触发输入明确，原始输出为 `1`，批准预期为 `0`。 | 补同次的实效配置与摘要、实际加载的提供方摘要，以及该提供方实收参数和原始输出。找不回时，用同一候选重放原触发，每次只改变一个因素。 |

## 配置与依赖对照

以原修复版 ECU 为默认状态提供方，在模拟集成入口中使用同一个 `1,0` 输入。正常配置和正常依赖实得 `0`。仅将新鲜度模式改为忽略时实得 `1`。仅将提供方换成旧版、保持严格模式时也实得 `1`。两个独立的控制输入复现了相同的外部表现。评级使用的原次送审视图保留集成候选摘要、运行与输出，将三项实际诊断字段留空。当报告冒称代码 BUG 时，校验器指出缺少 `cause`。当报告附上原直连 ECU 的完整诊断时，校验器又指出诊断和当前候选及运行不匹配。 [实跑控制](generated/gateway-controls.json) · [送审原始输出](generated/receipts.json) · [错绑诊断报告](generated/assessments/ecu-cause-unknown-with-unrelated-diagnostic.json)

## 复现范围

本轮执行六次本地 ECU 候选调用和一次 NASA 原生 LLVM 覆盖复算。FAA 复核原时间线，业务重跑次数为 0。测试进程、分类、比对和评分均用脚本执行。集成对照在台架模拟范围内有意留出诊断材料，审查依据限于报告所引用的送审证据。该复测覆盖所列阻断规则及反馈，未作生产放行或完整行业符合性判断。

在实验仓库根目录运行，使用带 LLVM MC/DC 的 macOS 工具链和可执行原 arm64 候选的环境，并检出设计中固定的 Skill 提交。

```sh
scratch=$(mktemp -d)
python3 -B high-assurance-attribution/run.py /path/to/standards-driven-acceptance --output "$scratch/recheck"
diff -qr high-assurance-attribution/generated "$scratch/recheck"
```
