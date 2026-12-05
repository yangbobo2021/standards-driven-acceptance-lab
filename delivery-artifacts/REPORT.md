# 三种标准的专用交付物实测

上一轮比较金融测试收据、网页操作轨迹和构建来源。本轮按接收方实际取得的成品和原生交付物比较。DICOM 符合性声明由集成方阅读，EPUB 元数据由阅读器或目录工具从成品包读出，SLSA 来源声明由软件包消费者取得。每组单独检查真正缺交、错交和送审证据不齐。

[实验设计](DESIGN.md)和[预期矩阵](expected.json)冻结于 `3fb0f18`。测试按版本化配置审查所列义务。独立盲审使用 [Skill `ba7d59a`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/ba7d59a) 和匿名材料。实验脚本、预期和其他结果在盲审输入之外。首轮盲审 11/12 与预期一致。样本 07 只有封面，盲审确认封面字段通过，但判定未提供有实质内容的声明。保留[初始原件](https://github.com/yangbobo2021/standards-driven-acceptance-lab/tree/a2b5a65/delivery-artifacts/runs)和[首轮审查记录](reviews-initial.json)。补版增加了 Verification 概述、角色与互操作说明，Skill 明确封面不能代表完整声明、OPF 链接到 ZIP 内记录也不能替代包文档中的元数据。使用 [Skill `6f20491`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/6f2049178b8fdebc6dadd75099fcf44c836c9068)做[针对性复验](reviews-follow-up.json)。三份受影响样本复验后，最终 12 份结论全部符合冻结预期，3 份通过、6 份证实违约、3 份证据不足。

| 标准 | 通过 | 错交或位置错误 | 已确认缺交或不完整 | 送审证据不足 |
|---|---|---|---|---|
| [DICOM PS3.2 2026c §7.1.1 和 Annex N.0](https://dicom.nema.org/medical/dicom/2026c/output/html/part02.html) | 07。声明含实际交付的技术说明，封面名称、版本 2.1 和日期可核对。 | 04。产品 2.1 随附声明只覆盖 2.0。 | 12。完整发布快照只含产品信息，声明未提供。 | 01。审查人只收到产品信息，实际发布状态未知。 |
| [EPUB Accessibility 1.1 §2.2–2.3](https://www.w3.org/TR/2024/REC-epub-a11y-11-20241017/#sec-discovery) | 05。通过容器索引定位 `OPS/guide.opf`，其中三项必需字段与文本、目录和素材一致。 | 02。链接记录位于 ZIP 内并另有渠道副本，实际 OPF 缺少三项字段。 | 09。实际 OPF 缺 `accessibilityHazard`。 | 11。审核人只有书目记录，未取得 EPUB。 |
| [SLSA v1.2 Build L1 部分义务](https://slsa.dev/spec/v1.2/build-requirements) | 03。消费者交付视图有包和配套声明，ZIP 实算 SHA-256 匹配 subject。 | 06。2.0 ZIP 摘要前缀 `11d37df3`，配发声明的 subject 为 1.0 的 `466ccf59`。 | 10。完整消费者交付视图只包含 ZIP，未提供声明。 | 08。审查人只收到 ZIP，实际消费者交付状态未知。 |

## 对 Skill 的影响

[配置目录](https://github.com/yangbobo2021/standards-driven-acceptance/tree/main/profiles)要求逐项写明来源类型、接收方、原生格式与位置、候选绑定和内容判据。评审意见应指出实际成品与条款要求的差异。金融 JSON 提交包是 Skill 的项目审查格式，网页浏览轨迹属于验证证据。实际必交内容取决于所用标准和声明。

在受控发布视图内证明缺少必交材料，判定标准义务违约。送审材料不足以确认下游实际取得什么时保留缺证。包内义务直接查成品内容，外挂报告或登记页仅作佐证。

## 复现与范围

[原生样本](runs)含可直接读取的文档、三个 EPUB 包、ZIP 和来源声明。脚本通过原件执行封面字段对照、从容器定位并解析 OPF、重新计算 ZIP 摘要并检查完整交付视图。它还在临时目录重建样本并逐文件核对字节。测试使用 Python 3.10 或以上的标准库，从仓库根目录运行。

```sh
python3 -B delivery-artifacts/check.py
```

DICOM 补版样本验证有实际说明的文档可获得并核对封面字段。合成实现说明用于审查声明原件。完整 Annex N 模板符合性、实际 DIMSE 实现与互操作不在实验范围。EPUB 仅审查包内可发现性元数据，未运行全面 EPUB 或 WCAG 校验。SLSA 采用受控发布视图，复核分发及绑定，用上一轮实建 ZIP，没有评价整个平台或全部 Build L1 义务。
