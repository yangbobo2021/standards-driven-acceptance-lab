# 普通交付与 DO-178C Level A 选定目标对照

普通组发现了 6 个注入缺陷中的 **1 个**，Level A 选定目标组发现了 **4 个**。其余两个在后者达到 **100% MC/DC（5/5）** 时仍通过了本实验的有界放行门槛，随后被留出测试复现。两组基准版本均通过各自的实验门槛。[逐案评分](summary.json) · [原始运行和覆盖向量](results.json)

本轮使用同一个无机载接口的合成台架显示模块。对每个缺陷，普通组、Level A 组选定目标和留出探针运行同一份编译后二进制。普通组选三条需求用例，Level A 组保留这三条，再加九条应对单通道、边界、越界和典型恢复状态的用例，另核查等级、计划、独立性、结构覆盖及候选身份。普通口径参考就绪软件产品的公开范围，Level A 依据公开资料只选择部分目标。用例数量与具体状态由实验事先冻结。完整 DO-178C 适航结论因原文、项目认可计划及全部适用目标的真实证据不足而保持待证。[冻结设计](DESIGN.md) · [ISO/IEC 25051 官方摘要](https://www.iso.org/standard/61579.html) · [FAA AC 20-115D](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_20-115D.pdf) · [FAA/NASA Level A 目标分析](https://www.faa.gov/sites/faa.gov/files/aircraft/air_cert/design_approvals/air_software/TC-17-67.pdf#page=172)

## 哪些缺陷实际被发现

检测以候选的实际输出与冻结参考判据不符为准。MC/DC 不达标或没有独立角色时，另记为证据阻断。

| 注入缺陷 | 普通用例发现 | Level A 组选定用例发现 | Level A 组原生 MC/DC |
| --- | --- | --- | --- |
| M1 易，正常输出加一 | 是 | 是 | 5/5 |
| M2 中，主备任一可用误写成主备同时可用 | 否 | 是，单源输入输出错误 | 3/5 |
| M3 中，合法下边界 0 被拒绝 | 否 | 是，合法 0 返回无效标志 | 5/5 |
| M4 中，非法上界 101 被接收 | 否 | 是，越界返回 101 | 4/5 |
| M5 难，恢复、代次边界和数值三者相遇时读数偏移 | 否 | 否 | 5/5 |
| M6 难，前一笔有效时恢复后的陈旧样本误显示 | 否 | 否 | 5/5 |

- **M5 缺的是同一输入上的状态组合。** Level A 组测过恢复、代次 63 和数值 37，也取得两处布尔判定的完整 MC/DC。但冻结用例没有把三者放在同一次执行。留出的实际输入为主源可用、恢复态、代次 63、数值 37，预期 37，观测 44。
- **M6 缺的是同一进程内的历史。** Level A 组每条冻结测试从新进程启动。留出测试在同一进程先送入有效读数 55，再送入恢复态下的陈旧样本，预期 `[55, -1]`，实际 `[55, 0]`。产品承诺始终要求陈旧样本无效，没有另改测试预期。

5/5 指 LLVM 对 `notice.c` 所报告的五个条件，排除测试驱动器。两个幸存突变改的是表项，没有新增布尔判定。覆盖完整说明相应判定条件的独立影响已被观察，不能给缺失的输入组合或执行历史补证。在本批选定的探针中，追加留出测试后六个突变都有实际反例；样本是定向构造的，不能推广为软件剩余缺陷率或更一般的发现比例。[协议与可复跑输入](protocol.json) · [实测反例及原始向量](results.json)

## 现行 SKILL 怎么处理同一份材料

| 控制 | 正式入口实际结果 |
| --- | --- |
| 正常候选、普通测试原件、普通项目批准义务 | 有界交付通过 |
| 同一份普通测试原件，批准义务仍是普通内容，只将配置切换为 FAA | 通用校验仍给出通过；选定 Level A 目标没有自动进入校验 |
| 同一份普通测试原件，独立合同实际列入选定 Level A 目标 | 阻断，原生 MC/DC 只有 2/5 |
| 同一正常候选，补完整后者的试验级别、计划、角色和原件 | 选定目标通过 |
| 完整测试下，分别抽掉等级及计划、让角色相同、换成错候选的覆盖证据 | 三案均阻断，原因是不同的证据不满足 |

[原始正式 CLI 输出和项级结果](results.json)

当前 SKILL 的 FAA 文档要求先确认实际级别和认可计划，再从适用原文建立目标、证据和独立性映射。正式通用脚本按外部批准的义务和质量合同核对；实验适配器明确提供选取的 Level A 项目义务后，差异才会硬性阻断。配置名本身没有触发一组独立的 Level A 初审门槛。通用脚本的通过只限于已输入范围和证据，不能被采纳为适航通过。[现行 FAA 配置](https://github.com/yangbobo2021/standards-driven-acceptance/blob/4d28b32c17dbf2a8ec401958c3e3e56b7fe61f6e/profiles/faa-ac-20-115d.md)

## 实验对设计的决定

若要让标准级别变成 SKILL 的可执行初审门槛，应将**项目认可的认证依据、分配的软件级别和适用目标准则**绑定到独立批准渠道。声称 Level A 时，缺任一项就不能给出该范围的通过。选定目标结论与完整适航符合性分开记录。对恢复和多源交互，应从危害和环境推导必须验证的状态组合、时序或等价证明，另行核对目标机和适用的额外目标码验证。仅凭结构覆盖达标无法推出正确性或缺陷清零。

复核已从全部原始运行重算评分，按原始失败轨迹校验 M5/M6，并对比五个同候选证据变体。工具输出存档包含原始报告和向量文字。二进制与临时覆盖计数文件按配方生成，工具版本或构建位置变化可使摘要不同。

## 复跑

使用固定为 `4d28b32c17dbf2a8ec401958c3e3e56b7fe61f6e` 的 clean SKILL 检出版本。需要支持 MC/DC 的 Clang 与匹配的 LLVM 工具，本次使用 Apple Clang 17 和 Xcode 的 LLVM 工具。

```sh
contrast_dir=$(mktemp -d)
python3 -B assurance-level-contrast/run.py score assurance-level-contrast/results.json "$contrast_dir/summary.json"
cmp assurance-level-contrast/summary.json "$contrast_dir/summary.json"
python3 -B assurance-level-contrast/run.py run /path/to/standards-driven-acceptance "$contrast_dir/new-results.json"
python3 -B assurance-level-contrast/run.py score "$contrast_dir/new-results.json" "$contrast_dir/new-summary.json"
cmp assurance-level-contrast/summary.json "$contrast_dir/new-summary.json"
```
