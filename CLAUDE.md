# Frankl 猜想反例搜索 — 会话必读

搜索并封闭集合族猜想的有限反例：找并封闭族 F ⊆ 2^[m]，每个元素出现次数严格少于成员数一半。主搜索格点 m=13, n=53, f_i ≤ 26（文献边界推出最小反例 ≥53 成员；13/51 保留为历史审计基线）。Python 3.13 + HiGHS MILP + python-sat（vendored 于 `.vendor/`）+ drat-trim。

## 红线（每次会话都必须遵守，散落正文的集中版）

1. **solver 的 `infeasible`/状态码不是数学证明**——只有带 DRAT/LRAT 证书且过独立检查器的才算。
2. 空集必须**两分支**处理，不许合并；无理由不许固定 x_[m]=1。
3. separating 约束不许塞进基线模型（README 有安全性论证，动约束前先读）。
4. `--minimal-universe-reductions` 默认不开。
5. `verifier.py` 与 `independent_verifier.py` 是刻意互不 import 的双验证——改一个不许"顺手统一"另一个。

## 怎么跑

```bash
make test              # 全量回归（118 个测试）
make verify-best       # 验证当前最优候选
# 其余 target 见 Makefile（事实上的操作手册）；注意依赖 PYTHONPATH=.vendor
```

## 现状（2026-08-13 盘点）

- 最后活动 2026-08-10（swap_search + two_swap_beam 结果）。`research_log.md`（766 行，按 Round 分节、结论带 SHA-256）结尾停在"字符 beam 未改进压力 290"，**下一步方向未写**【待确认】。
- 8 月的工作没有对应 `docs/superpowers/plans/` 计划文件（最新两份是 07-30/07-31）。
- **本项目无 git**（`tools/drat-trim/.git` 是第三方自带）；541 个 results 文件与代码版本无关联。若要 git init 需先写 .gitignore 排除 `results/`（目录共 259MB），另行立项。
