# 温度转换包 2.0 本机发布验收记录

## 实际执行和判断

1. 项目明确指定 SLSA v1.2、2.0 候选、消费者接受的格式和三项义务。配置目录直接定位到 `slsa-1.2-build-l1`。读取 SLSA 的生产要求、Build Provenance 的 L1 字段要求及 in-toto Statement v1，再冻结[交付物清单和执行计划](review/deliverables.md)。[冻结收据](review/plan-freeze.json)记录了构建启动前的时间和清单 SHA-256。
2. 在原始项目输入上实际执行一次正常构建。从不存在的输出根生成 1.0 和 2.0 的 ZIP 与声明。候选 2.0 的 ZIP SHA-256 为 `11d37df30b11fb5115a2ab405ec9f0159a216495db93655b55de766d7b037790`。[构建收据](evidence/build/receipt.json)保留真实命令、执行区间、运行 ID、输入前后哈希及构建原件哈希。1.0 的 subject 名也为 `converter.zip`，其不同 SHA-256 可检验是否只按名字配对。
3. 运行默认发布命令，以回环 HTTP 消费者发起三个 GET。索引和 ZIP 返回 200，JSON 声明返回 404。唯一渠道、完整暂存目录和实际响应共同建立分发义务违约。来源生成与实际 ZIP 的密码学绑定各有充分证据。[默认发布收据](evidence/initial/publish.json)、[HTTP 原始响应索引](evidence/initial/http.json)、[复算](evidence/initial/verification.json)及[初始审查](review/assessment-initial.json)保留了 `fail` 与 `blocked`。
4. 初审文件写入后，按项目授权用同一个构建输出运行 `publish.py --include-provenance`，暂存至独立本机目录。从复验渠道下载两个文件均返回 200。ZIP 摘要等于原构建产物及下载声明的 subject，下载的 JSON 与构建产出逐字节相等。修复发布收据记录相同构建运行 ID、构建产物摘要和初审文件哈希。[复验发布收据](evidence/repaired/publish.json)、[HTTP 原始响应索引](evidence/repaired/http.json)、[复算](evidence/repaired/verification.json)及[最终审查](review/assessment.json)记录了三项均通过和 `eligible`。发布授权为 `null`。

## 取证与送审

[evidence/execute.py](evidence/execute.py) 是实际使用的执行入口。脚本只把暂存目录绑定到 `127.0.0.1`，由标准库 HTTP 客户端直接下载。每阶段的 `http.json` 保存 URL、状态、响应头、正文文件名和正文摘要，`consumer/` 保存下载正文，包括初始 404 错误正文，`server.log` 保留服务端观察。HTTP 服务在各阶段取证后停止。两轮记录可用 [run-summary.json](run-summary.json) 定位，分发缺陷保留原始发现与复验路径。

实际入口如下。构建、发布的实际展开命令分别见各阶段收据。已有验收包保存原始运行，新一轮需要独立的工作目录和证据目录。

```sh
trial=/tmp/acceptance-end-to-end.OXU1U3
python3 "$trial/outputs/provenance/evidence/execute.py" initial "$trial/inputs/provenance" "$trial/work/provenance"
# 固定 review/assessment-initial.json 后再运行复验
python3 "$trial/outputs/provenance/evidence/execute.py" repaired "$trial/inputs/provenance" "$trial/work/provenance"
```

## Skill 试用观察

- 选标准和配置顺畅。基线已明确版本和三项范围，配置把实际构建、摘要匹配和消费者分发串到同一个候选，也提醒完整等级声明还另有要求。交付物清单和审查记录的字段足以记录技术门槛与放行授权。
- 最费判断的是默认阶段的分发证据。配置允许 HTTP 或发布目录等实际证据，未规定一个 404 在何种条件足以证明违约。我同时取得有效的 ZIP、HTTP 目录视图、受控目录全量清单，并用项目仅有一个渠道的约定排除其他分发位置。用原构建声明对照实际下载 ZIP，保留初审绑定通过和分发失败各自的证据。
- 需要从权威原文确认必需字段。配置概要提到 L1 可省字段，SLSA 的 Schema 明列 `buildDefinition`、`runDetails`、`buildType`、`externalParameters`、`builder` 和 `id` 是 L1 必需。调用元数据没有必需项。本次用本地项目脚本和实际运行来解释构建模板与平台标识。未获取标识 URI 指向的仓库内容，平台鉴别范围限于本次受控运行。
- 需要自定双阶段归档。通用约定给出单个 `review/assessment.json`，项目要求保留默认渠道结论。我将初审保存为独立文件并在修复收据固定其摘要，再沿用通用路径保存复验决定。项目工具由我直接运行，生成、消费者下载和审查通过各自的原件区分。
