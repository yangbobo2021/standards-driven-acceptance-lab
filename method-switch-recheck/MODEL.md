# 同一语法义务的源码及模型对应

[候选源码](../method-guidance-recheck/outputs/current/acceptance/candidate/compare.py)第 10 行先检查参数数量，再按顺序对每个参数调用 `re.fullmatch`。该表达式的入口、完整守卫、只打印错误及提前返回的 AST 在 [验证脚本](dfa.py) 中被校验到候选摘要。词法模型判定单个候选金额字符串是否被完整接受。

| 原实现观察 | 自动机模型和范围 |
|---|---|
| 可选 ASCII 负号和 1 至 12 个 ASCII 整数位 | 实现机允许从起点进入可选负号状态，然后以计数状态接收一至十二位；单独的需求机根据[项目约定](../end-to-end-check/inputs/finance/requirements.md)枚举符号与整数位数的模板。 |
| 字面小数点和恰为两位 ASCII 小数 | 实现机必须先遇到点，再进入第一位小数，第二位才到接受状态。任何其余输入进入拒绝汇点。 |
| 拒绝 Unicode 数字等其它字符及过长输入 | 每对自动机使用同一个完整字母划分。ASCII 负号、ASCII 点、ASCII 数字、非 ASCII Unicode 十进制数字、其它字符各用代表元。后两类都拒绝。穷尽可达状态对及其全部转移覆盖任意输入长度，含拒绝汇点的循环。 |
| 非法参数的 CLI 行为 | 复用原候选四种守卫分区及其 CLI 见证。参数个数不符，左参数非法，右参数非法，以及两个合法参数。候选前置检查决定前三类直接输出错误及退出。复用的是原始源码和守卫见证，因此要以本轮词法等价闭合全域语法及拒绝义务。 |

审查按记录的已展开状态对，核对每条转移及其后继。可达闭包未闭合时仍存在尚未兑现的保证，只有空前沿且无接受性差异才能证明语言相同。真实 CLI 的观测只覆盖操作系统可表示的 argv 及本地声明的环境。数值端仍依赖原 CPython、Decimal 上下文及[已核对的原证明与实现对应](../method-guidance-recheck/outputs/current/acceptance/review/proof-mapping.md#整分运算)。本轮自动机无需调用 CLI 或 SMT 求解器。

正则语义和默认行为见 [Python 3.14 正则文档](https://docs.python.org/3.14/library/re.html)。
