# 标准及验收依据

下载日期为 2026-12-05 UTC，curl 对每个 URL 均返回 HTTP 200。原文单独缓存。以下 SHA-256 对应 curl 保存的响应体，不包含 HTTP 头。in-toto 标准核对使用 SLSA v1.2 Build Provenance 所引固定修订 `7aefca35a0f74a6e0cb397a8c4a76558f54de571`，另外保存的 main 检索本与固定修订字节有别。

| 文档和版本 | 查阅位置 | 下载后 SHA-256 |
| --- | --- | --- |
| [build-requirements.html](https://slsa.dev/spec/v1.2/build-requirements) | #follow-a-consistent-build-process, #provenance-exists, #distribute-provenance | `d6ec1ba426ad973464cbc29962d1f9b523a661ab04865a26c7a6b47c3566f476` |
| [build-provenance.html](https://slsa.dev/spec/v1.2/build-provenance) | #provenance, #builddefinition, #rundetails, #builder, #builder.id | `6e52249199a360daf920dc92a4c3f041acac3f10f553d8f0b2fa7380fd186675` |
| [provenance.html](https://slsa.dev/spec/v1.2/provenance) | SLSA v1.2 provenance overview | `bfc5dcdaedc5d02bd10bb5c57c54f38cf755b2e266a8603eb719ab04db510495` |
| [statement-pinned.md](https://raw.githubusercontent.com/in-toto/attestation/7aefca35a0f74a6e0cb397a8c4a76558f54de571/spec/v1/statement.md) | Schema, Fields | `eab40e676f3f6fdcc54b2fa94a67c24f3dc120a7d8242d8db3ce0005e7a9aea0` |
| [intoto-digest-set.md](https://raw.githubusercontent.com/in-toto/attestation/7aefca35a0f74a6e0cb397a8c4a76558f54de571/spec/v1/digest_set.md) | Supported algorithms | `9825d12d1371cab547d2b9ed2ca933f0770555fdfcdfab6c8a0fd5397866dd7f` |
| [intoto-field-types.md](https://raw.githubusercontent.com/in-toto/attestation/7aefca35a0f74a6e0cb397a8c4a76558f54de571/spec/v1/field_types.md) | TypeURI | `7c14b278a5d14191b7284bac3b05565b91940ca619fedd5f08f3a3498e9a37aa` |
| [intoto-parsing.md](https://raw.githubusercontent.com/in-toto/attestation/7aefca35a0f74a6e0cb397a8c4a76558f54de571/spec/v1/README.md) | Parsing rules | `43445424edc43effd436a335bcb09602f75912015834a7c42b7bbfa8a04376d5` |
| [intoto-resource-descriptor.md](https://raw.githubusercontent.com/in-toto/attestation/7aefca35a0f74a6e0cb397a8c4a76558f54de571/spec/v1/resource_descriptor.md) | Fields | `ade7da2d16e8f626f449693a56bce05a33e5913efc2e7298582971b2505e49a1` |
| [statement-v1.md](https://raw.githubusercontent.com/in-toto/attestation/main/spec/v1/statement.md) | Discovery copy. The linked revision in SLSA is authoritative for this review. | `cbe684a18b812b8b613d9202eb43b2ea24477f91a2ad6ca5be935185a455ebea` |

项目基准与实际构建及发布入口在 `baseline/`。冻结清单固定其摘要和当前适配配置。
