# 三处验收门槛复核

使用原预约项目和同一候选，按新版 Skill 做七份正式审查记录。独立复核从项目承诺和原件核查范围与观察。校验器接受全部七份判定记录，包括如实记录阻断的报告，并拒绝七份有意损坏的记录。浏览器新增执行次数为 0。 [冻结对照及补充取证依据](DESIGN.md) · [Skill 版本](https://github.com/yangbobo2021/standards-driven-acceptance/commit/51b440ede3d7c5733731b1e588a02309fe325f15) · [复算结果](results.json)

| 审查场景 | 技术决定 | 原因 |
|---|---|---|
| [完整范围](final-records/complete.json) | 通过 | 两项义务在项目承诺、冻结计划和实际原件之间均可追溯。 |
| [整条义务漏项](final-records/omitted.json) | 证据不足，阻断 | 提交的操作用例都通过。反查发现 2.1.2 整条遗漏，须补对应计划或复用依据及退出焦点原件。 |
| [相反汇总待核](final-records/pending-conflict.json) | 证据不足，阻断 | 有离焦观察，也有称焦点仍在按钮上的模拟汇总。汇总的原值和采集时点待查。 |
| [可信失败与通过并存](final-records/trusted-failure.json) | 失败，阻断 | 按本组受控前提，可信观察证实当前候选出现键盘陷阱；其他通过观察仍保留。 |
| [归因并关闭矛盾](final-records/closed-conflict.json) | 通过 | 模拟采集诊断把负面汇总追到按键前的缓存值。来自同一逐键会话的按键后原件支持实际退出。 |
| [必需交付材料格式错误](final-records/invalid-submission.json) | 材料驳回，阻断 | 声明中的候选应为文本，模拟提交使用数组。校验器接受如实记录这次驳回的正式审查报告。 |
| [失败与另一缺证同时存在](final-records/fail-with-open-gap.json) | 失败，阻断 | 同一义务分别保留已证实的违约和待核矛盾，失败优先汇总。 |

## 复核中发现的实际覆盖遗漏

独立审查发现原拟复用的记录只展示按钮在**确认后**可以离开。即使按钮在确认前困住焦点，按原顺序先激活再离焦仍可能得到相同记录。复核加入更早归档的 F-06、S-05 和 F-10、S-09。前两条分别证明有备注和无备注时，确认前按 Shift+Tab 可离开按钮。后两条证明确认后可以离开继而聚焦的备注框。核对两页 HTML 摘要、原始轨迹摘要和 Chrome 158 身份后复用。补充记录来自本地文件与 headless Chrome，复用范围是原项目允许的本地 Chrome、同候选、空查询参数下的标准键焦点移动。 [早期实际逐键轨迹](../end-to-end-recheck/outputs/accessibility/evidence/chrome-20261205-r2/trace.jsonl#L18) · [运行收据](../end-to-end-recheck/outputs/accessibility/evidence/chrome-20261205-r2/run.json)

## 校验边界和复现

检查过的错误包括必验检查缺失、矛盾开放却通过、关闭缺原件、材料驳回却标可放行、坏证据定位、授权候选不符，以及失败发现对应了通过检查。若提交方从义务清单和检查清单同时删去同一条义务，两张表仍可能彼此一致。审查者必须从原始依据独立反查。脚本检查引用结构和本地定位，语义、外部原件和实际授权由审查者复核。以上各组均没有生产授权。

从实验仓库根目录运行，参数指向正文所列提交的 Skill 检出目录。反例的模拟材料独立保存，原浏览器记录仍是原始归档。复跑输出逐字节相同。

```sh
python3 -B review-gates-recheck/recheck.py /path/to/standards-driven-acceptance \
  | cmp - review-gates-recheck/results.json
```
