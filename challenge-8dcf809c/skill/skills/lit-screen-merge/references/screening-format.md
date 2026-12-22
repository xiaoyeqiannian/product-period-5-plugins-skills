# 筛选结果文件格式（screening-format）

每位研究者产出一个 TSV（制表符分隔）文件，UTF-8 编码，无 BOM（脚本会兼容 BOM）。

## 列

| 列 | 必填 | 说明 |
|---|---|---|
| `paper_id` | 是 | 文献唯一编号，两位研究者必须使用**同一编号体系**（例如导出库中的 accessid）。 |
| `decision` | 是 | `include`（纳入）/ `exclude`（排除）/ `maybe`（拿不准，需讨论）三选一，小写。 |
| `reason` | 否 | 自由文本理由；只有写清理由，讨论阶段才能对照判断差异原因。 |

## 例子

```
paper_id	decision	reason
1	include	封控期绿地暴露与心理健康的纵向队列
3	exclude	研究对象为乡村绿地，不符合城市绿地标准
6	maybe	横断面研究，暴露与结局口径不统一
```

## 决议文件（可选，讨论后补）

讨论结束后，把最终决定写进 `resolutions.tsv`（表头：`paper_id` / `final_decision` / `resolved_by` / `note` / `updated_at`）。
`final_decision` 仍取 `include` / `exclude` / `maybe` 之一；`resolved_by` 写最终拍板者；重跑合并后，
`merge.disagreements.tsv` 中对应条目会标记为 `resolved` 并带上最终决定。
对两人初筛都判 `maybe` 的论文：若此处记录 `include`/`exclude`，`final_list.py` 将其标为
`phase=resolved` 并记 `resolved_by`；若全文复核结论**仍是 `maybe`**，则保持 `phase=agreed`、
`resolved_by` 留空（复核记录只保留在 `note` 与台账里），并继续留在待全文队列中。

同一 `paper_id` 应只保留一条唯一裁决（字段完全相同的重复行会合并去重）；若同一 `paper_id` 出现字段不同的多条记录，脚本会报出冲突的数据记录序号（从表头后第 1 条起算）并停止，保留原表、不写新输出，不按行序静默取舍。请在副本中确认每篇唯一裁决后，换新输出目录重跑。

## 兼容性说明

- 如果团队已有共享表格（Excel / 在线文档），截图或导出的 CSV 只需改成制表符分隔、补齐三列即可复用，
  不必另起一套。脚本标准库即可解析，不依赖 Excel / 在线文档特定 SDK。
- paper_id 一旦使用，不要随意改动；若要修订某条理由，直接在原文件里改对应行后重跑合并即可（脚本幂等）。