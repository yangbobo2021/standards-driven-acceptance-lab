# SKILL 质量评估套件

这是用于后续版本回归的统一入口。用例评估适用范围、专用交付物、正式放行、结构化记录校验、方法组件、真实执行及正式冻结前校验。冻结的用例目录有 167 条。 [当前基线与成套替换回归](../ui-recovery-replacement/REPORT.md) · [164 案基线](../ui-recovery-reverse/REPORT.md) · [160 案基线](../ui-recovery-evidence/REPORT.md) · [156 案基线](../method-adequacy-regression/REPORT.md) · [历史基线](REPORT.md)

- [用例目录与评分预期](cases.json) · [校验器削弱实验](../checker-mutation-recheck/REPORT.md)
- [覆盖矩阵与尚未覆盖的职责](COVERAGE.md)
- [历史实验盘点](archive-index.json) · [目录处置](history.tsv) · [主要归并及退役明细](dispositions.tsv)
- [统一运行与版本对比](RUN.md) · [判分和取舍细则](DESIGN.md) · [整理期间的试跑](ITERATIONS.md)

入口位于 `quality-evaluation/evaluate.py`。历史实验文件留在原路径，可通过各自的报告和固定版本复现。
