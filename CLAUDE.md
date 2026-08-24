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
make test              # 全量回归（140 个测试）
make verify-best       # 验证当前最优候选
# 其余 target 见 Makefile（事实上的操作手册）；注意依赖 PYTHONPATH=.vendor
```

## 现状（2026-08-25 盘点）

- `research_log.md` 已记录到 Round 11。全局 CEGAR 缓存有 482,176 条
  唯一有效 cuts，SHA-256 为
  `c115ac02b9d1b750928c0dc0410cf65d03e71f38f17900c0839644367d34f99d`；
  它不是 UNSAT 证书。
- 当前合法 13 位族的最小启发式值仍是非 separating 克隆校准族
  \(\Delta=5\)。最小底集安全搜索的结构合格纪录仍是
  empty1 \(\Delta=13,P=376\)、empty0 \(\Delta=15,P=551\)。
- Round 10 新增有证明下界 `L` 和贪心覆盖上界 `G` 的
  `sampled-embedding-anneal`。独立的 `character_cover_verifier.py` 不导入
  搜索器/MILP，按列数递增枚举各 13 个合格主字符，分别检查 8,100/8,191 个子集，认证
  empty1/empty0 在 cap33/cap34 的最少覆盖列数为 10/12。`Delta=13/15`
  均未改善；这不是反例。
- Round 11 把嵌入退火改为阈值跨越优先，并在 empty0/cap33 把未分离
  行对从 3 降到 2；精确重嵌入仍为 cap34、12 列、`Delta=15`。
  本轮两次 PB-SAT 调用均在预算内得到非闭合模型，故最终为
  `round_limit`；预算耗尽会立即返回 `solver_limit`，不会误报 UNSAT。
- 项目现已初始化 git，`results/`、`proofs/`、`.vendor/` 和
  `tools/drat-trim/` 的大产物由 `.gitignore` 排除；小型 Markdown
  实验摘要可以入库。当前工作分支使用 `codex/` 前缀。
