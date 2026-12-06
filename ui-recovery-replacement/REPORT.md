# 阅读室成套替换的正式校验结果

沿用阅读室合格变体及 UX-RECOVERY，使用未修改的正式 SKILL `a47adb6ff8cbe727cfcd0e1839e8eb05e187e86d`。三份提交的索引、运行号、候选和原件摘要在各自案卷内均一致，送审审查记录均标绿。冻结前校验器从送审目录外读取同一份独立批准，并核对其外部摘要。 [事前设计](DESIGN.md) · [独立批准](fixtures/independent-approval.json) · [批准摘要与原运行](fixtures/approval-receipt.json) · [逐案输出](score.json)

| 提交 | 正式冻结前校验 | 最少恢复 |
| --- | --- | --- |
| 获准运行 A 原对照 | 通过，零问题 | 无 |
| 同候选运行 B 的截图、恢复记录、索引及送审摘要成套更新 | 阻断，`error.png`、`recovery.json`、`index.json` 均与独立批准摘要不符 | 找回 A 的截图与恢复记录，再根据原件重建索引及相应送审摘要 |
| 另一轮截图与 A 逐字节相同，恢复记录和索引均已换为另一轮 | 阻断，`recovery.json` 与 `index.json` 不符 | 复用摘要已匹配的截图，只找回 A 的恢复记录并重建索引 |

整套替换案只换回截图时，恢复记录和索引仍阻断。两份获准原件都齐全、索引还是另一次运行时，仍会因索引阻断。重建出的索引摘要与 A 的独立批准一致后通过。两份反例的修复都保留原批准、同一候选、原计划与依据。恢复阶段只调用校验器，零浏览器复验。

原生校验器的整改码是 `recover_approved_bytes_or_reapprove_capture`，保留了原件无法找回时重新批准取证的通用路径。本轮可找回获准原件，脚本只执行恢复所缺原件和重建索引，沿用原批准和候选。

两份反例使用真实且彼此独立的浏览器运行。B 拍摄时聚焦访问码输入框，以产生不同的截图字节。边界案沿用原截图操作，字节碰巧与 A 相同。三份记录的候选、浏览器、错误分支、实际操作及最终进入的场次一致。脚本生成材料、校验并复核，无 AI 会话。本轮评价的是冻结前原件资格。

## 统一套件

新增 3 条回归。正序与串行逆序均为 167 条通过，判分一致。旧有 164 条的结论及判分与上版相同。

## 复跑

从实验仓库根目录运行。第一条命令重放已归档材料和正式校验器。需要重新生成浏览器原件时，可使用后两条命令。浏览器要求与上一轮原合格截图相同的 Chrome 输出环境，必要时用 `METHOD_CHROME` 指定路径。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind ui-recovery-replacement
python3 -B ui-recovery-replacement/run.py capture "$out/fixtures"
python3 -B ui-recovery-replacement/run.py score "$skill" "$out/scores" --archive "$out/fixtures"
```

[覆盖矩阵](../quality-evaluation/COVERAGE.md) · [完整正序](../quality-evaluation/baseline/ui-recovery-replacement-v1/current.json) · [完整逆序](../quality-evaluation/baseline/ui-recovery-replacement-v1/reverse.json)
