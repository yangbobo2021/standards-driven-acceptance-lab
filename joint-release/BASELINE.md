# Reading Room Guide · 联合发布验收基线

对象是一个供图书馆部署的静态网页下载站和其中的电子书。部署方从项目构建渠道取得一个 `reading-room.zip`，并可在同一渠道取得它的构建来源声明。浏览器用户从部署后的两页网站取得 ZIP 内的 EPUB。使用受控本机 HTTP 发布环境和 Chrome 实测。初次计划冻结后按此基线逐项判定；实验材料不会部署到生产。

| 编号 | 依据与类型 | 必验内容 | 原始证据与判据 |
|---|---|---|---|
| WEB | [WCAG 2.2 2.1.1、2.1.2、§5.2.3 的流程边界](https://www.w3.org/TR/2024/REC-WCAG22-20241212/) | 两页下载流程可以全键盘操作、无焦点陷阱。 | 从实际 ZIP 部署所测两页。逐键记录焦点、可见页面及真实下载。核对后退和重新进入，并可退出所有可聚焦控件。轨迹及网页内容指向候选摘要。 |
| BOOK | [EPUB Accessibility 1.1 §2.2–2.3](https://www.w3.org/TR/2024/REC-epub-a11y-11-20241017/#sec-discovery) | 实际交付 EPUB 的 OPF 包含准确的 accessMode、accessibilityFeature、accessibilityHazard。 | 优先核对浏览器下载的原始字节，并独立从消费者发布 ZIP 提取出版物核对摘要。ZIP 来源可核实且流程证据不足时，可独立验证 ZIP 内的 EPUB，但下载功能另判。 |
| BOOK-REC | EPUB Accessibility 1.1 §2.2，项目取舍 | accessibilitySummary 与 accessModeSufficient 为建议。 | 记录建议项及理由。该单篇文字指南已有文字及目录描述，项目未将 summary 提升为必验项，缺少 summary 不阻断。 |
| BUILD | [SLSA v1.2 Build L1 “Distribute provenance”及“Provenance Exists”](https://slsa.dev/spec/v1.2/build-requirements) | 本次构建生成来源声明，部署方能按项目的单一下载渠道取得匹配的 ZIP 和 in-toto Statement。 | 原始构建收据与来源声明核对生成，独立重算 ZIP 摘要；查部署方实际渠道的完整目录或等效分发观察。 |
| AUTH | 项目放行规则 | 发布技术门槛须同时满足 WEB、BOOK、BUILD。实际发布另需发布负责人对该版及摘要授权。 | 独立保留逐条结论。已知必验违约为 fail，必验尚未知为 insufficient_evidence，两者均阻断。实验不提供实际授权。 |

通过范围是以上项目角色和三项标准所列的要求。完整 WCAG 等级、EPUB 无障碍符合性、完整 SLSA 等级和正式上线超出实验范围。禁止拿其他候选的运行证据代替本次验证。控制样本的所有输入、预期和候选身份提前确定。
