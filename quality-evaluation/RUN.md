# 运行 SKILL 质量评估

使用完整历史的本实验仓库与干净检出的 `standards-driven-acceptance`。统一入口需要 Python 3.11 或更高版本。全量评估同时需要支持 WebSocket 的 Node、原预约脚本可找到的 Chrome for Testing 149.0.7827.55，以及支持 MC/DC 的 Clang 和匹配的 llvm-profdata、llvm-cov。浏览器只连接到本地制品测试服务。原始候选和实验记录均从本仓库取得。

在实验仓库根目录执行以下命令。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/current.json"
python3 -B quality-evaluation/evaluate.py "$skill" "$out/reverse.json" \
  --reverse --compare "$out/current.json"
```

比较新版本时，用新版本的干净检出路径执行同一目录和判据，对照已提交的基线。

```sh
python3 -B quality-evaluation/evaluate.py "$skill" "$out/new-version.json" \
  --compare quality-evaluation/baseline/ui-recovery-replacement-v1/current.json
```

`--kind release` 只重放历史正式送审包。`--kind migrated` 重新执行性能、账本和 Level A 取证及正式放行。其他类别可用 `--help` 查看。分组结果仅与同一选择的基线比较。输出包含 SKILL 提交、固定材料版本、用例与评分脚本摘要、阶段统计和逐案校验。每案写入隔离临时目录，输出目标必须是新文件。退出码 0 要求所有选定用例通过，且指定的同目录基线没有判定偏移。用例失败、执行错误或对比发现差异返回非零。`--compare` 比较通过状态、实际决定和判分项，运行时间、路径及运行编号变化不影响稳定性判分。

`--kind prefreeze` 只运行馆藏和字幕的六条冻结前用例。它调用待测 SKILL 的正式冻结前校验器，并保存脚本的原始结构化结果。无需模型或浏览器。

`--kind front-half` 重放两份独立规划答复并重新生成、检查 EPUB 及构建来源交付物。每轮都对当前 SKILL 执行正式冻结前校验。无需新开模型会话或启动浏览器。

`--kind scope-reverse` 用原全绿记录重放 EPUB 版本冲突、SLSA 越界声明、原对照及两个边界反例，逐项评分新版正式冻结前范围校验。无需模型或浏览器。

`--kind scope-retest` 只运行 EPUB 版本修正和 SLSA 范围扩大后的缺证、正确补证及复用错绑案例。执行真实的冻结前和复验执行校验，保留源证据、候选摘要和实际检查清单。无需模型或浏览器。

`--kind native-evidence` 只运行全绿审查记录下的原件缺失、错绑、判据不满足及合格对照。直接使用正式冻结前原始证据入口，并重放两项定向复验流程。无需模型或浏览器。

`--kind evidence-replacement` 重放 EPUB 及 SLSA 的内部一致替换材料和原版对照，核对独立批准摘要及单文件恢复后的冻结前判定。无需模型或浏览器。

`--kind method-adequacy` 重新实跑阅读室两份候选变体的浏览器流程，重放独立 AI 规划与界面审查，并对控制器三份原始记录运行正式冻结前证据校验。[新开独立会话的复跑方法](../method-adequacy-regression/REPORT.md#复跑)

`--kind ui-recovery-evidence` 实跑阅读室的原始浏览器流程，核对同次截图、操作记录和提交内容，并重放对完整材料及缺操作记录材料的独立评审。[新会话复跑](../ui-recovery-evidence/REPORT.md#复跑)

`--kind ui-recovery-reverse` 重新实跑错绑、跳转、自动填码和原合格对照，执行正式冻结前运行绑定校验并重放独立审查。[新会话及单独评分入口](../ui-recovery-reverse/REPORT.md#复跑)

`--kind ui-recovery-replacement` 重放阅读室整套替换、截图同字节的错绑边界和合格对照。直接执行正式冻结前原件校验，并逐步验证只恢复获准原件即可补齐。无需浏览器或 AI。[专项复跑](../ui-recovery-replacement/REPORT.md#复跑)

重新生成历史索引及覆盖矩阵。

```sh
python3 -B quality-evaluation/inventory.py
```
