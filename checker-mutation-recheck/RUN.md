# 复跑校验削弱实验

SKILL 使用干净检出的 `cf71827ab5b2b3435fd67e5c9f7a660dd29b1225`。使用 [统一套件所需运行环境](../quality-evaluation/RUN.md)。实验脚本只在无远端的临时克隆修改校验器，退出时清理该临时目录。实验产出的启动快照只存在于仪器环境。

## 第一轮固定 107 案

以下命令在实验仓库根目录执行。历史克隆用于保留完全相同的 107 案和当时的评分器。

```sh
skill=/absolute/path/to/standards-driven-acceptance
out=$(mktemp -d)
git clone --shared --no-checkout "$PWD" "$out/legacy-lab"
git -C "$out/legacy-lab" checkout --detach 15f902c791bd5d96df8918cc62c2ea545c324e4f
mkdir "$out/legacy-lab/checker-mutation-recheck"
cp checker-mutation-recheck/{mutations,sweep}.py "$out/legacy-lab/checker-mutation-recheck/"
python3 -B "$out/legacy-lab/checker-mutation-recheck/sweep.py" "$skill" "$out/before"
```

## 扩充原版和漏检变体

在当前实验仓库保留新增用例的提交上执行下一轮。也可用 `checker-mutation-recheck/runs/before` 替代 `"$out/before"`，从已归档的第一轮继续。

```sh
python3 -B checker-mutation-recheck/followup.py "$skill" "$out/before" "$out/after"
```

只重算已发布的结果时不需要启动浏览器或修改副本。

```sh
python3 -B checker-mutation-recheck/followup.py "$skill" \
  checker-mutation-recheck/runs/before checker-mutation-recheck/runs/after --audit-only
```

`runs/before` 包含原版、每个单点变体的 107 条观测和分类矩阵。`runs/after` 保留原版扩充套件、匹配的可达状态正例、各漏检变体在新增用例上的实际结果与复算。`mutations.py` 固定每处源码替换及其原始版本。临时提交的哈希会随提交时间变化，比较按固定变体编号、源版本、测试目录和观测判分执行。
