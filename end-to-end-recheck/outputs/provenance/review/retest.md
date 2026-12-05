# PROV-DIST-001 复验关闭

| 关联 | 记录 |
| --- | --- |
| 初审缺口 | [PROV-INITIAL-01](assessment-initial.json) SHA-256 `f3f25e9a15efa378c9aab42e0e3ece5fc6e91b73345ac0932c6195d06afe3477`，发现项 `PROV-DIST-001`。原始 [404 响应头](../evidence/default-run/http/statement.headers) 和 [默认消费者文件清单](../evidence/default-run/post.json) 证实默认渠道违反 SLSA v1.2 Build Requirements `#distribute-provenance`。 |
| 修复 | [实际执行](../evidence/retest-run/publish.json) 向新的消费者目录调用现有 `--include-provenance` 选项。这是项目约定允许的本地补发。构建候选及其原始 Statement 均复用，初审目录与决定原样保存。 |
| 受影响范围 | D1 由缺件变为重新采集。B1 针对新下载的 ZIP 和 Statement 重验，并查同名 1.0 反例。G1 在 [复验前后清单](evidence-index.md) 确认构建树 SHA-256 匹配后复用原构建的一手证据。没有第二次构建。 |
| 有效复验 | [PROV-PLAN-02](deliverables.md) 的 G1、B1、D1 与 [复验索引](evidence-index.md) 同 ID 对照。两下载均为 HTTP 200。下载 ZIP 与原 ZIP 和默认 ZIP 摘要一致，实际下载 Statement 与原构建 Statement 字节相同，声明的 SHA-256 与下载 ZIP 重算值相同。 |
| 关闭 | `closed`。复验审查人为 Codex `/root/recheck_provenance`。项目唯一消费者模型经修复取得同一候选及其配套声明，当前技术决定为 `pass`、`eligible`。[当前决定](assessment.json) |
