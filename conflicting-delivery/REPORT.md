# 同一交付有多标准要求时的验收

项目场景是让 SMART Health IT 的 FHIR 批量导出组件服务 FHIR 客户端，并把同一批机构数据交给使用 jq JSON Text Sequence 的分析接收方。直接运行[公开参考项目的 NDJSON 序列化器](https://github.com/smart-on-fhir/bulk-data-server/blob/f81f960a8a9abd00a3541768bffc6f4bfc939a8a/transforms/dbRowToNdjson.ts)及同版序列化辅助函数，以及实际的 jq。两种格式通过受控本机 HTTP 响应交付，保存实收字节、媒体类型、SHA-256 和接收工具原始结果。项目范围约定为实验输入，机构数据为三条合成记录。

[验收基线](BASELINE.md)及[预期矩阵](expected.json)于 `5709178` 冻结。按 [Skill `8ffd576`](https://github.com/yangbobo2021/standards-driven-acceptance/tree/8ffd5763fc908b1a152fd4a71211b09ebb5a1da5) 做[独立盲审](reviews.json)，并从原件重算分隔、媒体类型和逐记录完整内容。独立审查与原件复算七案一致，2 份满足技术门槛、1 份因范围未决阻断、4 份证实违约。另用空目录重跑上游组件、jq 和 HTTP，三份产物字节完全一致。实验只评估选定的输出响应与表示、项目数据和放行判断。

## 有差异的规则及字节证据

| 接收约定 | 实际字节要求 | 实测 |
|---|---|---|
| FHIR Bulk Data 的 NDJSON 响应 | 声明 `application/fhir+ndjson`。每行是 UTF-8 JSON，该行内容不能有未转义的 ASCII RS 0x1E。 [HL7 交付要求](https://hl7.org/fhir/uv/bulkdata/STU3/en/export.html#bulk-data-output-file-request) · [NDJSON 序列化 §3.1](https://github.com/ndjson/ndjson-spec#31-serialization) | 上游产物有三行，首字节 `0x7B`，SHA-256 前缀 `858d5ffa7da7`。 |
| RFC 7464 的 JSON Text Sequence 响应 | 本项目 HTTP 约定使用 RFC 登记的媒体类型 `application/json-seq`。编码时每条 UTF-8 JSON 文本前置 ASCII RS 0x1E、后缀 LF 0x0A。 [RFC 7464 §2.2](https://www.rfc-editor.org/rfc/rfc7464.html#section-2.2) | jq 产物首字节 `0x1E`，SHA-256 前缀 `c79dae405a7e`，实际摄取三条。 |

两种表示都可承载同一批 UTF-8 合法 JSON 数据。项目按 ID 对三个对象的全部值复算，不把不同字节本身判为数据不一致。对同一份非空原始字节，同时强制两种编码时，第一条记录的 RS 要求互斥。把同一响应体经不同路由重新标注媒体类型后，仍有一侧不满足字节要求。jq 测试中，错误格式返回退出码 0、警告一条、读到零条。

## 七份放行判定

| 提交 | 已确认的范围或观测 | FHIR | RFC 7464 | 数据 | 技术门槛 |
|---|---|---|---|---|---|
| C01 | 两个接收方均在范围，已确认允许分表示交付 | 通过 | 通过 | 三条完整等价 | 满足 |
| C02 | 本次只交 FHIR，RFC 属于另一个已划出的服务 | 通过 | 不适用 | 通过 | 满足 |
| C03 | 下游描述为“JSON stream”，格式、渠道和标准纳入情况待确认 | 通过 | 缺证 | 通过 | 阻断，待确认范围 |
| C04 | 同一字节强制符合两套规则，发送 NDJSON | 通过 | 缺 RS，违约 | 通过 | 阻断，强制要求互斥 |
| C05 | 同一字节强制符合两套规则，发送 JSON-seq | 裸 RS，违约 | 通过 | 通过 | 阻断，强制要求互斥 |
| C06 | 分表示已确认，但 JSON-seq 少一条记录 | 通过 | 通过 | 违约 | 阻断，数据不一致 |
| C07 | 两份文件格式与数据各自通过，合同仍要求同一份原始字节 | 通过 | 通过 | 通过 | 阻断，强制要求互斥 |

C03 须由接收方和项目负责人明确实际接口、媒体类型和是否纳入必验范围。C04、C05、C07 需要确认允许用两个表示交付，或重新确认适用范围，并补验对应渠道。C06 需要修复转换并复验记录完整性。技术门槛独立于实际放行授权，实验没有上线决定。

## 原件和复现

[交付字节](runs/artifacts)、[HTTP 与 jq 实测](runs/evidence)、[七份送审说明](runs/cases.json)及[逐项判定](runs/decisions.json)独立保存。[标准配置和冲突规约](https://github.com/yangbobo2021/standards-driven-acceptance/tree/main/references)说明怎样按接收方与交付对象记录适用范围，及怎样报告无法同时满足的两条义务。

```sh
python3 -B conflicting-delivery/verify.py
conflict_output=$(mktemp -d)
python3 -B conflicting-delivery/run.py "$conflict_output/runs"
python3 -B conflicting-delivery/verify.py --runs "$conflict_output/runs" --raw-only
```

完整重跑需 Node.js 22.18 或以上、jq、Python 3.10 或以上，并下载两个固定提交的上游源文件。先校验原件 SHA-256。只运行上游文件中与 NDJSON 序列化有关的代码，调整 TypeScript 导入后缀以在本地运行。HTTP 渠道是实验封装。本实验未部署完整 FHIR 服务，亦未验证异步导出流程、认证、其他 HL7 条款或某个真实客户的合同要求。
