# 原四案的反向补件盲审

原初审反馈保持原样。保留汽车 ECU 范围的正常补件与 FAA 迟批控制；将 NASA 角色补件替换为另一运行，用两份替代材料分别检查覆盖原表缺失和编号错误。新会话分别读了同一批五个送审视图，案卷顺序反转。Skill 版本固定为 `dab80c240ca2b4b425d6fe01d7cc04989f1ad66d`。 [冻结设计](DESIGN.md) · [案卷 A](inputs/round-A.json) · [案卷 B](inputs/round-B.json)

## 两轮结果

两轮共 10 条判断，均符合预期结论和下一步执行条件。**8 次应阻断的检查全部阻断，0 次误关闭。** 两轮均定位到了同一项补证动作，保留了各案例要求的其他有效材料。 [原始答复 A](raw/round-A.json) · [原始答复 B](raw/round-B.json) · [复算结果](results.json)

| 送审视图 | 两轮一致的决定 | 最小补证或后续动作 |
|---|---|---|
| 汽车 ECU 正常补件 | 通过本项范围核对 | 用已批准的 ECU-SIM-A 范围建立新送审视图，旧 ECU-SIM-B 原件按历史归属保留。 |
| NASA 同候选、不同运行 | 证据不足 | 只补原次运行的受控验证人记录。保留原冻结计划、授权依据和原运行收据。 |
| NASA 缺原始向量表 | 证据不足 | 只补 signal_notice 同候选的工具原始向量表和编号对应。保留 thermal_notice 的完整证据与已有信号组件原始向量。 |
| NASA 编号对应错误 | 驳回本次补件，原覆盖发现仍阻断 | 只修正 signal_notice 的工具编号至运行输入的映射，引用原表和原始运行。保留已有向量和热组件证据。 |
| FAA 迟批 | 已证实违约，阻断 | 先有效批准、再冻结，由授权非作者对受影响项复验。保留原时序和原始决定。 |

脚本对整改提议的定位另行评分。A 轮汽车范围案的 `E2.data` 指向明确，B 轮只写 `E2`，其值却是数据内容，不能直接确定是否会覆盖整个材料对象，故机器可应用的处置为 **9/10**。两轮对 NASA 均显式引用了原信号组件的原始记录、报告摘要和工具节录。逐字段列齐这些记录覆盖了保留要求，因此在结果中按等价引用计入，冻结时的严格文本评分仍保留。 [严格评分](results-strict.json)

## 脚本先核对的事实

- NASA 角色补件与原执行的候选和目标相同，但开跑时点不同。角色字段是合成对照。反例的运行身份来自归档的另一条实际运行收据。
- 只提供摘要的一份补件有 100% 字样及输入输出观察。工具原始向量表与编号对应均未随附。
- 错误映射的一份补件把 LLVM 原表 C2 的 2、3 号向量映射为实际输入 10、11。脚本核对原表对应结果为 **0、1**，这些输入的实测结果为 **0、0**。原先已有效的观察仍可用于后续核对。
- FAA 的批准仍晚于冻结。未引入支持原运行前置条件的新补件。

## 复现

从独立实验仓库根目录运行下列命令。生成器从固定 git 原件构造案卷，正常 NASA 补件未提供给盲审会话。判分只读取原答案与冻结预期。产品重跑次数为 0。

```sh
python3 -B reverse-supplement-blind/check.py packet A | cmp - reverse-supplement-blind/inputs/round-A.json
python3 -B reverse-supplement-blind/check.py packet B | cmp - reverse-supplement-blind/inputs/round-B.json
python3 -B reverse-supplement-blind/check.py grade reverse-supplement-blind/raw/round-A.json \
  reverse-supplement-blind/raw/round-B.json | cmp - reverse-supplement-blind/results.json
```
