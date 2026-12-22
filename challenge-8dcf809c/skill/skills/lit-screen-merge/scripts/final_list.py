#!/usr/bin/env python3
"""lit-screen-merge companion — synthesize the final inclusion list (最终入选清单).

This is an *optional post-processor* that runs AFTER the frozen plugin. It only
reads the plugin's own outputs (merge.agreements.tsv / merge.disagreements.tsv /
merge.resolutions.tsv) and collapses them into ONE handoff artifact a downstream
member (full-text reader / data extractor) can consume directly:

  - merge.final_list.tsv : one row per paper in the union, with the final decision
    (include / exclude / maybe / tbd) and where it came from (agreed | resolved |
    open | single), plus both reviewers' original decisions for audit.
  - merge.screenflow.txt : the screening-flow funnel counts (筛选流程计数), from
    union → both-screened → agree/disagree/single → final include/exclude/maybe/tbd.
  - merge.fulltext_queue.tsv : the papers whose disposition is NOT yet a terminal
    include/exclude (i.e. "maybe" or "tbd") — the explicit handoff queue for the
    full-text reviewer, with a per-row next_step.

It deliberately does NOT change the plugin or its four outputs. Standard library only.

One semantic correction it applies on top of the (frozen) plugin: a paper that
BOTH reviewers voted "maybe" is only *provisionally* decided (title/abstract stage);
a later decision recorded in resolutions.tsv (the full-text verdict) wins, so an
agreed-maybe paper can settle to include/exclude instead of being stuck at "maybe"
forever. This mirrors the real two-stage title/abstract → full-text flow.
If the full-text verdict is STILL "maybe", the row stays phase=agreed with an empty
`resolved_by` (only the note keeps the review record) and remains in
merge.fulltext_queue.tsv — an unresolved paper is never disguised as resolved.
The funnel counts initial agreement separately from true disagreement adjudication.

Exit code: 0 = ok; 2 = the merge outputs are missing/malformed (loud, like the plugin).
"""

import argparse
import csv
import os
import re
import sys


def fail(msg):
    print("gen_final_list: error:", msg, file=sys.stderr)
    sys.exit(2)


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def read_tsv(path, what):
    if not os.path.isfile(path):
        fail("missing %s %r (run the plugin first)" % (what, path))
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return rows


def decision_columns(header):
    """Return [a_dec, b_dec] column names for a disagreements-style header."""
    decs = [c for c in header if c.endswith("_decision") and c != "final_decision"]
    if len(decs) != 2:
        fail("expected exactly 2 reviewer *_decision columns, got %r" % decs)
    return decs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", required=True,
                    help="plugin output dir (contains merge.agreements/disagreements/resolutions)")
    args = ap.parse_args()

    agr = read_tsv(os.path.join(args.out_dir, "merge.agreements.tsv"), "agreements")
    dis = read_tsv(os.path.join(args.out_dir, "merge.disagreements.tsv"), "disagreements")
    res = read_tsv(os.path.join(args.out_dir, "merge.resolutions.tsv"), "resolutions")

    # ---- identify the two reviewer decision column names (label-aware) ----
    if not dis and not agr:
        fail("both agreements and disagreements are empty in %r" % args.out_dir)
    dis_decs = decision_columns(dis[0].keys()) if dis else None
    if dis_decs is None:
        # no disagreements at all: derive label from the agreements reason columns
        reason_cols = [c for c in agr[0].keys() if c.endswith("_reason")]
        if len(reason_cols) != 2:
            fail("cannot derive reviewer labels from agreements columns %r" % list(agr[0].keys()))
        lab_a = reason_cols[0].rsplit("_reason", 1)[0]
        lab_b = reason_cols[1].rsplit("_reason", 1)[0]
        dis_decs = [lab_a + "_decision", lab_b + "_decision"]

    a_dec, b_dec = dis_decs

    # ---- resolutions ledger by paper_id ----
    led = {}
    positions = {}
    for pos, r in enumerate(res, 1):
        pid = (r.get("paper_id") or "").strip()
        if pid:
            if pid in led:
                if led[pid] != r:
                    fail(f"resolutions: {pid} 第 {positions[pid]}、{pos} 条数据冲突。保留原表，在副本确认唯一裁决后重跑。")
                continue
            positions[pid] = pos
            led[pid] = r

    # ---- rows: pid -> final decision + phase + both decisions + resolver ----
    rows = {}
    for r in agr:
        pid = (r.get("paper_id") or "").strip()
        dec = (r.get("decision") or "").strip()
        if dec not in {"include", "exclude", "maybe"}:
            fail("agreements: bad decision %r for %r" % (dec, pid))
        # An agreed "maybe" is only *provisional* (title/abstract). If a later
        # full-text decision was recorded in resolutions.tsv, it wins, so the
        # paper can settle to include/exclude instead of being stuck at "maybe".
        lr = led.get(pid)
        fulltext_override = None
        if dec == "maybe" and lr is not None:
            fd = (lr.get("final_decision") or "").strip()
            if fd:
                if fd not in {"include", "exclude", "maybe"}:
                    fail("resolutions: bad final_decision %r for %r" % (fd, pid))
                fulltext_override = {
                    "final_decision": fd,
                    "resolved_by": (lr.get("resolved_by") or "").strip(),
                    "note": (lr.get("note") or "").strip(),
                }
        if fulltext_override is not None:
            still_maybe = fulltext_override["final_decision"] == "maybe"
            rows[pid] = {
                "paper_id": pid,
                a_dec: dec,
                b_dec: dec,
                "final_decision": fulltext_override["final_decision"],
                # include/exclude settles the provisional maybe (resolved);
                # still-maybe keeps the initial agreement and is NOT resolved.
                "phase": "agreed" if still_maybe else "resolved",
                # `resolved_by` means "who settled the decision": a still-maybe
                # verdict settles nothing, so leave it empty (review record stays
                # in the note; the resolutions ledger keeps the reviewer name).
                "resolved_by": "" if still_maybe else fulltext_override["resolved_by"],
                "note": fulltext_override["note"],
            }
        else:
            rows[pid] = {
                "paper_id": pid,
                a_dec: dec,
                b_dec: dec,
                "final_decision": dec,
                "phase": "agreed",
                "resolved_by": "",
                "note": "",
            }

    for r in dis:
        pid = (r.get("paper_id") or "").strip()
        status = (r.get("status") or "").strip()
        da = (r.get(a_dec) or "").strip()
        db = (r.get(b_dec) or "").strip()
        final = (r.get("final_decision") or "").strip()
        resolved_by = (r.get("resolved_by") or "").strip()
        note = (r.get("note") or "").strip()
        if status == "resolved":
            phase = "resolved"
        elif status == "open":
            phase = "open"
            final = "tbd"
        elif status == "single-screened":
            phase = "single"
            final = "tbd"
        else:
            fail("disagreements: unknown status %r for %r" % (status, pid))
        if phase == "single":
            # keep the (missing) marker for the side that hasn't screened yet.
            # But nobody has made a FINAL decision here, so `resolved_by` must be
            # empty: the disagreements.tsv `resolved_by` column for single rows
            # carries the *single screener's* label, which is not a resolver.
            # Clearing it keeps the "拍板者 / resolved_by" field honest for auditing.
            resolved_by = ""
        rows[pid] = {
            "paper_id": pid,
            a_dec: da,
            b_dec: db,
            "final_decision": final if phase != "open" else "tbd",
            "phase": phase,
            "resolved_by": resolved_by,
            "note": note,
        }

    header = ["paper_id", a_dec, b_dec, "final_decision", "phase", "resolved_by", "note"]
    out_path = os.path.join(args.out_dir, "merge.final_list.tsv")
    ordered = sorted(rows, key=natural_key)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(header)
        for pid in ordered:
            r = rows[pid]
            w.writerow([r["paper_id"], r[a_dec], r[b_dec],
                        r["final_decision"], r["phase"], r["resolved_by"], r["note"]])

    # ---- screening-flow funnel counts ----
    n_total = len(rows)
    n_phases = {}
    fulltext_settled = 0
    n_final = {}
    for r in rows.values():
        # Count initial agreement independently of later adjudication.
        phase = r["phase"]
        if r[a_dec] == r[b_dec] == "maybe":
            phase = "agreed"
            if r["final_decision"] in {"include", "exclude"}:
                fulltext_settled += 1
        n_phases[phase] = n_phases.get(phase, 0) + 1
        fd = r["final_decision"]
        n_final[fd] = n_final.get(fd, 0) + 1
    both = n_phases.get("agreed", 0) + n_phases.get("resolved", 0) + n_phases.get("open", 0)

    flow_path = os.path.join(args.out_dir, "merge.screenflow.txt")
    with open(flow_path, "w", encoding="utf-8") as f:
        f.write("screening flow — handoff counts (筛选流程计数)\n")
        f.write("============================================\n")
        f.write("papers in union            : %d\n" % n_total)
        f.write("papers screened by both    : %d\n" % both)
        f.write("  agreed (initial)         : %d\n" % n_phases.get("agreed", 0))
        f.write("    of which fulltext final: %d\n" % fulltext_settled)
        f.write("  disagreement resolved    : %d\n" % n_phases.get("resolved", 0))
        f.write("  disagreement open        : %d\n" % n_phases.get("open", 0))
        f.write("  single-screened          : %d\n" % n_phases.get("single", 0))
        f.write("\nfinal decision (最终入选清单):\n")
        f.write("  include                  : %d\n" % n_final.get("include", 0))
        f.write("  exclude                  : %d\n" % n_final.get("exclude", 0))
        f.write("  maybe                    : %d\n" % n_final.get("maybe", 0))
        f.write("  tbd (open/single)        : %d\n" % n_final.get("tbd", 0))

    # ---- full-text review queue (paper whose disposition is not yet terminal) ----
    # Hand off exactly the papers that still need a human step after title/abstract
    # screening: "maybe" → full-text review; "tbd" → discuss (open) or second
    # screener (single). Terminal include/exclude papers are NOT queued.
    q_path = os.path.join(args.out_dir, "merge.fulltext_queue.tsv")
    q_header = ["paper_id", a_dec, b_dec, "disposition", "phase",
                "resolved_by", "note", "next_step"]
    queue_rows = []
    for pid in ordered:
        r = rows[pid]
        fd = r["final_decision"]
        if fd in ("include", "exclude"):
            continue
        ph = r["phase"]
        if fd == "maybe":
            step = "full-text review, then record final include/exclude in resolutions.tsv"
        elif ph == "single":
            step = "needs a second screener"
        else:  # tbd + open
            step = "discuss, then record final decision in resolutions.tsv"
        queue_rows.append([r["paper_id"], r[a_dec], r[b_dec], fd, ph,
                           r["resolved_by"], r["note"], step])
    with open(q_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(q_header)
        w.writerows(queue_rows)

    print("wrote %s (%d papers), %s, and %s (%d queued for full-text/handoff)"
          % (out_path, n_total, flow_path, q_path, len(queue_rows)))


if __name__ == "__main__":
    main()