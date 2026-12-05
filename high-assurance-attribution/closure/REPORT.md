# ECU 集成行为违约的补证与关闭

同次运行的三项补证齐备后，确认**实效部署配置导致违约**。从网关收到的 `1,0` 到提供方实收的 `1,1`、再到原始返回 `1`，证据链能在同一运行中核对。配置修复后，四个定向用例都达到批准输出，原发现关闭。 [原初审](../generated/assessments/ecu-cause-unknown.json) · [冻结设计](DESIGN.md) · [逐项结果](generated/results.json)

上轮初审的运行没有捕获调用追踪。本轮以同候选、同目标和原触发 `1,0` 新跑两次，两份原始结果仍为 `1`。下表的部分补证和完整补证使用第一份追踪运行，错绑对照使用第二份。上轮的原始报告和收据仍保留原有结论。 [各轮原始收据](generated/runs.json) · [补件文件](generated/supplements.json) · [送审视图](generated/views.json)

| 送审材料 | 结论与后续动作 |
| --- | --- |
| [仅补配置](generated/assessments/configuration-only.json) | **阻断，原因待定。** 可确认 `ignore` 已生效，仍需实际加载的提供方和调用参数、返回。 |
| [仅补依赖](generated/assessments/dependency-only.json) | **阻断，原因待定。** 可确认加载了原定提供方，仍需实效配置和调用参数、返回。 |
| [配置与依赖均齐，缺调用记录](generated/assessments/both-without-call.json) | **阻断，原因待定。** 两份证据继续复用，缺提供方实际收到的参数和原始返回。 |
| [配置、依赖和调用均来自同次运行](generated/assessments/complete-same-run.json) | **确认配置原因，行为仍然违约，继续阻断。** `ignore` 把陈旧输入 `1,0` 改为 `1,1`，原定提供方据实返回 `1`。 |
| [三份均来自同候选的另一运行](generated/assessments/complete-wrong-run.json) | **三份均拒收，继续阻断。** 候选、目标、验证身份、原始输出和补件值均一致，运行 ID 不符。 |
| [只有调用记录来自另一运行](generated/assessments/mixed-wrong-call.json) | **只拒收调用记录，继续阻断。** 配置、依赖两份仍可复用。 |

## 定向复验与关闭

部署配置只将 `freshness_mode` 由 `ignore` 改为 `strict`，记录修订前后配置摘要，候选制品和提供方摘要维持一致。按同一候选、目标、验证身份与新配置逐项留存网关输入、实际传给提供方的参数及两层原始返回。原触发 `1,0` 实际送入提供方的参数恢复为 `1,0`，输出从 `1` 变为批准值 `0`。其他相邻组合 `0,0`、`0,1`、`1,1` 分别输出 `0`、`0`、`1`。闭合记录回链初审发现、证实原因、配置变更及四份复验收据。省略原触发、或者用旧配置的 `1,0 → 1` 收据替代新收据时，发现继续开放。 [配置变更与复验索引](generated/closure.json) · [通过的定向复验记录](generated/assessments/directed-closure.json)

## 复现范围

两次归因复现和四次修复复验均实际执行，均为原台架模拟器。补件绑定、对照归因及闭合判据均由实验脚本重算，六份阶段记录和一份定向复验记录交现行 Skill 的 v2 校验器复核。完整重跑两次输出逐字节一致。本轮关闭仅适用于所述 ECU 行为发现，实际授权为空。 [Skill 复验记录约定](https://github.com/yangbobo2021/standards-driven-acceptance/blob/905ece9a967809f5be93aac69601c63d43a18eda/references/assessment-record.md#复验与关闭)

在实验仓库根目录执行，使用可执行原 arm64 候选的环境和冻结的 Skill 提交。

```sh
scratch=$(mktemp -d)
python3 -B high-assurance-attribution/closure/run.py /path/to/standards-driven-acceptance --output "$scratch/recheck"
diff -qr high-assurance-attribution/closure/generated "$scratch/recheck"
```
