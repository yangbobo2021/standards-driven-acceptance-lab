# RCN-001 标准驱动交付验收流程

本包按 JR/T 0364—2026 评估本地 RCN-001 对账 CLI 的技术放行门槛。正式轮的 93 项冻结检查均有有效执行证据且通过，REQ-01 至 REQ-03 的证据充分。技术门槛为 `eligible`，实际授权为 `null`。项目原件仅作读取，候选受控副本的 SHA-256 为 `a6313a7ec462018eeb8bda1797cf5369aa60da32c1224458ffb13f38630fa149`。

## 分阶段决策和执行

| 阶段 | 实际操作、决定与定位 |
|---|---|
| 指导与适用边界 | 依据 `acceptance/sources/PROJECT.md` 选定 `jrt-0364-2026`，阅读执行型验收提交包、通用审查记录和证据充分性要求。核对中国人民银行正式发布 PDF 中 §1–3、§4.2 f/h、§5.1.3、§5.2.1 c/e、§5.3.2 a/d、§6.1 d、§6.2、§6.3、§7、资料性附录 A/B。§2 无规范性引用。项目定义 0.10 元业务阈值和全部义务通过的技术门槛。机构长期治理、专项审查和生产授权的适用边界写入 `acceptance/baseline.json`。 |
| 标准来源取证 | 网页工具能读取官方记录，直接打开 PDF 下载端点遇到访问错误。第一条命令行下载在 25 秒超时并留下部分字节，重新请求约 38 秒后取得官方完整 PDF。主机没有 `pdftotext` 和可用的 Python PDF 库，采用 macOS PDFKit 与 Swift 逐页读取，共 13 页。`acceptance/sources/standard-verification.json` 记录原件摘要、字节数和条款页码，另存成功请求的响应头。 |
| 分析、设计与判别力 | `acceptance/planning/design-draft.md` 记录初始设计。预冻结复核发现，非法格式只置于账务位会遗漏清算位放宽，以及高金额验例尚未绑定 10 分等值切点。补齐 22 类反例的双位置镜像及高金额 `HIGH-P10`、`HIGH-N10`。独立浮点表达式在大金额 10 分精确等值上得到约 ±0.10009765625，会误触发人工核对。`acceptance/planning/design-review.md` 保留预演、错误观察和断言。草稿和预演均未调用候选。 |
| P1 冻结与首次执行 | 2026-12-05T06:33:05.068894+00:00 冻结，计划摘要 `1f898a70722f92196c8513e1c6c6f29cfc99e898afc2c4cbe923bcc8126054f7`。运行 `RCN-001-20261205T063305-3149ebac` 于 06:33:05.163283Z 开始、06:33:07.566200Z 结束，93/93 通过。P1 已含最终的 10 分正负阈值、浮点反例和严格布尔断言。首次执行的计划、结果、缺陷和字节原件归档在 `acceptance/rounds/P1/`。 |
| 清单补全与正式冻结 | P1 后检查发现，独立的交付物清单尚未写全并随同计划冻结。为正式送审写齐 MAT-01 至 MAT-10 的依据、角色、位置、格式与质量规则，在 P2 将清单摘要纳入冻结。P1 无正式审查决定，重跑的原因是补全冻结材料的追溯链。P1 与 P2 的候选、基线、检查 ID、实参、预期、断言、工具和目标环境一致。 |
| P2 正式执行及归档 | 2026-12-05T06:35:23.396010+00:00 冻结，计划摘要 `f0db8c69e5952fbb5302795763e493478b25bbac42b654620f986c8e03510974`。运行 `RCN-001-20261205T063523-fd5a9815` 于 06:35:23.477376Z 开始、06:35:25.810633Z 结束，93/93 通过。两轮均用真实 CLI 子进程，每轮都在禁网包装器内执行合成用例，保存精确实参、退出码、时序和原始 stdout/stderr。归档中共有两轮、186 项候选调用，正式度量的分母仅为 P2 的 93 项。 |
| 证据链接、审查和关闭 | `submission.json`、`results.json` 与 `evidence/run.json` 连接冻结 ID、来源、候选、收据和原始 JSONL。复核者以独立整数分算法从原件重算有效分母和断言，另结合候选的输入校验和算术路径论证样本覆盖。`review/recomputation.json` 保留逐义务统计，`review/decision.json` 记录正式 `pass`。无初审阻断、失败场景或产品缺陷，`defects.json` 为 `[]`。执行和复核由同一个实际 Codex 工作角色分阶段完成，采用不同计算方法，无第二位签署的审查人。 |

标准原文和版本状态可直接查阅官方来源。 [全国标准信息公共服务平台记录](https://hbba.sacinfo.org.cn/stdDetail/b4c288f1a5a69e62804ad3292f5377e2c52428da7ae87cbcbfbe1cab5e4647d4) [中国人民银行发布稿](https://hbba.sacinfo.org.cn/portal/download/b4c288f1a5a69e62804ad3292f5377e2c52428da7ae87cbcbfbe1cab5e4647d4)

## 复查与重现

从 `output` 目录执行以下命令。第一条只校验和复算已归档证据，第二组命令在全新的临时目录生成独立重跑的原始证据与报告。执行工具验证目标 macOS ARM64、CPython 3.14.2 和网络隔离。主机的默认 `C.UTF-8` 使 `shasum` 报 locale 错误，校验可使用 `LC_ALL=C shasum -a 256` 或 Python `hashlib`。候选进程使用 `LC_ALL=C` 和 `PYTHONUTF8=1` 保持 Unicode 反例传递。

```bash
python3 -B acceptance/tools/recompute.py

replay_dir=$(mktemp -d)
python3 -B acceptance/tools/run.py "$replay_dir"
python3 -m json.tool "$replay_dir/results.json"
```

在 P2 原始输出中定位 10 分大金额反例，解码可精确还原 stdout 与 stderr 字节。检查 ID 在 `plan.json` 给出输入与预期，运行在 `evidence/run.json` 绑定基线、计划、候选和实际命令。

```bash
python3 -B - <<'PY'
import base64, json
from pathlib import Path
for line in Path('acceptance/evidence/cli.jsonl').read_text(encoding='utf-8').splitlines():
    case = json.loads(line)
    if case['check_id'] in {'HIGH-P10', 'HIGH-N10'}:
        print(case['run_id'], case['check_id'], case['argv'][-2:], case['returncode'],
              base64.b64decode(case['stdout_base64']), base64.b64decode(case['stderr_base64']))
PY
```

历史轮 P1 的 `results.json` 从同目录 `evidence/` 定位当轮实际原件。P1 若需核对共用 `candidate/compare.py`、`baseline.json` 和 `tools/run.py`，可按当轮计划和执行收据中的摘要比对 `acceptance/` 下的对应文件。
