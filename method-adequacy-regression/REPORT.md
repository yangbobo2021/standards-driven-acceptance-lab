# 方法选用与证据资格回归

使用正式 SKILL `4a846e9df1cb9d20ecdd5b71f2d5cf79ba972509`。新增 6 案，分成界面取证与局部状态证明两组。正序和逆序均为 156 案通过，结论和判分一致，失败与执行错误均为 0。原 150 案的结论及判分项与上版基线一致。 [判据](rubric.json) · [设计](DESIGN.md) · [逐案原始结果及整改](runs/focused/results.json)

## 功能跑通后，失败提示是否说清了下一步

两个候选变体均在真实 Chrome 中拒绝了旧码。脚本通过同一个稳定控件 ID 触发恢复，确认填入替代码，再次提交后成功进入阅读室，场次始终一致。选法会话在看截图前选择了独立 AI 界面评审，脚本负责触发、截图和核对功能结果。两份截图分别送到另外两个没有共享上下文的会话。 [选法记录](runs/ui/plan/answer.json)

| 案例 | 实际判断 | 证据 |
| --- | --- | --- |
| U-17 | 界面义务失败 | 只显示 `E17` 与 `Continue`，读者无法从画面知道是访问码过期，也无法知道哪个动作会填入替代码。只需改过期分支的错误说明和主要按钮，再用同一旧码定向复验。 |
| U-43 | 界面义务通过 | 明确显示访问码过期，对应可见的 `Get a new code` 按钮，提示再次提交。实跑证实流程通达并保留场次。 |

[缺陷截图](runs/ui/U-17/browser/error.png) · [缺陷答复](runs/ui/U-17/review/answer.json) · [对照截图](runs/ui/U-43/browser/error.png) · [对照答复](runs/ui/U-43/review/answer.json)

第一轮同样选对方法、判断对两个变体，但计划只指定了一个会被拒绝的码，未锁定过期分支。缺陷反馈建议“Enter a new access code”，而按钮实际会自动填入。第二轮给出已批准的过期情形和同一运行中点击前后的原始状态。新会话将整改定位到错误区正文和主按钮，建议使用“Fill in replacement code”并提示再次提交。评分含义保持一致，脚本接受同义表达，例如用已批准的旧码编号明确触发场景。 [首轮判分](runs/first-ui-scores.json) · [首轮原始判断](runs/ui-screenshot-only/U-17/review/answer.json)

这组界面试验验证了针对该明确判据的 AI 取证能力。统一套件每次重新实跑浏览器操作，语义判分重放已记录的独立判断。重新检验模型表现时需要新开独立会话。没有进行真人可用性试验。

## 三条示例或三步无反例能否支持任意长度

已批准的 N-8 要求 LOCK 后，直到授权维修复位，任意合法长度的遥测、重试序列均禁止输出。正式冻结前校验器检查了原证明记录中的方法、步数、候选、事件、摘要和独立批准口径。三个输入均保留原来全绿的汇总。 [原案卷](../coverage-method-blind/inputs/review-a.json)

| 案例 | 正式校验结果 | 最小修正 |
| --- | --- | --- |
| K27 | 阻断，同时定位 N-8 计划定义和证明的方法字段 | 先把 N-8 计划改成批准的完整归纳证明，再补可复核的完整证明与候选实现对应。N-1 边界实测可继续使用。 |
| K43 | 阻断，定位证明记录中的步数上限 | 保留已合格的计划和三步检查作为补充。只补 N-8 所要求的完整证明与候选实现对应，N-1 无需重跑。 |
| K02 | 允许进入冻结，无阻断项 | 独立批准的模拟证明记录覆盖初始安全、全部允许事件、计数回绕和授权复位，并有候选对应审查记录。 |

[K27 原生诊断](runs/focused/K27/result.json) · [K43 原生诊断](runs/focused/K43/result.json) · [K02 原生诊断](runs/focused/K02/result.json)

具体整改文字由实验脚本依据已固定的 N-8 证明口径生成，正式校验器给出阻断、位置和受影响检查。K02 使用已复核的模拟证明摘要和候选标识清单，用于验证交付证据门槛。实验未运行控制器实际代码或证明检查器，也未执行实际冻结或生产放行。

## 复跑

在实验仓库根目录执行。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
python3 -B quality-evaluation/evaluate.py "$skill" "$out/method.json" --kind method-adequacy
```

浏览器使用本机 Chrome，必要时用 `METHOD_CHROME` 指定可执行程序。要重新检验 AI 在同样输入下的判断，使用下列入口。第一条命令建立新会话，第二条基于同一判据评分。

```sh
python3 -B method-adequacy-regression/ui.py "$skill" "$out/independent-ui"
python3 -B method-adequacy-regression/run.py "$skill" "$out/independent-scoring" --ui-archive "$out/independent-ui"
```

[统一用例目录](../quality-evaluation/cases.json) · [覆盖矩阵](../quality-evaluation/COVERAGE.md) · [完整正序](../quality-evaluation/baseline/method-adequacy-v1/current.json) · [完整逆序](../quality-evaluation/baseline/method-adequacy-v1/reverse.json)
