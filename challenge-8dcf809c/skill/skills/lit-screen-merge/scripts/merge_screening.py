#!/usr/bin/env python3
"""lit-screen-merge — merge two researchers' independent literature-screening decisions.

确定性合并两位研究者独立完成的文献筛选结果，只把「意见不一致」或「仅一人筛过」的条目
挑出来，并维护一份最终决议台账。全程只使用 Python 标准库，无第三方依赖。

Inputs
------
1. 两个筛选结果文件（TSV，UTF-8，表头必须为 paper_id / decision / reason）：
   - 每行一篇文献；decision ∈ {include, exclude, maybe}
   - reason 是自由文本的理由（可为空）
2.（可选）决议文件 resolutions.tsv（paper_id / final_decision / resolved_by / note / updated_at）

Outputs（写到 --out-dir）
--------
- merge.summary.txt        计数、一致率、Cohen's kappa、仍待讨论的条目
- merge.disagreements.tsv  要求讨论的条目（意见不同 或 仅一人筛过），含双方理由与状态
- merge.agreements.tsv     两人一致、无需讨论的条目
- merge.resolutions.tsv    最终决议台账（每次运行后按 paper_id 合并去重）

Exit code：0 = 成功；2 = 输入格式错误（会打印是哪一行哪个字段出错）。
"""

import argparse
import csv
import os
import sys
from collections import Counter

VALID_DECISIONS = {"include", "exclude", "maybe"}


def fail(msg):
    print("lit-screen-merge: error:", msg, file=sys.stderr)
    sys.exit(2)


def load_screenings(path, label):
    """读取一份筛选结果，返回 {paper_id: (decision, reason)}。"""
    if not os.path.isfile(path):
        fail("missing file %r (%s)" % (path, label))
    rows = {}
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames is None:
            fail("empty file %r (%s)" % (path, label))
        norm = {c.strip().lower(): c for c in reader.fieldnames}
        for col in ("paper_id", "decision"):
            if col not in norm:
                fail("%s: missing column %r (got %r)" % (label, col, reader.fieldnames))
        pid_col = norm["paper_id"]
        dec_col = norm["decision"]
        reason_col = norm.get("reason", "reason")
        for lineno, row in enumerate(reader, start=2):
            pid = (row.get(pid_col) or "").strip()
            dec = (row.get(dec_col) or "").strip().lower()
            reason = (row.get(reason_col) or "").strip()
            if not pid:
                fail("%s:%d: empty paper_id" % (label, lineno))
            if dec not in VALID_DECISIONS:
                fail("%s:%d: bad decision %r for paper %r (allowed: include|exclude|maybe)"
                     % (label, lineno, dec, pid))
            if pid in rows:
                fail("%s:%d: duplicate paper_id %r" % (label, lineno, pid))
            rows[pid] = (dec, reason)
    return rows


def load_resolutions(path):
    """读取决议台账，返回 {paper_id: {final_decision, resolved_by, note, updated_at}}。"""
    if not path or not os.path.isfile(path):
        return {}
    rows = {}
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames is None:
            return {}
        norm = {c.strip().lower(): c for c in reader.fieldnames}
        if "paper_id" not in norm:
            fail("resolutions: missing column paper_id")
        positions = {}
        for pos, row in enumerate(reader, 1):
            pid = (row.get(norm["paper_id"]) or "").strip()
            if not pid:
                continue
            decision = {
                "final_decision": (row.get(norm.get("final_decision", "final_decision")) or "").strip(),
                "resolved_by": (row.get(norm.get("resolved_by", "resolved_by")) or "").strip(),
                "note": (row.get(norm.get("note", "note")) or "").strip(),
                "updated_at": (row.get(norm.get("updated_at", "updated_at")) or "").strip(),
            }
            if pid in rows:
                if rows[pid] != decision:
                    fail(f"resolutions: {pid} 第 {positions[pid]}、{pos} 条数据冲突。保留原表，在副本确认唯一裁决后重跑。")
                continue
            positions[pid] = pos
            rows[pid] = decision
    return rows


def cohens_kappa(a_rows, b_rows):
    """对两人共同筛过的条目计算名义变量（include/exclude/maybe）的 Cohen's kappa。"""
    cats = sorted(VALID_DECISIONS)
    common = [p for p in a_rows if p in b_rows]
    n = len(common)
    if n == 0:
        return None, 0
    table = {c: Counter() for c in cats}
    for p in common:
        table[a_rows[p][0]][b_rows[p][0]] += 1
    po = sum(table[c][c] for c in cats) / n
    # 期望一致率：按边缘分布
    a_marg = Counter(a_rows[p][0] for p in common)
    b_marg = Counter(b_rows[p][0] for p in common)
    pe = sum(a_marg[c] * b_marg[c] for c in cats) / (n * n)
    if abs(1 - pe) < 1e-12:
        return 1.0 if abs(po - 1) < 1e-12 else 0.0, n
    return (po - pe) / (1 - pe), n


def main():
    ap = argparse.ArgumentParser(description="merge two literature screening results")
    ap.add_argument("--a", required=True, help="researcher A screening TSV")
    ap.add_argument("--b", required=True, help="researcher B screening TSV")
    ap.add_argument("--a-label", default="researcher_a", help="column label for A")
    ap.add_argument("--b-label", default="researcher_b", help="column label for B")
    ap.add_argument("--resolutions", default=None, help="optional resolutions TSV")
    ap.add_argument("--out-dir", default=".", help="output directory")
    args = ap.parse_args()

    a = load_screenings(args.a, "A")
    b = load_screenings(args.b, "B")
    res = load_resolutions(args.resolutions)

    os.makedirs(args.out_dir, exist_ok=True)

    all_pids = sorted(set(a) | set(b))
    a_label = args.a_label
    b_label = args.b_label

    disagree_rows = []
    agree_rows = []
    n_agree_include = 0
    n_agree_exclude = 0
    n_agree_maybe = 0
    n_disagree_open = 0
    n_disagree_resolved = 0
    n_single = 0

    for pid in all_pids:
        in_a = pid in a
        in_b = pid in b
        if in_a and in_b:
            da, ra = a[pid]
            db, rb = b[pid]
            if da == db:
                agree_rows.append([pid, da, ra, rb])
                if da == "include":
                    n_agree_include += 1
                elif da == "exclude":
                    n_agree_exclude += 1
                else:
                    n_agree_maybe += 1
            else:
                r = res.get(pid, {})
                final_decision = r.get("final_decision", "")
                status = "resolved" if final_decision else "open"
                if status == "open":
                    n_disagree_open += 1
                else:
                    n_disagree_resolved += 1
                disagree_rows.append([
                    pid, da, ra, db, rb, status, final_decision,
                    r.get("resolved_by", ""), r.get("note", ""),
                ])
        else:
            # 仅一人筛过
            n_single += 1
            if in_a:
                da, ra = a[pid]
                disagree_rows.append([
                    pid, da, ra, "(missing)", "", "single-screened", "",
                    "", "only %s screened; needs a second pass" % a_label,
                ])
            else:
                db, rb = b[pid]
                disagree_rows.append([
                    pid, "(missing)", "", db, rb, "single-screened", "",
                    "", "only %s screened; needs a second pass" % b_label,
                ])

    kappa, n_common = cohens_kappa(a, b)

    # disagreements.tsv
    disc_header = ["paper_id", "%s_decision" % a_label, "%s_reason" % a_label,
                   "%s_decision" % b_label, "%s_reason" % b_label,
                   "status", "final_decision", "resolved_by", "note"]
    disc_path = os.path.join(args.out_dir, "merge.disagreements.tsv")
    with open(disc_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(disc_header)
        w.writerows(disagree_rows)

    # agreements.tsv
    agr_path = os.path.join(args.out_dir, "merge.agreements.tsv")
    with open(agr_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["paper_id", "decision", "%s_reason" % a_label, "%s_reason" % b_label])
        w.writerows(agree_rows)

    # resolutions.tsv（最终决议台账：讨论阶段人工补入的条目原样落盘并入账）
    res_path = os.path.join(args.out_dir, "merge.resolutions.tsv")
    header = ["paper_id", "final_decision", "resolved_by", "note", "updated_at"]
    with open(res_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(header)
        for pid in sorted(res):
            w.writerow([pid, res[pid]["final_decision"], res[pid]["resolved_by"],
                        res[pid]["note"], res[pid]["updated_at"]])

    # summary.txt
    n_total = len(all_pids)
    n_agree = n_agree_include + n_agree_exclude + n_agree_maybe
    agreement_rate = (n_agree / n_common * 100) if n_common else 0.0
    kappa_txt = "%.4f" % kappa if kappa is not None else "n/a"
    summ_path = os.path.join(args.out_dir, "merge.summary.txt")
    with open(summ_path, "w", encoding="utf-8") as f:
        f.write("document screening merge — summary\n")
        f.write("==================================\n")
        f.write("researcher A            : %d screened (%s)\n" % (len(a), a_label))
        f.write("researcher B            : %d screened (%s)\n" % (len(b), b_label))
        f.write("papers in union         : %d\n" % n_total)
        f.write("papers screened by both : %d\n" % n_common)
        f.write("  agreed include        : %d\n" % n_agree_include)
        f.write("  agreed exclude        : %d\n" % n_agree_exclude)
        f.write("  agreed maybe          : %d\n" % n_agree_maybe)
        f.write("  disagreement (open)   : %d\n" % n_disagree_open)
        f.write("  disagreement (resolved): %d\n" % n_disagree_resolved)
        f.write("  single-screened       : %d\n" % n_single)
        f.write("\n")
        f.write("agreement rate          : %.1f%% (%d/%d)\n" % (agreement_rate, n_agree, n_common))
        f.write("Cohen's kappa (3-class) : %s\n" % kappa_txt)
        f.write("\n")
        f.write("files written:\n")
        f.write("  %s  -> %d open conflict(s) to discuss, %d single-screened need a second screen\n"
                % (os.path.basename(disc_path), n_disagree_open, n_single))
        f.write("  %s -> %d rows agreed (no discussion)\n" % (os.path.basename(agr_path), len(agree_rows)))
        f.write("  %s  -> final-decision ledger\n" % os.path.basename(res_path))
        f.write("\nnext step: discuss open conflicts and record decisions in resolutions.tsv\n")
        f.write("(paper_id / final_decision / resolved_by / note); obtain missing independent\n")
        f.write("screens for single-screened rows and re-run to reconcile them.\n")

    print("wrote %s (%d open conflict(s) to discuss, %d single-screened need a second screen, %d agreed, kappa=%s)"
          % (disc_path, n_disagree_open, n_single, len(agree_rows), kappa_txt))


if __name__ == "__main__":
    main()