# Frankl（Union-Closed Sets）有限反例搜索

本目录搜索有限集合族 \(\mathcal F\subseteq 2^{[m]}\)，使其对并封闭，且每个元素都严格少于一半的成员集合出现。任何通过两套验证器的此类族都是 Frankl 猜想的有限反例；求解器超时、启发式低分或缺少闭包的候选都不是反例。

## 截至 2026-08-25 的文献边界

猜想仍被近期研究作为开放问题处理。2025 年 Bouchard 研究最小反例的必要条件；2025 年 12 月发表、编入 2026 年卷的 Colbert 论文仍只证明若干特殊类，而不是一般情形：

- [Bouchard, *On the lattice formulation of the union-closed sets conjecture* (2025)](https://arxiv.org/abs/2503.00277)
- [Colbert, *Chain Conditions and Optimal Elements in Generalized Union-Closed Families of Sets* (2025/2026)](https://doi.org/10.1007/s11083-025-09717-w)
- [van der Hout–Roos, *Some results and conjectures related to Frankl’s union closed conjecture* (2026)](https://doi.org/10.23952/jano.8.2026.1.02) 的期刊摘要明确称一般猜想仍未解决。
- [DeFranco, *On Boolean polynomials and the Union-Closed Conjecture* (2026)](https://arxiv.org/abs/2606.26191) 给出固定参数的等价多项式判据，不给一般证明或反例。
- [Bouchard, *Supersaturation in union-closed families of sets* (2026)](https://arxiv.org/abs/2607.26425) 研究链数极值，不给一般证明或反例。

有限边界为：

- Vučković–Živković 的计算机辅助证明覆盖 \(|\bigcup\mathcal F|\le 12\)：[原论文 PDF](https://ipsitransactions.org/journals/papers/tir/2017jan/p9.pdf)。
- Roberts–Simpson 证明：若 \(q\) 是所有反例中最小的底集大小，则任何反例至少有 \(4q-1\) 个成员。结合 \(q\ge13\)，得到成员数至多 50 的情形成立：[原论文 PDF](https://ajc.maths.uq.edu.au/pdf/47/ajc_v47_p265.pdf)。
- Hore 2018 年把成员下界加强为 \(4q+1\)，并明确给出推论：最小反例至少有 53 个成员：[原论文 PDF](https://ajc.maths.uq.edu.au/pdf/72/ajc_v72_p350.pdf)。

因此用户给出的“首个自然格点 \(m=13,n=51\)”使用的是较旧的 \(4q-1\) 边界；按已发表的更强定理，当前主格点应调整为

\[
m=13,\qquad n=53,\qquad f_i\le26.
\]

项目仍保留 \(13/51\) 作为历史边界的审计基线。后续资料只引用 50 而遗漏 Hore，不构成对 2018 定理的勘误；截至核对日未找到已发表的撤回或修正。按 arXiv 原始记录和最新提交检索，2026 年 8 月 1–25 日没有出现改变开放状态或有限边界的新原始论文。

## 目标与 bitset 约定

证书统一使用互不相同的 13 位 bitset。历史审计目标是：

\[
|\mathcal F|=51,\qquad
A,B\in\mathcal F\Rightarrow A\cup B\in\mathcal F,\qquad
f_i:=|\{A\in\mathcal F:i\in A\}|\le25.
\]

每个证书每行恰好 13 个 `0/1`；最右位是元素 1，最左位是元素 13。空行和 `#` 后注释忽略。空集写成 `0000000000000`。默认验证命令：

```bash
python3 verifier.py candidate.txt
python3 independent_verifier.py candidate.txt
```

第一套验证器使用结构化结果和确定性首个闭包违例；第二套验证器不导入第一套的任何代码，只使用整数、位运算、循环和字典成员查询。
`character_cover_verifier.py` 进一步不导入任何项目搜索器、MILP 或第三方库，
从已验证族重建全部主字符，并按列数穷举合格字符的所有子集。它只在
`--max-eligible` 安全上限内运行，用于把固定半格的最少覆盖列数从求解器
状态升级为独立整数/bitset 有限计算。

## 数学约束及其安全性

对每个 \(S\subseteq[m]\) 设二元变量 \(x_S\)。

- 大小：\(\sum_Sx_S=n\)。
- 频率：\(\sum_{S\ni i}x_S\le\lfloor(n-1)/2\rfloor\)。
- 并封闭：\(x_A+x_B-x_{A\cup B}\le1\)。
- 可变 \(n\) 的严格反例条件：\(2f_i\le|\mathcal F|-1\)。SAT 编码等价地使用
  \[
  \sum_{S\ni i}x_S+\sum_{S\not\ni i}(1-x_S)\le 2^{m-1}-1.
  \]

### 空集分支

固定 \(n\) 时，加入或删除空集会改变“一半”的阈值，不能把两个分支视作等价。因此所有正式实验分别固定 \(x_\varnothing=0\) 与 \(x_\varnothing=1\)。

### 全集是推论

若 \(\mathcal F\ne\varnothing\)，把所有成员按任意顺序逐个取并。有限次使用二元并封闭性可得
\[
U=\bigcup_{A\in\mathcal F}A\in\mathcal F.
\]
只有在另行证明每个标签都出现时，才能进一步写成 \(U=[m]\)。基线模型没有无理由固定 \(x_{[m]}=1\)。

### 未使用元素与 separating

频率为零的标签可以删除。若两个元素在每个成员中总是同时出现，删除其中一个不会合并两个不同成员，并保持并封闭与所有相关频率。因此最小底集反例可以假设 separating。这里没有把 separating 强塞进基线模型；启发式目标惩罚未使用列和相同出现列，并分别报告 separating 与非 separating 最优值。

### 单点集与二点集

真正反例不能含大小为 1 或 2 的非空成员。

- 若 \(\{a\}\in\mathcal F\)，映射 \(A\mapsto A\cup\{a\}\) 把不含 \(a\) 的成员单射到含 \(a\) 的成员，故 \(f_a\ge|\mathcal F|/2\)。
- 若 \(\{a,b\}\in\mathcal F\)，按是否含 \(a,b\) 把成员计数记为 \(n_{00},n_{10},n_{01},n_{11}\)。并上 \(\{a,b\}\) 给出 \(00\to11\) 的单射，故 \(n_{11}\ge n_{00}\)。若 \(a,b\) 都少于一半，则
  \[
  f_a+f_b<n_{00}+n_{10}+n_{01}+n_{11},
  \]
  化简却得到 \(n_{11}<n_{00}\)，矛盾。

`--minimal-universe-reductions` 只在已排除所有更小底集时额外要求：所有标签使用、所有出现列互异、全集入族、无 1/2 元非空成员。前三项依赖“最小底集”前提，默认不开启；最后一项对任意反例都安全。

### 元素置换与词典序

元素标签完全对称。任何解都可重标号，使键
\[
(f_i,\;x_{\{i\}})
\]
按词典序非增排列。MILP 使用安全线性式
\[
2(f_i-f_{i+1})+x_{\{i\}}-x_{\{i+1\}}\ge0.
\]
系数 2 保证频率差优先于 singleton 位；每个置换轨道至少有一个满足约束的代表。`exact_search.py` 还提供完整相邻换位 lex-leader 检查器，但本轮没有把会产生大量辅助变量的完整 incidence-vector lex 编码加入 8192 变量基线。

### 最小奇数反例的 cap 等号

Hore 对 Norton 引理的加强还给出：若最小成员数反例有
\(|\mathcal F|=2r+1\)，则至少三个元素恰出现 \(r\) 次。这里
\(n=53,r=26\)，所以在已经用元素置换把频率非增排序后，可以安全固定
前三个频率为 26。程序用 `--minimum-cap-frequency-elements 3` 表示该必要
条件；`--exact-cap-frequency-elements h` 进一步把搜索完备地分成
\(h=3,\ldots,13\) 个达到 cap 的分支。没有频率排序时不启用这些固定。

## 搜索路线

### 精确路线

`exact_search.py` 用 SciPy/HiGHS 建立 MILP。`target` 子命令先只加入大小、频率、空集与安全对称约束；每轮检查候选，把所有缺失并集作为 lazy cuts 加回。

在频率非增排序和 separating 同时启用时，模型还使用有向见证
\[
\sum_{S:i\in S,\ j\notin S}x_S\ge1\qquad(i<j).
\]
若该和为零，则元素 \(i\) 的出现列包含于 \(j\) 的出现列；结合 \(f_i\ge f_j\) 和两列不同会产生矛盾，因此该强化不会漏解。

```bash
python3 exact_search.py target \
  --universe-size 13 --family-size 53 --frequency-cap 26 \
  --max-rounds 100 --time-limit-per-round 15 \
  --minimal-universe-reductions \
  --minimum-cap-frequency-elements 3 \
  --cut-cache results/global_m13_closure.cuts
```

`sat_prove_small.py` 用 PySAT/Glucose 生成 DRAT，再由固定版本的官方 `drat-trim` 转为 LRAT，并由独立 `lrat-check` 复核。`proofs/small/manifest.json` 包含每个文件的 SHA-256。

```bash
PYTHONPATH=.vendor python3 sat_prove_small.py --max-universe-size 6
```

没有 DRAT/LRAT 或等价证书时，`infeasible` 只记作求解器结果，不记作独立计算证明。

### 启发式路线

`heuristic_search.py` 对少量生成元做 seeded simulated annealing，每次自动取所有有限并，所以保存的族天然并封闭。主目标为

\[
\Delta=2\max_i f_i-|\mathcal F|.
\]

标量搜索分数还惩罚大小偏差、相同元素列、未使用元素和 1/2 元非空成员。真正反例必须在目标大小上满足 \(\Delta<0\)。

```bash
python3 heuristic_search.py \
  --universe-size 13 --target-size 51 \
  --iterations 200000 --restarts 40 \
  --separation-weight 100 --unused-weight 200 \
  --small-member-weight 200 --minimum-generator-weight 3 \
  --frequency-pressure-weight 0.02 \
  --structure-first --seeds 2026072531 2026072532
```

`frequency-pressure-weight` 对所有超过目标 cap 的频率平方和施加次级压力，避免仅优化最大频率造成的大面积平台。

### 固定并半格的列嵌入路线

`character_search.py` 尝试在不改变抽象并半格时拆开克隆列。任一非常值并同态 \(c:\mathcal F\to\{0,1\}\) 的零集都是有限主理想，故存在 \(t\in\mathcal F\) 使

\[
c(A)=0\iff A\subseteq t.
\]

因此枚举所有 \(t\) 就枚举了全部可能坐标列；随后用 set-cover MILP 选择低频列以分离全部成员。该枚举对固定源族是穷尽的，但不能排除其他并半格。

```bash
python3 character_search.py results/m6_n53_cap29.empty1.txt \
  --frequency-cap 26 --target-columns 13
```

`character_swap_search.py` 对固定并半格的 genuine \(k\)-交换邻域做完整
闭删除/相对闭包扩张，并只在低频主字符足够多时调用分离 MILP。它支持按
闭删除基分段续跑；字符阈值上界把尚未加入的每个集合同时按最有利情况
计数，因此只产生假阳性而不会剪掉可行端点。

```bash
PYTHONPATH=.vendor python3.13 character_swap_search.py source.txt \
  --frequency-cap 32 --target-columns 13 --changes 3 \
  --minimum-weight 1 --start-closed-base 0 --max-closed-bases 100
```

### 固定大小的闭包保持交换

`swap_search.py` 从已经并封闭的族出发，删除一个可移除的 join-irreducible，再加入一个满足
\[
S\cup A\in\mathcal F\cup\{S\}\quad(A\in\mathcal F)
\]
的新集合。每一步都保持成员数和并封闭，并硬性保持空集分支、全集、全使用、separating 与无 1/2 元成员。它支持退火越过局部势垒，也支持枚举整个一交换邻域的确定性最陡下降。

```bash
python3 swap_search.py \
  results/m13_n53_delta23_empty1_seed2026072537.txt \
  --target-size 53 --include-empty --iterations 3000 \
  --frequency-pressure-weight 0.02 --seeds 2026072581
```

同一程序还穷尽 genuine two-swap 邻域。删去 \(B,C\) 后令
\(\mathcal G=\mathcal F\setminus\{B,C\}\)；只保留并封闭的
\(\mathcal G\)。对拟加入的 \(S\)，集合
\[
M(S)=\{S\cup A:A\in\mathcal G\}\setminus(\mathcal G\cup\{S\})
\]
若有两个以上不同值，就不可能只靠另一个集合 \(T\) 补齐；若恰有
一个值则 \(T\) 被强制，若为空则枚举两个独立可加入集合。最终再直接
检查所有涉及 \(S,T\) 的并。因此每个被展开状态的 two-swap 邻域是
完整的；beam 的宽度、深度和每层保留数仍是启发式截断。

```bash
python3.13 swap_search.py \
  results/swap_m13_n53_delta17_empty1_seed2026072581.txt \
  --target-size 53 --include-empty --search-mode beam \
  --beam-width 4 --beam-depth 4 --neighbor-limit 20
```

`character-descent` 与 `character-beam` 模式改按低频主字符数和超 cap
平方压力排序；它们始终保持成员数、并封闭、空集分支、全使用、
separating 和无 1/2 元非空成员。beam 允许跨越暂时变差的平台，但宽度
和深度仍是启发式截断。

`character-anneal` 完整扫描每个状态的 genuine two-swap 邻域；
`sampled-character-anneal` 则按记录种子抽取闭删除对，对抽中的删除对
仍完整枚举合法二补入。后者把 `m=13,n=53` 的单步基准从约 28–39 秒
降到约 0.25–0.9 秒，但负结果只属于采样启发式。字符目标还计算每个未
分离行对的最低频主字符 `d(A,B)`，按“低频字符缺口、最大屏障超额、
未分离行对数、屏障平方压力、字符压力、负低频字符数”词典序排序。
该屏障避免用少量极高频、极难修复的冲突换取表面较小的未分离对数。

`sampled-embedding-anneal` 进一步直接优化 13 个互异主字符分离嵌入的
频率阈值。若正频率的第 13 小值为 `q_13`，每对成员的最低分离字符频率
的最大值为 `s`，则任何 13 列分离嵌入的 cap 必有
`L=max(q_13,s)`；这是字符数和逐对分离两个必要条件的直接推论。确定性
贪心 set cover 列数 `G` 只作精确最少列数的上界；MILP 生成嵌入族，
两套 bitset 验证器核对输出族，而 `character_cover_verifier.py` 以按列数
穷举独立认证固定半格的最少列数。原 `sampled-character-anneal` 保持独立
且种子行为不变。

## 当前结果

- `proofs/small/`：\(m=1,\ldots,6\) × 空集有/无共 12 个分支，DRAT 与 LRAT 均已独立验证。这是有限范围计算证明，不是整个猜想的证明。
- `proofs/m6_n51_cap27/`：固定 \(m=6,n=51,\max f_i\le27\) 两个空集分支均有已验证 DRAT/LRAT；`results/m6_n51_cap28.empty*.txt` 给出 \(\max f_i=28\) 的族。因此本项目独立复现 \(g(6,51)=28\)，与 [Pulaj–Raymond–Theis 表 4](https://www.combinatorics.org/ojs/index.php/eljc/article/download/v23i3p23/pdf) 一致。
- `proofs/m6_n53_cap28/`：cap=28 两分支均有已验证 DRAT/LRAT；含空集 cap=29 有见证。`proofs/m6_n53_cap29_empty0/` 进一步证明无空集 cap=29 不可满足，而 cap=30 有见证。因此总体 \(g(6,53)=29\)，无空集分支最优值为 30。
- 启用有向 separating 强化后，\(m=13,n=51,\max f_i\le25\) 两分支各跑 30 轮：无空集累计 34,617 条割，含空集累计 33,216 条割，均在轮数上限停止。
- 同样的 \(m=13,n=53,\max f_i\le26\) 实验：无空集累计 37,278 条割，含空集累计 35,994 条割，均在轮数上限停止。
- 当前最小 \(\Delta=5\)：[无空集证书](results/best_m13_n51_delta5_empty0_cloned.txt) 和 [含空集证书](results/best_m13_n51_delta5_empty1_cloned.txt)。两者均由两套验证器通过，但由 6 个出现列克隆到 13 个标签，有 8 对重复列，不是 separating。
- \(n=53\) 的克隆校准：含空集 [\(\Delta=5\)](results/best_m13_n53_delta5_empty1_cloned.txt)，无空集 [\(\Delta=7\)](results/best_m13_n53_delta7_empty0_cloned.txt)，均经两套验证器通过，仍非 separating。
- 同时满足“全使用、separating、无 1/2 元非空成员”的启发式纪录：
  - \(n=51\)：无空集 [\(\Delta=15,P=578\)](results/steepest_relaxed_n51_empty0_delta15.txt)，含空集 [\(\Delta=13,P=408\)](results/cap30_relaxed_sf_valid_delta13.txt)；
  - \(n=53\)：无空集 [\(\Delta=15,P=551\)](results/relaxed_empty0_sf_valid_delta15.txt)，含空集 [\(\Delta=13,P=376\)](results/round8_coord_beam_empty1_w5_d6_n100/two_swap_beam_m13_n53_delta13_empty1_width5_depth6.txt)。
- relaxed swap 同伦从非 separating 的 \(\Delta=5\) 克隆族出发，先得到
  \(\Delta=9\)、只剩四对重复列的中间态，再由分层 two-swap beam
  得到 \(\Delta=11\)、只剩一对重复列的中间态；最后拆分该列对，
  把结构合格纪录从 \((\Delta,P)=(13,464)\) 改进到
  \((13,379)\)。中间态不是反例，只有最终族进入结构合格纪录。
- 对 \((13,379)\) 纪录，genuine 三交换扫描穷尽 902 个闭删除基和
  83,157 个容量可行补入端点；四交换扫描穷尽 4,627 个闭删除基和
  1,308,476 个补入端点，均未找到 \(\max f_i\le32\)。这些是受限
  邻域的穷举程序结果；没有 DRAT/LRAT，故不称独立计算证明。
- 无空集克隆族经结构优先 two-swap beam 把 8 对重复列依次降到
  6、5、3、1、0 对，得到 \((\Delta,P)=(15,551)\) 的新分支纪录。
  对该纪录的 \(k=3,4\) 完整扫描分别检查 16,231 和 371,311 个端点，
  未找到 \(\max f_i\le33\)。
- 在历史审计格点 \(13/51\) 上，结构优先拆克隆先把两个空集分支都
  降到 \(\Delta=15\)。含空集分支随后由精确三交换降到
  \(\Delta=13\)，再经 cap30 非 separating 中间态和结构修复把压力
  降到 \(P=408\)。当前最低频中间态达到 \(\max f=31\)，但仍有两对
  重复列；其 \(k\le4\) cap31 修复邻域共检查超过 330 万个端点而未
  得到 separating 族。
- 固定并半格列枚举：四个 6 元校准族在目标 cap 下分别只有 0、0、0、1 个非常值低频并同态列，不能分离 51/53 个成员。因此简单“拆克隆列”分支被精确排除。
- Round 8 的全局 CEGAR 割库含 473,805 条不同的有效闭包三元组，
  SHA-256 为
  `ae8f9c16716bbe61aa27e4cbcd5998fd693d6602b122b024deda6f5198fa893c`。
  在原 305,619 条基础上，对 \(h=3\) 两分支追加 1+10 轮，对
  \(h=4,\ldots,13\) 两分支各追加 5 轮，均为 `round_limit` 且没有
  闭合候选；随后只固定 \(h\ge3\) 的两分支再各跑 10 轮，把缓存从
  450,199 扩到 473,805。缓存已逐行独立检查为 473,805 个唯一的
  \(u=a\cup b\) 三元组；它仍不是 UNSAT 证明。
- 从 cap32 字符平台出发，完整 \(k=1,2,3\) 字符交换邻域分别检查
  914、225,920、27,693,223 个闭合端点，均最多只有 12 个频率不超过
  32 的主字符。该结论只覆盖指定起点的三交换球。
- cap26 字符下降把最低 13 字符平方压力从 401 降到 290；所得抽象
  并半格有 13 个频率不超过 32 的字符，但它们留下 15 对未分离成员。
  唯一共同的最低频分离见证频率为 37。指定该见证的完整五交换分支
  覆盖 27,101 个闭删除基和 222 个阈值可行端点，仍最多 12 个低频
  字符；没有输出候选。
- cap32 的重复字符重嵌入给出一个经两套 bitset 验证器通过的 53 元
  并封闭族，\(\max f=32,\Delta=11\)，但仍有一对重复列和小成员；
  它是合法近例而不是反例，也不是最小底集结构纪录。从其改进中心完整
  扫描三/四交换修复球，分别检查 289,576 和 3,059,062 个有效扩展，
  均无结构合格命中。
- 从 cap32 的 13 字符/14 未覆盖对中心做宽 10、深 8、每状态 300
  邻居的字符 beam，展开 71 个状态和 21,300 个优选邻居，最佳指标
  未改善；这是截断启发式阴性结果。
- 无空集的 \(\Delta=13,\max f=33\) 单重复列中心完整扫描
  \(k=1,2,3,4\) 修复球，分别检查 299、17,632、477,031、
  7,446,462 个有效扩展，均无 separating 命中。这只严格覆盖指定
  中心的局部球，没有独立 proof checker。
- 含空集结构合格纪录由坐标 two-swap beam 把压力从 379 降到 376，
  新证书经两套验证器通过。以新中心为起点的 cap32 完整
  \(k=1,2,3,4\) 修复球分别检查 0、301、25,878、609,613 个有效
  扩展，均无 \(\Delta=11\) 结构合格命中。
- Round 9 在真实 cap26 字符目标上首次离开零字符平台：两个 500 步
  sampled-character 种子分别达到 4 与 3 个频率不超过 26 的主字符。
  两套独立 bitset 验证器在临时频率上限 53 下核对了成员数、互异性、
  并封闭和当前坐标频率；另一次整数结构检查确认空集/全集分支以及
  `nonseparating=unused=small_members=0`。但 cap26 下仍有 247/452 对
  未分离行，精确 13 列嵌入分别至少要到 cap40/cap41；它们是启发式
  踏脚石，不是反例。完整参数、哈希和受限五交换结果见
  [Round 9 摘要](results/round9_summary.md)。
- Round 10 的精确谱审计显示，单纯增加 cap26 主字符会把真实 13 列嵌入
  阈值从 cap37 恶化到 cap40/cap41。新嵌入阈值目标确认 empty1/empty0
  的精确阈值仍为 cap33/cap34。独立纯整数检查器重建各 13 个合格主字符，
  按列数递增分别检查 8,100/8,191 个子集后认证最少覆盖列数为 10/12；
  两个重嵌入族
  仍为 `Delta=13/15`，不是反例。固定中心阴性扫描也不是全局证明。
  完整参数与哈希见
  [Round 10 摘要](results/round10_summary.md)。
- Round 10 又把全局 CEGAR 缓存从 476,219 扩到 478,530 条不同的有效
  闭包三元组；两空集分支新增单轮都为 `round_limit`，没有闭合候选、
  UNSAT 或 proof trace。缓存逐行审计 0 错误，SHA-256 为
  `9069d8681331937f854bcdd1f33d0db92aa955678cd6d0a691a6547e498ba8d2`；
  有效 cut 缓存本身仍不是证明证书。
- Round 11 将嵌入退火词典序改成“先跨越 `L<=cap` 与 `G<=13`，
  再优化 cap 专属缺陷”，并在输出写入
  `objective_version=threshold-crossing-v2`。empty1 的五个 500 步诊断
  均未降低 `L=33`；empty0 把 cap33 未分离行对从 3 降到 2，但重嵌入
  仍为 cap34、最少 12 列、`Delta=15`。全邻域旧目标下降能把可用字符
  增到 11，却把 `L` 恶化到 36，说明该方向是权衡而不是 cap34 突破。
  这是启发式迹象，不是局部或全局无解证明。详见
  [Round 11 摘要](results/round11_summary.md)。
- Round 11 的 MILP CEGAR 两分支与新增每次调用 100,000 冲突预算的 PB-SAT
  两分支各续跑一轮，最终公共缓存为 482,176 条唯一有效三元组，逐行审计
  0 错误，SHA-256
  `c115ac02b9d1b750928c0dc0410cf65d03e71f38f17900c0839644367d34f99d`。
  四次都没有闭合候选、UNSAT 或 proof trace；缓存仍不是证明证书。

没有找到反例，也没有得到 \(13/51\) 或 \(13/53\) 的无解证书。

## 复现

```bash
make test
make verify-best
make verify-swaps
make verify-round4
make verify-round5
make verify-round6
make verify-round10
make verify-round11

python3 verifier.py results/best_m13_n51_delta5_empty0_cloned.txt \
  --max-frequency 28
python3 independent_verifier.py \
  results/best_m13_n51_delta5_empty0_cloned.txt --max-frequency 28

PYTHONPATH=.vendor python3 sat_prove_small.py \
  --fixed-universe-size 6 --fixed-family-size 53 \
  --fixed-frequency-cap 28 --output-directory proofs/m6_n53_cap28

tools/drat-trim/drat-trim \
  proofs/small/m6/empty0.cnf proofs/small/m6/empty0.drat
tools/drat-trim/lrat-check \
  proofs/small/m6/empty0.cnf proofs/small/m6/empty0.lrat
```
