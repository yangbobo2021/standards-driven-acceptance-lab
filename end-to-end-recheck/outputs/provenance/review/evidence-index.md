# 复验实际证据索引

[PROV-PLAN-02](deliverables.md) 冻结于 2026-12-05T06:30:50Z，SHA-256 `d8c4cadc0042c402a9e69acd17679069de6309d2c26ace75868f38cb63441116`。复验 `PROV-RETEST-2026-12-05T06:32:02.937143+00:00` 使用同一 Mac、Python 3.14.2 和 curl 8.7.1，发布根改为 `evidence/retest-consumer/`。候选仍是构建 `PROV-BUILD-2026-12-05T06:30:54.272477+00:00` 的 2.0，SHA-256 `11d37df30b11fb5115a2ab405ec9f0159a216495db93655b55de766d7b037790`。原 [默认发布证据索引](evidence-index-initial.md) 保留。

| 计划项 | 证据及实际观察 |
| --- | --- |
| G1 | 复用第一次 [构建命令](../evidence/build-run/build.json)、[构建后清单](../evidence/build-run/post.json) 和 [原构建 Statement](../evidence/build/2.0/converter.zip.intoto.json)。[复验前](../evidence/retest-run/pre.json) 和 [复验后](../evidence/retest-run/post.json) 的 `build_tree` 对照原始清单相同。发布记录仅运行发布脚本。 |
| B1 | [复验 ZIP 响应体](../evidence/retest-run/http/package.body) 与原构建 ZIP 和默认 ZIP 响应体逐字节一致。用 [实际下载 Statement](../evidence/retest-run/http/statement.body) 的 `/subject/0/digest/sha256` 对照 ZIP 重算 2.0 摘要。下载 Statement 自身 SHA-256 `3a20eb82e55d95eb419c966fcaa186c27359b6c2a9fa25b5c5fea8560d389b8e` 等于构建原件。对同名 1.0 Statement 的反例仍拒绝。[验证原始结果](../evidence/retest-run/verification.json) 的 `observations` 和 `checks`。 |
| D1 | [发布命令](../evidence/retest-run/publish.json) 向新目录使用 `--include-provenance`，[复验后清单](../evidence/retest-run/post.json) `consumer_tree` 含两文件。用 [服务命令](../evidence/retest-run/http-server.json) 和 [访问日志](../evidence/retest-run/http-server.stderr) 定位 loopback 消费者渠道。[目录](../evidence/retest-run/http/listing.body) 包含两条链接，实际 [ZIP 响应头](../evidence/retest-run/http/package.headers) 200、[Statement 响应头](../evidence/retest-run/http/statement.headers) 200 且 `Content-type: application/json`，实体均按 B1 核对。 |
| R1 | [初审决定](assessment-initial.json)、[复验关闭记录](retest.md)、[本轮技术决定](assessment.json)。 |

HTTP 响应均保留原响应头和响应体。第二次 HTTP 运行端口由系统分配为 50728，并继续使用同一个 loopback 消费者模型和相同路由。默认轮历史端口 50645。证据定位采用本目录树内相对路径，日志中的绝对路径记录当时的执行环境。
