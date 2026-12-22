---
name: lit-screen-merge
description: >-
  把两位研究者独立完成的文献筛选结果按文献编号合并，只列出意见不一致或仅一人筛过的条目，
  对照双方理由并记录最终决议，取代来回对表、翻文献库找摘要的协作方式。
  当课题是系统综述/证据综合、需要两人独立筛选同一批文献并收敛分歧时使用。
---

# 文献筛选意见合并（lit-screen-merge）

把「两个人筛同一批文献、哪些需要坐下来讨论」这个协作环节自动化：两位研究者各自
在本地记录每篇文献该留还是该排除、以及理由；本技能按文献编号合并两份结果，**只把
意见不同的条目挑出来**，对照双方的决策与理由，并把讨论后的最终决定记录在文献下面，
重跑即可得到完整台账。

## 适用场景（何时用我）

- 两人（或两角色，如初筛者 + 复核者）独立筛选同一批文献做系统综述 / 证据综合。
- 已有每人一份「paper_id + decision + reason」的筛选清单（TSV/CSV），需要收敛分歧。
- 想要可复现、可核对的结论台账，而不是在聊天里一段段发「第 4 篇你怎么看」。

## 输入（使用前需要什么材料）

1. 研究者 A 的筛选结果文件（TSV）：`paper_id` / `decision` / `reason`。
2. 研究者 B 的筛选结果文件（TSV）：同一套 `paper_id` 编号体系。
3.（可选）已有的决议台账 `resolutions.tsv`（讨论过一次后再跑时带上）。

文件格式细节见 `references/screening-format.md`；可以先把随包样例
`references/sample/alice.tsv`、`references/sample/bob.tsv` 当作模板改名字和行即可。

## 执行（我怎么合并）

调用随包脚本（Python 标准库，无第三方依赖）：

```bash
python3 scripts/merge_screening.py \
  --a 研究者A的筛选.tsv --a-label alice \
  --b 研究者B的筛选.tsv --b-label bob \
  [--resolutions resolutions.tsv] \
  --out-dir merge-out
```

执行前先向使用者确认两点：`--a`/`--b` 分别是哪一位研究者的文件；`--a-label`/`--b-label`
用不含空格短名（如 `alice`/`bob` 或成员姓名拼音），它会出现在输出列名里，便于核对各自贡献。

## 输出（到哪核对结果）

`--out-dir` 下生成四个文件，都在同一目录里对齐核对：

- `merge.summary.txt`：总篇数、一致纳入/排除/待定、分歧数、一致率、Cohen's kappa，
  以及分开计数的**待讨论 open 分歧**与**待补筛 single-screened**条目数。
- `merge.disagreements.tsv`：**需要跟进的条目**——两人意见不同的分歧（`status=open` 待讨论 /
  `status=resolved` 已拍板），以及仅一人筛过、需另一人独立补筛的条目（`status=single-screened`）。
  每行并排两人的 decision 和 reason；`resolved_by` 只在 `status=resolved` 时填拍板者，
  `open` 与 `single-screened` 行留空（唯一筛过者写在 `note` 里，不是拍板者）。
- `merge.agreements.tsv`：两人一致、无需讨论的条目（含双方理由备查）。
- `merge.resolutions.tsv`：**决议台账（原始追加写入）**——它只逐字回写 `--resolutions`
  输入的那几行（`paper_id` / `final_decision` / `resolved_by` / `note`），**不含两人一致的条目**。

生成最终入选清单（可选的第二步，仍是纯脚本、不动上面四件产物）：

```bash
python3 scripts/final_list.py --out-dir merge-out
```

它会额外生成三份**交给下一位成员（全文精读 / 数据提取）的直接可用清单**：

- `merge.final_list.tsv`：**每篇一行**的最终入选清单，列
  `paper_id` / `alice_decision` / `bob_decision` / `final_decision` / `phase` /
  `resolved_by` / `note`；`final_decision ∈ {include, exclude, maybe, tbd}`，
  `phase ∈ {agreed, resolved, open, single}`（`tbd` = 尚待讨论或尚需另一人补筛）。
  两人的原始决定并排列出，便于核对各自贡献。`resolved_by` 仅在 `phase=resolved`
  时填**拍板者**；`agreed`、`open` 与 `single` 行此项为空（尚无人拍板，`single` 行的
  `note` 已注明唯一筛过者是谁）。注：两人都判 `maybe` 的「一致 maybe」在标题/摘要
  阶段只是**暂定**；若有人在 `resolutions.tsv` 记下全文决定：include/exclude 时该行转为
  `phase=resolved` 并采用该决定（`resolved_by` 记拍板者）；若全文复核结论**仍是 `maybe`**，
  该行保持 `phase=agreed`、`resolved_by` 留空（复核记录保留在 `note`，`resolutions.tsv`
  台账保留复核人），并继续留在 `merge.fulltext_queue.tsv`，不把未决行标成已决议。
- `merge.fulltext_queue.tsv`：**待全文精读队列**——只列出尚未终局（`maybe`/`tbd`）的论文，
  每行带 `disposition` / `phase` / `next_step`（全文核实后回填 include/exclude；或补筛/再讨论），
  交给下一位成员直接接着做，无需自己从 final_list 里挑。
- `merge.screenflow.txt`：筛选漏斗计数——总篇数 → 两人都筛 → 初筛一致（含其中经全文定案子项）/
  真正分歧(已决议/待讨论)/仅一人筛 → 最终 include / exclude / maybe / tbd 各多少；
  初筛一致后由全文定案的论文不计入「分歧裁决」，一次看清流程走到哪一步、还剩多少要收口。

## 讨论后如何收敛、如何交接

1. 打开 `merge.disagreements.tsv`，只针对 `open` 的少数条目逐条讨论——
   每行已并排给出摘要号、双方 decision 与 reason，无需再去文献库翻摘要。
2. 双方达成一致后，把最终决定写进 `resolutions.tsv`（追加一行：
   `paper_id`、`final_decision`、`resolved_by`、`note`、`updated_at`）。仅一人筛过的条目
   由另一方补筛后同样走此流程。
3. 重新运行上面的命令（带上 `--resolutions resolutions.tsv`），`merge.disagreements.tsv`
   里对应条目的 `status` 会变成 `resolved`，`merge.summary.txt` 会分开显示还剩多少条
   `disagreement (open)` 待讨论、多少条 `single-screened` 待补筛。
4. 运行 `scripts/final_list.py`（见「输出」），把 `merge.final_list.tsv` 作为**最终入选清单**
   交给下一位成员（如全文精读 / 数据提取的人）：它把两人一致的条目与已决议的分歧合成一份
   「每篇一行、带最终决定与双方贡献」的清单，正是交接时最需要的那一份。
5. 对标题/摘要阶段仍停在 `maybe` 的论文，按 `merge.fulltext_queue.tsv` 逐篇做全文精读：
   把全文结论（include/exclude）写回 `resolutions.tsv`，再重跑 `final_list.py`——这些
   「一致 maybe」论文会随之 settle 成 include/exclude 并离开队列；若全文复核后结论**仍是
   `maybe`**，`final_list.py` 保持其 `phase=agreed`、`resolved_by` 留空并在 `note` 保留复核记录，
   该论文继续留在 `merge.fulltext_queue.tsv` 等下一轮核实，不会被误记为已决议。

## 可靠性与核验约定

- **确定性**：同一输入 → 同一输出，脚本幂等；换一份筛选文件，或修订某条理由后重跑，
  结果按 paper_id 稳定对齐，不破坏已有决议。
- **可核对贡献**：输出列按 `--a-label`/`--b-label` 分开，双方各自的 decision/reason 一目了然，
  已拍板条目的最终决定由 `resolved_by` 标注拍板者（`open`/`single-screened`/初筛一致的
  未决 `maybe` 不填，避免把「唯一筛过者」或「复核人」误读成「拍板者」）。
- **失败响亮**：输入缺列、decision 非法或 paper_id 重复会打印具体哪一行哪个字段出错并退出，
  不会静默给出错误结论。
- **同篇裁决唯一**：`resolutions.tsv` 同一 `paper_id` 只应有一条唯一裁决。字段完全相同的重复行会合并去重；同一 `paper_id` 出现字段不同的多条记录时，`merge_screening.py` 与 `final_list.py` 都会停止并响亮报错（报出冲突的数据记录序号，从表头后第 1 条起算），保留原表、不写新输出、不按行序静默取舍。请在副本中确认每篇唯一裁决后，换新 `--out-dir` 重跑；失败时旧输出目录里的文件仍属上一次成功运行的结果。

## 边界（不做什么）

- 不做检索、不自动打分文献质量，只合并**已经**做好的筛选判断。
- 不做全文下载/去重，paper_id 体系由团队在检索导出阶段统一。
- 若要跨设备实时共同编辑同一份数据，请接入团队已有的共享存储/服务；本技能按「文件交接」
  方式工作，适合双方先后处理材料、批量收敛分歧的场景。
