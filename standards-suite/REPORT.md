# 同一候选的八套标准验收包

Review Desk 1.0 是本地训练工单工具，包含三页网页和由网页实际调用的 C 判定模块。[验收范围和预期](BASELINE.md)冻结于 `832fb61`。最终测试、封包和逐项审查均指向 SHA-256 `919103a4e71892aec0a088e895a3d6f8e589464706d5250dda354ef063d32c3a`。每轮使用一个标准配置，实际发布授权留空。

[交付总索引](runs/manifest.json)连接候选 ZIP、一次保存的原始证据，以及八份拥有各自入口和判据的验收包。各包的 JSON 结构为本次项目的材料约定。标准要求所需的内容按各自来源审查。一个执行原件可被多个验收包引用，并分别判断它是否覆盖所用条款。

[独立审查记录](reviews.json)与复算在八轮均一致。六轮的所选检查通过。两个高保证包的工程样例获认可，其正式门槛仍为证据不足。保存了对同一候选的[独立 Chrome、HTTP、决策向量及 MC/DC 复测](independent-replay)。

## 生成了什么及审查结果

| 标准与本次范围 | 专用交付物 | 实测结果 |
|---|---|---|
| [GB/T 25000.51—2016](https://www.cmde.org.cn/gbpdf/GB25000.51-2016.pdf) | [产品及用户文档索引、测试计划、测试说明、执行报告](runs/packs/gb-rusp) | 所选 RUSP 功能承诺和文档检查通过。九项用例包含八个决策向量和一条浏览器流程。按本国标选定条款审查，实验执行者是自动化身份，正式评价所需的人员姓名及其职责须由项目记录。 |
| [ISO/IEC 25051:2014](https://www.iso.org/standard/61579.html) | [单独的 RUSP 范围、计划、说明、结果](runs/packs/iso-rusp) | 所选功能承诺及公开可核实的测试文档类别通过。正式符合性需按可取得的完整适用原文另验。 |
| [ISO/IEC 25023:2016](https://www.iso.org/standard/35747.html) | [质量度量表](runs/packs/iso-measurement/quality-measures.json) | FCp-1-G 与 FCr-1-G 均为 1.00，功能分母为 3。八个向量是 F02 的一组证据。1.00 合格门槛来自项目。 |
| [ISO/IEC/IEEE 29119-2:2021](https://www.iso.org/standard/79428.html) | [冻结策略、监控、完成报告和归档引用](runs/packs/iso-process) | 八个决策向量通过，三页流程完成，所选范围无未解决阻断。可核对冻结到执行的顺序，本轮测试完成条件满足。 |
| [OWASP ASVS 5.0.0](https://github.com/OWASP/ASVS/blob/master/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.cdx.json) | [版本化要求矩阵](runs/packs/asvs-headers/requirement-matrix.json)和实际 HTTP、服务器配置证据 | 5 次采样包含正常响应、404 和 405。对选定的 3.4.4 与 3.4.5 两项响应头控制通过。 |
| [WCAG 2.2](https://www.w3.org/TR/2024/REC-WCAG22-20241212/) | [完整流程页面和控件清单](runs/packs/wcag-keyboard/page-state-inventory.json)、[Chrome 实际轨迹](runs/raw/browser.json) | 28 步轨迹覆盖三页、Ready/Hold、结果页的焦点转换和两条去向。审查通过 2.1.1、2.1.2 的所选范围。 |
| [NASA-STD-8739.8B](https://standards.nasa.gov/sites/default/files/standards/NASA/B/0/NASA-STD-87398-Revision-B_0.pdf) | [示例危险与保证索引、决策独立影响对](runs/packs/nasa-assurance)、[编译器原始覆盖报告](runs/raw/decision-mcdc.txt) | 一个被测 C 判定的 MC/DC 达到 100%，3/3 条件有独立影响对。NASA 正式关键性和保证基线未建立，正式技术门槛保持证据不足。 |
| [FAA AC 20-115D](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_20-115D.pdf) 对 DO-178C 及 DO-333 | [认证证据索引、有界检查](runs/packs/faa-assurance) | 穷举了训练函数的八个 Boolean 状态，所述属性无反例。实际候选为地面训练工具。若申请机载交付，适用依据、认可的级别与 PSAC、完整目标矩阵均缺，保持证据不足。 |

## 复用怎样保持有效

- 八个实际 HTTP 决策向量支持 RUSP 功能承诺、ISO/IEC 25023 中 F02 的测量、29119 的退出条件和 FAA 的有界样例。四种用途各自有通过条件。
- Chrome 逐键轨迹为 WCAG 验证原件，同时给 RUSP 的 F01/F03 和测试完成报告提供覆盖依据。
- NASA 的覆盖报告还依赖实测二进制、原始 `.profdata` 及编译配置。FAA 的目标、独立性和认证资料有单独前提。共用决策数据和覆盖记录无法单独支持机载认证声明。
- 每份验收包声明一个配置。交付总索引提供统一入口，包内结论分别限定在所述条款与用途。

首轮观察显示，浏览器只记录单一返回链接的焦点快照，无法直接定位结果页焦点离开及返回。最终候选加入第二个有用的返回动作，并实际用键盘在两个焦点间切换、激活重做和返回。GB/T 首轮检查还发现风险应对、测试规程和逐用例执行字段不足。最终包补入对应字段和实际执行收据。还补齐了 ASVS 逐条适用性、验证方法、结果和复验状态，并列出 MC/DC 对应的实际编译输入。组包测试再分别移除或修改六类材料，检查缺证、格式错误或违约的不同反馈。[验收结果与反例](runs/decisions.json)

## 复现与边界

在实验仓库根目录运行。重跑需要 Python 3.10 或以上、Node、Chrome、Playwright Core，以及支持 MC/DC 插桩的 Xcode clang 和 LLVM 工具。

```sh
python3 -B standards-suite/verify.py
suite_output=$(mktemp -d)
python3 -B standards-suite/run.py "$suite_output/runs" "$PLAYWRIGHT_CORE_PATH" "$CHROME_BIN"
python3 -B standards-suite/verify.py --runs "$suite_output/runs" --raw-only
```

重建候选可能有新的文件摘要。每轮的八份验收仍绑定到同一次构建，重新执行后核对各包实际结论。实验没有运行完整等级的 ASVS 或 WCAG 评价，没有声称完整 RUSP/29119 过程符合性，也没有认定 NASA/FAA 适用性或取得装机批准。付费或受限标准内容仅以可核实的公开摘要、样张及官方采纳规则定位，正式检查相应条款时由项目提供适用原文。
