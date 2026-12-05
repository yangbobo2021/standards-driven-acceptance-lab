# 批量 FHIR 导出到流式摄取的交付验收

选择 SMART Health IT 的公开 Bulk Data Export 参考项目作为 FHIR 导出侧，分析侧使用 jq 的真实 JSON Text Sequences 模式。实验接收方约定是受控样本，资源为虚构 Organization，测试新增接入场景对交付件的约束。固定使用以下条款，结论限于输出文件、HTTP 响应和约定的数据一致性。

| 依据 | 适用条件 | 必验要求 |
|---|---|---|
| [HL7 FHIR Bulk Data Access STU3 §Bulk Data Output File Request](https://hl7.org/fhir/uv/bulkdata/STU3/en/export.html#bulk-data-output-file-request) 与 [NDJSON §3.1](https://github.com/ndjson/ndjson-spec#31-serialization) | 对外承诺 Bulk Data 的 NDJSON 响应时。HL7 允许选择支持其他请求格式，原 NDJSON 能力仍须提供。 | HTTP 200、`application/fhir+ndjson` 和 UTF-8。每行一个完整 JSON 资源，以 LF 分隔，可接受 CRLF，JSON 文本内容不得含裸 RS。 |
| [RFC 7464 §2.2 与 §4](https://www.rfc-editor.org/rfc/rfc7464.html#section-2.2) | 接收方明确要求 JSON Text Sequences 表示时。 | 本项目约定 HTTP 媒体类型为 RFC 登记的 `application/json-seq`。编码器为每条 UTF-8 JSON 文本显式写入前导 RS 0x1E 和尾部 LF 0x0A。工具能否容错读取不能替代编码规定。 |
| 项目数据不变量 | 任一已交付表示。 | 恢复三条完整 Organization 记录，以 ID 和完整对象值核对。并列表示来自同一批数据，不能漏行、重复或改变资源内容。 |

技术门槛要求所有确认适用的强制项符合，影响必验集合的未决范围和已知强制条款冲突均阻断。如果“同一交付物”指同批记录，可在当前批准交付范围允许的前提下提供两种格式。若确认要求同一份非空文件原始字节同时满足两规范，第一记录的分隔规则无法兼得。任何改送两个文件或缩小范围均需项目委托方确认，不改变标准本身。实验与上线授权分离。

冻结七个送审变化，覆盖两个接口确实共同纳入且渠道可分、已确认 RFC 仅适用其他交付范围、描述模糊需确认、明确同字节冲突的两种候选、分表示数据不一致、以及未获范围调整批准的分表示。实际执行来自固定输入，证据独立复算。
