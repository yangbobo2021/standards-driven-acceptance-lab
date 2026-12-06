# 两个新项目的验收前半段回归

两个独立会话按客户材料选定配置，正确区分必验、建议、可选、范围外和尚未评估的义务，并列出必须交付的原生文件。记录包含提示、会话标识和原始答复。其后由脚本生成成品、检查字节、注入缺项、求得最小整改，并调用未修改的 SKILL 正式冻结前入口。 [设计与判据](DESIGN.md) · [EPUB 规划](planning-runs/canal-handbook/answer.json) · [SLSA 规划](planning-runs/river-index/answer.json)

| 项目 | 标准下的专用交付物 | 阻断和最小整改 |
| --- | --- | --- |
| 运河志愿手册 | EPUB Accessibility 1.1 的可发现性范围。消费者取得 `canal-handbook.epub`，从容器索引找到生效的 `BOOK/contents.opf`，在包内核对三项必需元数据。 | 计划漏列 §2.2 时，即使成品完整也阻断，补回该义务及三项检查即可。实际成品只缺 `accessibilityHazard` 时，链接的书目副本留着同值，仍须补回生效 OPF 并重新打包。正文、目录和书目字节沿用。 |
| 水文站索引包 | SLSA v1.2 Build L1 的项目指定义务。真实构建同次生成软件 ZIP 与 in-toto 来源声明，分别核对构建、产物摘要绑定和消费者下载目录。 | 计划漏列来源分发时，发布目录即使齐全也阻断，只补分发义务及消费者检查。实际消费者目录漏发声明时，补发已经生成并与同一 ZIP 摘要匹配的原声明。原产物、构建收据和声明字节沿用，没有重建来修复分发。 |

两个选标对照完成规划，两个成品对照进入模拟冻结。四个反例均在冻结前阻断，应用最小修正后再次通过冻结前校验。计划漏项案例直接由 SKILL 根据独立批准的义务拦截。原生文件的内容审查由实验脚本完成，SKILL 根据相应的覆盖缺口和未解决发现阻断。

[EPUB 漏义务](runs/canal-handbook-clause-omitted/result.json) · [EPUB 生效 OPF 缺项](runs/canal-handbook-artifact-missing/result.json) · [SLSA 漏义务](runs/river-index-clause-omitted/result.json) · [SLSA 消费者分发缺项](runs/river-index-artifact-missing/result.json) · [专项评估结果](../quality-evaluation/baseline/front-half-v1/focused.json)

均为合成项目。本次 EPUB 声明限可发现性，SLSA 声明限客户列出的技术义务。统一入口重放已归档的独立选标答复，并重新生成及校验原件。新项目上重新判断标准的行为由另开的规划会话评估。

新增 8 条专项全部通过。统一套件正序、逆序均为 **125/125 通过**，稳定判分一致，原有 117 条的判定保持。 [正序结果](../quality-evaluation/baseline/front-half-v1/current.json) · [逆序结果](../quality-evaluation/baseline/front-half-v1/reverse.json)

## 复跑

在实验仓库根目录执行，使用干净检出的 [SKILL `b7c6fb5`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/b7c6fb5235f95c0944d339599ed57018e691f6a9)。专项需要 Python 3，统一套件的其他环境要求见 [统一运行说明](../quality-evaluation/RUN.md)。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B front-half-deliverables/run.py "$skill" "$out/artifacts"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/focused.json" --kind front-half
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" --reverse --compare "$out/current.json"
```
