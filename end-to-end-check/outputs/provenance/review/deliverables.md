# 温度转换包 2.0 交付物清单与执行前计划

项目基线为 `inputs/provenance/PROJECT.md`。选择 SLSA v1.2，配置 `slsa-1.2-build-l1`。本计划在本地实际构建前冻结。候选是本次正常构建产生的温度转换包 2.0 的 `converter.zip`，构建后以原始字节 SHA-256 固定身份。构建同时生成的 1.0 仅用于检验同名产物混淆。目标环境是项目工具暂存单一消费者目录后，由 Python 标准库在 `127.0.0.1` 随机端口提供的 HTTP 渠道。同一阶段只开放所属目录。范围为来源生成与描述、消费者 ZIP 的密码学绑定、消费者分发三项。

## 依据与范围

- `G` 对应 Build Platform → Provenance generation → Provenance Exists 的生成、构建描述、消费者可接受格式要求。
- `B` 对应同行的密码学摘要识别要求。以真实交付的 ZIP 字节为核对对象。
- `D` 对应 Producer → Distribute provenance。项目规定该 HTTP 目录是消费者取得 2.0 的唯一渠道。
- 项目指定消费者接受 in-toto Statement v1 JSON 和 SLSA Build Provenance。适用结构包括 Statement 的版本、谓词版本、至少一个可定位的 subject 及摘要，还有谓词的 `buildDefinition`、`buildType`、`externalParameters`、`runDetails`、`builder.id`。以构建脚本的构建模板、平台标识和发布标签解释字段。对照 L1 原文处理可缺少的调用元数据和其他可选字段。
- 完整 Build L1 等级声明超出本次范围。技术门槛仅联立上述三项，实际发布授权单独记为 `null`。项目允许局部实验修复。

权威原文为 [SLSA v1.2 Build Requirements 的 Provenance generation](https://slsa.dev/spec/v1.2/build-requirements#provenance-generation)、[Producer 的 Distribute provenance](https://slsa.dev/spec/v1.2/build-requirements#distribute-provenance)、[SLSA v1.2 Build Provenance 的 Schema](https://slsa.dev/spec/v1.2/build-provenance#schema) 和 [in-toto Statement v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)。

## 清单与判据

材料位置相对本验收包。此次暂存目录独占且预期命名由项目发布工具给出。

| ID | 材料及用途 | 依据及程度 | 取得方式与原生格式 | 保存位置 | 验收判据 |
|---|---|---|---|---|---|
| P1 | ZIP，消费者交付物 | 项目及 Provenance Exists，必需 | 从唯一 HTTP 渠道取得 `/converter.zip` 二进制原件 | `evidence/{initial,repaired}/consumer/converter.zip` | HTTP 200，可读 ZIP，包内发布标签为 2.0，SHA-256 与构建候选一致 |
| P2 | 来源声明，消费者交付物 | Distribute provenance 及项目，必需 | 同一消费者渠道取 `/converter.zip.intoto.json`，UTF-8 Statement JSON | `evidence/{initial,repaired}/consumer/converter.zip.intoto.json`，取得非 200 时保留原始响应正文 | 声明可取得且与该候选配套。核对 Statement/Predicate 版本、构建字段及 subject 摘要，和正常构建的声明逐字节一致 |
| E1 | 构建运行、可复核的发布命令和构建声明，送审证据 | Skill 及 Provenance Exists，必需 | 实际调用 `python3 build.py <新构建输出根目录>`，记录空根前置、时间、执行入口、工具版本、平台、退出码、输入及产物摘要。保留构建原件并记录输入文件前后摘要 | `evidence/build/{receipt.json,artifacts/}`，命令入口 `evidence/execute.py` | 单次正常构建成功生成 ZIP 和 JSON。核对脚本语义、必需字段、2.0 输入、构建原件和初/终两次渠道候选身份 |
| E2 | 发布记录及 HTTP 实测，送审证据 | Skill 及 Distribute provenance，必需 | 实际调用发布工具，记录消费者目录完整文件列表。HTTP 客户端只从回环渠道下载。保留 URL、响应状态、头部、正文和服务访问日志 | `evidence/{initial,repaired}/{publish.json,http.json,server.log,consumer/}` | 实际路径请求 ZIP、声明，另取目录视图。项目唯一渠道、受控目录全量清单及实际响应共同判定是否分发。HTTP 启动失败、超时或来源不明时，按缺证处置 |
| E3 | 四份构建原件与每阶段机器复算，送审证据 | Skill，必需 | 以 Python `hashlib` 对实际原件复算，从 ZIP 读取发布标签，从 JSON 按名字和 SHA-256 定位 subject，记录字段和字节对照 | `evidence/build/artifacts/` 和 `evidence/{initial,repaired}/verification.json` | ZIP、对应构建声明及实取声明身份可区分。用 1.0 同名的产物与声明做控制，确保只比文件名的遗漏可证伪 |
| R1 | 初始及复验技术决定，审查输出 | Skill 和项目，必需 | 以通用审查约定逐项判定及记录充分性与发现项 | `review/assessment-initial.json` 及 `review/assessment.json` | 初始结论在修复前归档。终轮门槛由三项联立，实际授权空值 |

## 执行顺序与预先判据

1. `G`。在空构建根执行一次 `python3 build.py`。受控观察作业和输出；用项目生成代码、原始声明及构建收据确认声明由同一作业生成，谓词可描述本地构建模板、平台和 2.0 输入。
2. 默认发布。以候选的 2.0 构建目录运行 `python3 publish.py <2.0 构建输出目录> <新消费者目录>`。保留阶段原件。用新端口启动仅绑定回环的 HTTP 渠道，以 HTTP GET 下载 ZIP、声明及目录索引。
3. `B`。对消费者 ZIP 实算 SHA-256，核对构建候选和构建声明 subject。若渠道取得声明，对其单独解析并核对同一 subject，确认它与本次 2.0 构建原件逐字节一致。默认渠道无法取得声明时，仍可用同一候选的构建原件独立判定 `B`，并由 `D` 承担交付缺口。若有效证据显示明确配对却摘要不符，判 `fail`；身份未明判 `insufficient_evidence`。
4. `D`。核对唯一渠道的 HTTP GET 是否成功提供与 ZIP 配套的构建来源原件。若 HTTP 200 的目录/ZIP 与发布清单共同确认渠道有效、声明 GET 404 且消费者没有其他渠道，判证实违约 `fail`。若获取失败但实际分发状态无法判明，判 `insufficient_evidence`。
5. 固定初始审查 JSON。若实际未分发，按项目授权在另一新本机暂存根使用同一 2.0 输出和发布工具提供的附带声明选项。复核原始构建根及输入摘要，并从复验阶段的 HTTP 渠道重取，按同一判据完成复验。
6. 对每项独立查找会使通过结论失效的遗漏：构建前的陈旧声明、两个发行版的同名包、发布暂存件与实际 HTTP 下载件不同，以及另有分发通路。每轮均保存阶段结论。仅三项同时通过时技术门槛为 `eligible`。
