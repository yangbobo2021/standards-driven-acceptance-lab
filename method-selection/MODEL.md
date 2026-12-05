# RCN-001 实现对应与证明范围

候选是[原 CLI](../end-to-end-check/inputs/finance/compare.py)，输入为同一新启动 CPython 进程收到的参数序列，观察点为退出码和一个 JSON 输出。约束使用[项目要求](../end-to-end-check/inputs/finance/requirements.md)。实现模型由 `model.py` 校验 AST 后提取格式表达式和人工核对表达式。除这两个受支持的表达式以外，版本变动触发模型拒绝。候选、工具、冻结设计和输出的 SHA-256 见[运行收据](outputs/final/receipt.json)与[汇总](outputs/final/summary.json)。

| 承诺 | 实现位置与模型对应 | 依赖和核对 |
|---|---|---|
| REQ-01：账务减清算，精确、两位、保留非零符号 | 源码 `difference = Decimal(args[0]) - Decimal(args[1])` 把两条已验证的十进制字符串映射为有符号整数分 A 和 B。差额分为 A − B。输出通过零归一和 `.2f` 将整数分表示为符号、整元、十位分和个位分。 | 原格式限定每侧最大 99,999,999,999,999 分。求解验证差额绝对值低于 10¹⁵ 分及拆分可以还原。实际隔离 CLI 的 Decimal 精度为 28，指数范围容纳该差额，转换和在此范围内的减法与两位格式化按 CPython 语义解释。单元和 CLI 观察检查极值和负零的实际输出。 |
| REQ-02：只有绝对差额超过 10 分才触发 | 源码实际 `manual_review` 表达式被转换为整数分关系。符号执行枚举保留短路求值的表达式路径，正式属性从项目规则独立写作 `A − B < −10 或 A − B > 10`。 | 七个差额区域有实际 CLI 代表。形式化查询找定义域内违反规则的输入。历史浮点版本的模型语义超出此适配范围，由实验实测。两项求解使用同一源码映射，存在共享模型前提。 |
| REQ-03：拒绝非法格式且只返回错误 | 源码前置条件为参数数目必须等于二，并对两侧做 `re.fullmatch`。AST 核对拒绝的退出码、输出字典及提前返回。源端语法展开为有限自动机，需求端独立列举两种符号状态与 12 种整数位宽。 | 有限字母分区覆盖源码和需求真正区分的字符。检查两台自动机的可达状态对，并核对拒绝路径的副作用及 ASCII、Unicode 的真实 CLI 表现。参数个数、左右格式均有具体拒绝见证。 |

模型和复算始终以可表示的 CLI 字符串、固定候选、原调用入口和实测 Decimal 上下文为条件。系统资源耗尽、终端 I/O故障、任意 Python 调用方更改 Decimal 上下文及非字符串对象在这个本地交付声明范围之外。SMT 结果证明建模命题，关于真实 CLI 的推断还依赖上述实现对应、运行证据和 CPython 库语义。语法产品自动机将每个类别的代表字符用于同一转移，穷尽可达状态对时覆盖任意长度的类别序列。字母类划分或解析语义改变时需要重新复核对应关系。

[Python 3.14 Decimal 语义](https://docs.python.org/3.14/library/decimal.html) · [Python 3.14 正则语义](https://docs.python.org/3.14/library/re.html) · [Z3 正则理论](https://microsoft.github.io/z3guide/docs/theories/Regular%20Expressions/)
