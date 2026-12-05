# 首轮实际证据索引

冻结计划 [PROV-PLAN-02](deliverables.md)，自身 SHA-256 `d8c4cadc0042c402a9e69acd17679069de6309d2c26ace75868f38cb63441116`，核验文件 [plan-freeze.sha256](plan-freeze.sha256)。环境为 macOS 15.3.1 arm64、Python 3.14.2、curl 8.7.1，用 Python SimpleHTTP 在 IPv4 loopback 比较真实消费者视图。构建运行 `PROV-BUILD-2026-12-05T06:30:54.272477+00:00`，默认发布 `PROV-DEFAULT-2026-12-05T06:30:54.369091+00:00`。候选 `converter.zip` 2.0 SHA-256 为 `11d37df30b11fb5115a2ab405ec9f0159a216495db93655b55de766d7b037790`。

| 计划项 | 核验位置与实际观察 |
| --- | --- |
| G1 | [构建前](../evidence/build-run/pre.json) `output_root_exists=false` 与实际脚本摘要，[命令与退出](../evidence/build-run/build.json)，[构建后](../evidence/build-run/post.json) `build_tree`。原始 [ZIP](../evidence/build/2.0/converter.zip) 和 [Statement](../evidence/build/2.0/converter.zip.intoto.json) 由 [构建代码](../baseline/build.py#L13) 同一调用生成。结构、描述与 release 在原文件 `_type`、`predicateType` 和 `predicate` 下定位。 |
| B1 | [包响应头](../evidence/default-run/http/package.headers) 200，[下载 ZIP](../evidence/default-run/http/package.body) 的摘要与原构建 ZIP 和 Statement `/subject/0/digest/sha256` 一致。[复算](../evidence/default-run/verification.json) `observations` 与 `checks.zip_identity_and_binding`。用于同名反例的 [1.0 Statement](../evidence/build/1.0/converter.zip.intoto.json) 声明 `466ccf5981c33364c84071880ae45abc51c565cb6dde37c3bbcaa1b830977c0f`，与所下载 2.0 不同。此轮已绑定的 Statement 来自原构建输出。 |
| D1 | [默认发布命令](../evidence/default-run/publish.json)、[消费目录清单](../evidence/default-run/post.json) `consumer_tree`、[服务器参数](../evidence/default-run/http-server.json) 和 [请求日志](../evidence/default-run/http-server.stderr) 定位唯一渠道。HTTP [目录响应](../evidence/default-run/http/listing.body) 只有 ZIP，[Statement 响应头](../evidence/default-run/http/statement.headers) 为 404，保留 [原错误响应体](../evidence/default-run/http/statement.body)。缺少的实际材料为 HTTP 取得的配套 Statement，证据表明默认发布漏发。 |
| R1 | [初审决定](assessment-initial.json) 及 [初审冻结清单](initial-freeze.sha256)。 |

采集脚本将响应体按用途保存为 `.body`，保留原字节并以配套响应头识别格式。此次初审没有下载到 Statement。404 的 `text/html` 响应体保留作分发失败证据。
