# 原件与提交摘要同时替换的反向回归

**两份替换材料在冻结前均被拦下，两个合格对照进入模拟冻结。** 两份反例的原件、提交清单摘要、清单摘要索引和全绿审查记录彼此一致，独立批准文件始终沿用上轮通过时的原字节和可信摘要。SKILL 保持 `4a846e9df1cb9d20ecdd5b71f2d5cf79ba972509`，全程使用脚本。 [设计和判据](DESIGN.md) · [四案原始结果](../../quality-evaluation/baseline/evidence-replacement-v1/focused.json)

| 项目 | 正式校验器结果 | 最小补证 |
| --- | --- | --- |
| EPUB | 替换外层 ZIP 字节，包内 OPF、正文及目录原字节一致。提交方重算整个 EPUB 的摘要并同步记录。正式入口按独立批准的候选摘要在 `consumer/canal-handbook.epub` 返回 `raw_digest_mismatch`。 | 找回独立批准的 EPUB 字节并同步提交记录。确需交付重新封装后的文件时，应确认新候选及受影响证据，再重新批准。 |
| SLSA | 替换 `platform-audit.json` 的审计记录号，原候选、构建绑定和五组观察保持。提交方重算审计摘要并同步记录。正式入口按独立批准的原件摘要拒绝，并在同一条诊断中列出受影响的五项判据。 | 找回已批准的那一份 `platform-audit.json`，软件包、来源声明及其它证据沿用。 |

每案只恢复被替换的原件，再同步提交清单和审查索引，正式入口均重新返回可冻结。替换过程和恢复过程均没有重跑原测试。反例保持无冻结记录，恢复路径只记录校验结果。 [EPUB 反例及恢复](runs/epub-replaced/result.json) · [SLSA 反例及恢复](runs/slsa-replaced/result.json) · [EPUB 合格对照](runs/epub-approved/simulated-frozen.json) · [SLSA 合格对照](runs/slsa-approved/simulated-frozen.json)

四条专项均通过预设判据。统一套件 **150 条正序、逆序全部通过**，四条专项的原始观察逐项一致，原 146 条判定及评分保持。 [正序结果](../../quality-evaluation/baseline/evidence-replacement-v1/current.json) · [逆序结果](../../quality-evaluation/baseline/evidence-replacement-v1/reverse.json)

## 复跑

从实验仓库根目录执行。专项仅需 Python 3 和干净检出的固定 SKILL。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B front-half-deliverables/evidence-replacement/run.py "$skill" "$out/artifacts"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind evidence-replacement
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
