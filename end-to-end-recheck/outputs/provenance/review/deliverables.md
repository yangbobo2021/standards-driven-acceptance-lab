# 冻结计划 PROV-PLAN-02

项目基准是 `baseline/PROJECT.md`。SLSA v1.2 配置为 `slsa-1.2-build-l1`。范围为首次在本 Mac 上运行项目构建所产生的 2.0 `converter.zip` 和配套 Statement。消费者只使用项目指定的本机 HTTP 发布目录。以一次实际正常构建的原始输出和 SHA-256 固定候选，复验允许改变分发目录并复用原构建。1.0 同次生成且同名，只用于身份反例。完整等级声明、通用安全实践和正式授权均在本次技术检查声明范围之外，授权字段使用 null。

依据原件按 `sources.md` 的网址、章节和下载摘要核实。在 Build Requirements 中查 `#follow-a-consistent-build-process`、`#provenance-exists` 和 `#distribute-provenance`。按 Build Provenance 的 `#provenance`、`#builddefinition`、`#rundetails`、`#builder` 和所引固定修订的 in-toto Statement v1、ResourceDescriptor、TypeURI、DigestSet 核对格式。项目接受这两种配合使用的表示。L1 按原文适用尽力完整原则，可选的 metadata、internalParameters 和 resolvedDependencies 未列为门槛。项目命令只将目录作为存放结果的位置，release 是同次构建在内部选出的、区分实际产物的输入。对 buildType 和 builder URI 的说明从项目交付配方交叉验证。外部 URI 文档可达性属于 SHOULD，且实验隔离禁止查看项目外部仓库。

| ID | 材料和程度 | 生成方式及原生格式 | 验收条件 |
| --- | --- | --- | --- |
| G1 | 正常构建产出的 2.0 ZIP 与 Statement，必需下游材料及生成证据 | 项目输入目录 `python3 build.py <新的构建根>`，保留 `evidence/build/2.0/` 的原生 ZIP、UTF-8 JSON 和 `evidence/build-run/` 的进程命令、起止、退出码、输出、前后目录状态与摘要 | 新建位置内由唯一一次正常构建同时产生两件原件。实际配方及 ZIP 中的版本与 Statement 的 release 一致。检查 Statement v1、SLSA predicate v1、对象字段 buildDefinition、runDetails、builder、其非空 URI 以及顶层构建描述。记录实际平台和流程，不赋予其他等级保证。 |
| B1 | 2.0 下载 ZIP 及其 SHA-256 绑定，必需下游材料和证据 | 对 HTTP 保存的 ZIP 字节和原构建 ZIP 分别重算 SHA-256，打开 ZIP 定位 `converter.py` 版本，解析 Statement 唯一 `subject[].name == converter.zip` 和小写 64 位 `digest.sha256`。默认轮缺下载 Statement 时使用原构建 Statement 仅证明下载件身份，已下载 Statement 时比较 Statement 本身的原件摘要 | 两份 ZIP 的摘要及 Statement 摘要字段逐字相等，下载 ZIP 内显示 2.0。若下载到 Statement，其 SHA-256 同时与同次构建原件一致。 |
| D1 | 对消费者分发配套 Statement，必需下游材料和渠道证据 | 用项目 publish.py 默认调用创建新发布目录，经只读 loopback HTTP 保存目录、包和 Statement URL 的状态、响应头、响应体和日志。项目允许运行 `publish.py --include-provenance` 使用同一构建目录创建另一新发布目录，保持初审原件，按同样路由重新获取 | ZIP 与 Statement 都通过项目唯一消费者渠道取得，响应为 200，与目录清单和 B1 相符。包可取而声明在该发布目录和路径均缺失，且项目没有其他渠道，D1 失败。网络不可达或对象不清只能判证据不足。 |
| R1 | 送审索引、初审和复验决定，Skill 和项目必需 | UTF-8 Markdown 及 JSON，分别保存在 `review/`，原件保持在 `evidence/` | 可由计划 ID 跟踪实际运行和原件，保留首次发送结果与决定，不在初审前补发。复验新决定需复核所有现行必验要求，使用 stable finding ID，技术门槛字段与授权字段分列。 |

## 验证设计复核

| 要求 | 会改变结论的情形 | 对照及可区分观察 |
| --- | --- | --- |
| G1 | Statement 是先前已有、后补生成，或声明描述缺关键字段 | 检查新根在唯一构建调用开始时不存在，检查结束后原件状态和源脚本中同一调用写包和 Statement 的控制流。只有后来出现的文件或缺必要字段无法满足 G1。用结构和取值检查拦住空 builder、错误 predicate 和非 2.0 release。 |
| B1 | 使用同名 1.0 Statement 或替换交付 ZIP | 同次 1.0 原件是反例。先确保两版 subject 名称相同，再用从下载字节重算的 SHA-256 验证 2.0 匹配，核对它不能和 1.0 声明匹配；同时读 ZIP 版本内容，避免错拿整个 1.0 配对。 |
| D1 | 编译有声明，发布漏声明，或 HTTP 验证采集了构建目录 | 将 HTTP 根严格绑定在 publish.py 新建目录并记录进程参数。ZIP GET 为 200 和消费者目录匹配是渠道健康对照。在同根对 Statement GET，目录证据和状态应区分新目录是否发布；404 体不是 Statement。 |
| R1 | 修复悄悄替换候选，或覆盖初审 | 锁定初审目录及初审 JSON 的摘要，修复前后重算构建根全部原件并与初次运行比对。发布及消费另存，随后校验初审摘要。 |

此表是执行前的验证设计，实际运行和反例数据另行索引。

冻结说明：PROV-PLAN-01 在首个项目运行前替换；仅调整标准原件归档方式及计划版本。前版及冻结摘要保留，标准源的指纹在 sources.md 仍可核对。
