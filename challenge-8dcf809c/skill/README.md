# scix-lit-screen-merge

玻尔科学空间（SciX）本地任务技能插件：把「两位研究者独立筛选同一批文献、然后收敛分歧」的
协作环节自动化。

安装后，在本地任务输入框键入 `/` 选择 **lit-screen-merge** 技能，提供两位研究者的筛选结果
文件（每份 TSV：`paper_id` / `decision` / `reason`），插件合并两份结果并输出：

- `merge.summary.txt` — 一致率、Cohen's kappa、待讨论 open 分歧数与待补筛 single-screened 数
- `merge.disagreements.tsv` — 需跟进条目：open/resolved 分歧与仅一人筛过待补筛（并排双方理由）
- `merge.agreements.tsv` — 一致的条目
- `merge.resolutions.tsv` — 讨论后追加写入的决议台账（不含一致条目）
- `merge.final_list.tsv` — **最终入选清单**（每篇一行 + 最终决定 + 双方贡献，由 `final_list.py` 生成）
- `merge.fulltext_queue.tsv` — **待全文精读队列**（尚未终局的 maybe/tbd 论文，带 next_step 交给下一位成员）
- `merge.screenflow.txt` — 筛选漏斗计数（union → 双方都筛 → 初筛一致/真正分歧/仅一人筛 → 最终 include/exclude/maybe/tbd；初筛一致后经全文定案的论文单独列为子项，不算分歧裁决）
- `resolutions.tsv` 同篇裁决唯一：完全相同的重复行会去重；同一 `paper_id` 字段冲突时，
  `merge_screening.py` 与 `final_list.py` 都会响亮报错（报出冲突记录序号，从表头后第 1 条起算）
  并保留原表、不写新输出，不按行序静默取舍；请在副本确认唯一裁决后换新输出目录重跑。

## 包内结构

```
skills/lit-screen-merge/SKILL.md                      # 技能本体
skills/lit-screen-merge/scripts/merge_screening.py    # 确定性合并脚本（Python 标准库）
skills/lit-screen-merge/scripts/final_list.py         # 最终入选清单 + 待全文精读队列合成脚本（只读合并产物）
skills/lit-screen-merge/references/screening-format.md # 输入格式
skills/lit-screen-merge/references/sample/*.tsv       # 脱敏样例
```

## 复用来源与改进

- 协作痛点取自公开研究：综述双人独立筛选在标题摘要阶段有约 3% 判断不一致
  （Nature Cities `s44284-023-00020-6`）。
- 现有工具（Rayyan / Covidence 等）偏向「在线共筛 + 冲突界面」，但要求全程在网页平台内
  操作、导出后才能对表；本插件把「合并两个已有筛选文件 → 分歧优先讨论 → 就地记录决议」
  放进本地科学空间任务，作为**文件交接式**协作的轻量环节，脚本标准库即可运行、可复现。