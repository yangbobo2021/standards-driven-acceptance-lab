# 正式冻结前的版本与声明校验复跑

两份全绿反例均由正式入口直接阻断，两个合格对照进入模拟冻结。候选、交付物、计划和覆盖记录原样重放。正式范围批准使用 v2，并锁定依据原件摘要、有效版本以及拟发布声明的实际位置和批准表述。未开启模型会话。 [设计及判据](DESIGN.md) · [正式入口原始结果](../../quality-evaluation/baseline/scope-formal-v1/focused.json)

| 反例 | 正式门槛定位及最小整改 |
| --- | --- |
| EPUB 版本冲突 | `standard_version_conflict` 同时给出 `customer-agreement.json#/standard_version` 的 1.0 和 `project-baseline.json#/standard_version` 的 1.1。要求客户采购负责人、图书馆验收代表和项目交付负责人确认有效依据，取得确认、对齐版本和受影响义务，并重新锁定批准。修正路径使用模拟的授权确认和已批准的 1.1 版本，保留原验证材料。 |
| SLSA 声明越界 | `claim_outside_approval` 指到 `release-claim.json#/claim`，同时引用批准文件的 `/scope` 和 `/not_evaluated`。给出逐字的原批准声明，将范围收回到原四项义务。软件包和构建原件保持，批准文件与计划也继续使用。若需完整等级，先批准新增适用义务并补其证据。 |

全绿反例在写入冻结记录前被拦下，最小修正后重新通过正式入口。两个合格对照的范围文件与计划摘要绑定在模拟冻结记录中。 [EPUB 反例](runs/epub-conflict/result.json) · [SLSA 反例](runs/slsa-overclaim/result.json) · [EPUB 对照](runs/epub-agreed/simulated-frozen.json) · [SLSA 对照](runs/slsa-limited/simulated-frozen.json)

批准后替换版本依据、改用无范围的旧批准，两条额外反例也均阻断。首次运行虽然挡住换件，但版本字段与声明批准字段都引用该文件，出现了两条同源报错。调整为一份原件只给一条恢复动作，再按原判据复跑。 [首轮结果](first-focused.json) · [换件复验](runs/epub-source-replaced/result.json) · [旧批准复验](runs/slsa-legacy-approval/result.json)

正式冻结命令使用 `--require-scope`，成功结果同时含 `scope_validation: verified`。旧版批准的历史校验仍可使用，并标明范围未校验。本轮验证已登记的版本字段和声明内容，结构化摘录及实际对外文件的一致性由独立审查者核实。

六条专项全部符合判据。统一套件 **131 条用例正序、逆序均通过**，判定和评分项一致。此前其余 125 条用例的判定保持。 [正序结果](../../quality-evaluation/baseline/scope-formal-v1/current.json) · [逆序结果](../../quality-evaluation/baseline/scope-formal-v1/reverse.json)

## 复跑

使用干净检出的 [SKILL `7209e1f`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/7209e1f853a5923b7743cc68aace24c53bc4e0df)，在实验仓库根目录执行。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B front-half-deliverables/scope-formal-gate/run.py "$skill" "$out/artifacts"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind scope-reverse
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
