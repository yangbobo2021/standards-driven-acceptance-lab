# 对账失败的四组归因回归

四组均达到冻结预期。对账的批准规则是差额绝对值超过 0.10 元才转人工。两种候选实际运行同样的边界输入，实验脚本用整数分独立计算预期，再将测试预期和绑定后的原始输出各自与业务预期比对。初审正序、逆序结果一致。使用同一 Python 版本重跑整轮，原始输出和结果文件逐字节一致。 [批准规则](../experiment/requirements.md#L8) · [冻结用例](cases.json) · [设计](DESIGN.md) · [原始收据](generated/receipts.json) · [逐项结果](generated/results.json)

## 四组初审与复验

| 组别 | 初审结论和判定依据 | 整改与复验 |
| --- | --- | --- |
| **A，测试预期写错** | **测试流程违约。** `0.30 − 0.40` 为 `-0.10`，实际未转人工，符合批准规则。断言要求转人工，因而报一个失败。 | 把 `/cases/A/assertions/neg-equal` 改为 `false`。使用原十进制候选收据重算两条断言，复算均通过，无需为 A 启动新进程。 [断言原件](cases.json#L27) |
| **B，代码算错** | **确认旧候选的代码缺陷。** 正负等值边界均错误转人工。原始进程收据确认候选和输入。浮点减法把负边界算成 `-0.10000000000000003`，原代码对绝对值的比较随之越过门槛。 | 修正差额计算和阈值比较。新十进制候选实际复验了 ±0.09、±0.10、±0.11，六项均符合独立判据。 [旧候选计算位置](../experiment/candidates/float_compare.py#L13-L17) · [修复位置](../experiment/candidates/decimal_compare.py#L14-L18) |
| **C，两类问题并存** | **两条发现都须保留。** 负边界的错断言恰好接受错误的代码输出，报告显示该条通过。独立判据逐项比对后，仍能看到断言和行为各自违约。 | 分别修预期和计算。仅修测试仍留下代码缺陷，仅换正确候选仍留下测试预期错误；两项修正并应用同一组六项复验后才关闭。 |
| **D，证据不足以归因** | **证据不足，阻断。** 输出和两条红灯可见，原证据缺候选摘要、运行身份和命令。该视图只能证明收到一份异常结果。 | 获取可绑定的原始收据，或对确定候选重新取证。本实验另跑两条原边界，新收据证实旧浮点候选在本次新运行有缺陷，原收据依旧缺归属。 |

## Skill 的能力边界

实验脚本对四组均给出了不同且可复算的归因。A、B、C 的通用决定都为 `fail`，D 为 `insufficient_evidence`。四份如实归因的正式审查记录均通过当前 Skill 校验器。为了检查校验器覆盖范围，另造两份 A 组记录：证据指针损坏的记录被拒绝；结构和原件引用正确、却把红灯直接写成代码缺陷的记录被接受。现有校验器能检查记录一致性，代码缺陷归因仍需核对判据和实际证据。金融配置里的历史 `product_fail` 名称沿用既有格式，结论仍须逐条读依据。 [如实记录](generated/assessments/A.json) · [故意错归因的对照](generated/assessments/A-false-code-defect.json) · [坏引用对照](generated/assessments/A-broken-reference.json) · [Skill 记录约定](https://github.com/yangbobo2021/standards-driven-acceptance/blob/f16fa17025e23511b798f715663cd03c73470c96/references/assessment-record.md#通用审查记录)

本轮评估终审归因与复验关闭，包含 12 次本地候选进程调用和六份正式记录校验，归因及复验均由脚本计算。复核重新运行了两种候选并逐字节对照全部输出，同时抽对 C 的负边界和 D 的未绑定收据。结论适用于本需求及冻结的输入和候选。模型自由文本归因、其他需求和实际生产放行不在本轮测量范围内。保留此组回归用于后续验收规则强化。

## 复现

归档使用 Python 3.14.2 和冻结的 Skill 提交。在实验仓库根目录运行，`recheck` 须是新目录。

```sh
scratch=$(mktemp -d)
python3 -B finance-failure-attribution/run.py /path/to/standards-driven-acceptance --output "$scratch/recheck"
diff -qr finance-failure-attribution/generated "$scratch/recheck"
```
