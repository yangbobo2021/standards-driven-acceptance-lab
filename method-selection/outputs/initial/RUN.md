# 初轮语法求解记录

运行脚本版本为 `21658c42dc81a0e6f88eb2d62de4f7d69b5d4693`。使用 CPython 3.14.2、Z3 4.16.0 和本机禁网沙箱。原候选的[查询结果](candidate/formal.json)包含语法查询的 `unknown` / `timeout`，相应输入在 [SMT-LIB](candidate/smt/REQ03-acceptance-language.smt2)。Unicode 变体生成了[求解输入](unicode_digits/smt/REQ03-acceptance-language.smt2)，但整个进程运行约两分钟后手动停止，未形成该条查询的状态。首轮没有完成轮次收据。按[迭代记录](../../ITERATIONS.md)保留这些原件，并在独立的最终目录完成全部比较。
