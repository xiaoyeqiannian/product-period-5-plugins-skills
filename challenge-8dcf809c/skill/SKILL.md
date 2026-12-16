---
name: scix-lit-screen-merge
description: >-
  玻尔科学空间（SciX）科研协作插件：把两位研究者各自独立完成的文献筛选结果按文献编号合并，
  只列出意见不一致或仅一人筛过的条目，对照双方理由、记录最终决议，并生成每篇一行的
  最终入选清单与待全文精读队列，取代来回对表、翻文献库找摘要的协作方式。
  当课题是系统综述/证据综合、需要两人独立筛选同一批文献并收敛分歧时使用。
---

# scix-lit-screen-merge（科研协作插件）

把「两个人筛同一批文献、哪些需要坐下来讨论、怎么把最终决定和双方贡献记清楚」这个
科研协作环节自动化，作为**文件交接式**的轻量协作环节放进本地科学空间任务。

- **技能入口**：安装后在本地任务输入框键入 `/` 选择 `lit-screen-merge`，
  技能本体见 `skills/lit-screen-merge/SKILL.md`。
- **合并脚本**：`skills/lit-screen-merge/scripts/merge_screening.py`（Python 标准库，
  确定性、幂等、失败响亮）。
- **最终入选清单与待全文精读队列**：`skills/lit-screen-merge/scripts/final_list.py`
  （只读合并产物，合成 `merge.final_list.tsv` 与 `merge.fulltext_queue.tsv`）。
- **输入格式与脱敏样例**：`skills/lit-screen-merge/references/`。
- **安装打包**：`package.json`（`npm pack` 得 `scix-lit-screen-merge-0.1.0.tgz`），
  技能经 `cordis.patch.yml` 注册到 `@deepseek-ai/dsh-skill-filesystem`。

## 适用场景（何时用我）

- 两人（或两角色，如初筛者 + 复核者）独立筛选同一批文献做系统综述 / 证据综合。
- 已有每人一份「paper_id + decision + reason」的筛选清单（TSV/CSV），需要收敛分歧。
- 想要可复现、可核对的结论台账，而不是在聊天里一段段发「第 4 篇你怎么看」。

## 完整用法、输出与核验约定

见技能本体 `skills/lit-screen-merge/SKILL.md`（含输入示例、执行命令、五+三件输出说明、
讨论后如何收敛交接、可靠性与边界）。
