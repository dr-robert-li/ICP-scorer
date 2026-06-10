#!/usr/bin/env python3
"""
build_outputs.py — derive the output bundle from per-lead JSON. PURE PYTHON, no LLM,
no fresh decisions: every artifact is a deterministic projection of runs/.../leads/*.json
and the stored rubric -> explainability by construction.

Slice 1 emits leads_scored.csv. Later layers add the sidecars (all guarded by flags so
this script stays the single output builder):
  - citations.json          per-lead source inventory
  - scoring_taxonomy.md     applied-rubric snapshot + per-lead rationale
  - data_decisions.json     per-lead missing-data handling

Columns (dynamic from rubric categories):
    dupe_id | name | <cat1..catN> | confidence | aggregate | grade
dupe_id is dropped when identity resolution was accepted (--resolved).

Usage:
    build_outputs.py --run <run_dir> --icp <slug> [--out <dir>] [--resolved]
                     [--sidecars]
"""

import os
import sys
import csv
import json
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))
import icp_store  # noqa: E402


def _cat_keys(rubric: dict) -> list:
    return [c["key"] for c in rubric.get("categories", [])]


def write_csv(run_dir: str, rubric: dict, out_dir: str, resolved: bool) -> str:
    leads = icp_store.load_all_leads(run_dir)  # sorted aggregate desc = stack-ranked
    cats = _cat_keys(rubric)
    header = (["name"] if resolved else ["dupe_id", "name"]) + cats + \
             ["confidence", "aggregate", "grade"]
    path = os.path.join(out_dir, "leads_scored.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for ld in leads:
            row = [] if resolved else [ld.get("dupe_id", "")]
            row.append(ld.get("name") or ld.get("company") or "")
            for k in cats:
                row.append(ld.get("categories", {}).get(k, {}).get("score", ""))
            row += [ld.get("confidence", ""), ld.get("aggregate", ""), ld.get("grade", "")]
            w.writerow(row)
    return path


def write_sidecars(run_dir: str, rubric: dict, out_dir: str) -> list:
    leads = icp_store.load_all_leads(run_dir)
    written = []

    # citations.json
    citations = {ld["stable_id"]: {
        "name": ld.get("name"),
        "sources": sorted({c for cat in ld.get("categories", {}).values()
                           for c in cat.get("citations", [])})
    } for ld in leads}
    p = os.path.join(out_dir, "citations.json")
    icp_store._write_json(p, citations); written.append(p)

    # data_decisions.json — missing-data handling per lead (+ loud mock flag)
    mock_mode = any(ld.get("scoring_source") == "mock" for ld in leads)
    decisions = {
        "_mock_mode": mock_mode,
        "_note": ("THESE SCORES ARE MOCK/FABRICATED TEST DATA — not real enrichment."
                  if mock_mode else "real scoring"),
        "leads": {ld["stable_id"]: {
            "name": ld.get("name"), "enrichment_status": ld.get("enrichment_status"),
            "scoring_source": ld.get("scoring_source"),
            "completeness": {k: cat.get("data_completeness")
                             for k, cat in ld.get("categories", {}).items()}
        } for ld in leads},
    }
    p = os.path.join(out_dir, "data_decisions.json")
    icp_store._write_json(p, decisions); written.append(p)
    if mock_mode:  # impossible-to-miss marker beside the bundle
        mp = os.path.join(out_dir, "MOCK_DATA.txt")
        with open(mp, "w", encoding="utf-8") as fh:
            fh.write("MOCK DATA — scores in this bundle were produced by the offline "
                     "deterministic heuristic (ICP_SCORER_MOCK_ENRICH / --mock), NOT real "
                     "enrichment. Do not treat as real lead scores.\n")
        written.append(mp)

    # scoring_taxonomy.md — applied rubric snapshot + per-lead rationale
    lines = [f"# Scoring taxonomy — {rubric.get('icp')} ({rubric.get('motion')})",
             f"\nRubric version: `{rubric.get('version_ts')}`  ",
             f"Aggregation: `{rubric.get('aggregation','weighted_sum_with_hard_gates')}`\n",
             "## Categories\n",
             "| key | role | weight | criteria |", "|---|---|---|---|"]
    for c in rubric.get("categories", []):
        lines.append(f"| {c['key']} | {c.get('role','weighted')} | {c.get('weight')} | "
                     f"{str(c.get('criteria','')).replace(chr(10),' ')} |")
    lines.append("\n## Anti-ICP\n")
    for a in rubric.get("anti_icp", []):
        lines.append(f"- **{a.get('signal')}** ({a.get('type')}) "
                     f"{'penalty '+str(a.get('penalty')) if a.get('type')=='soft_penalty' else a.get('action','')}")
    lines.append("\n## Per-lead rationale\n")
    for ld in leads:
        lines.append(f"### {ld.get('name')} — {ld.get('grade')} "
                     f"({ld.get('aggregate')}, conf {ld.get('confidence')})")
        for k, cat in ld.get("categories", {}).items():
            lines.append(f"- **{k}** {cat.get('score')}: {cat.get('rationale','')}")
        if ld.get("anti_icp_hits"):
            lines.append(f"- anti-ICP: {ld['anti_icp_hits']}")
        lines.append("")
    p = os.path.join(out_dir, "scoring_taxonomy.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    written.append(p)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--icp")
    ap.add_argument("--rubric")
    ap.add_argument("--out", help="mirror dir; default = run dir")
    ap.add_argument("--resolved", action="store_true", help="drop dupe_id column")
    ap.add_argument("--sidecars", action="store_true")
    args = ap.parse_args(argv)

    rubric = (icp_store._read_json(args.rubric) if args.rubric
              else icp_store.load_rubric(args.icp))
    out_dir = args.out or args.run
    os.makedirs(out_dir, exist_ok=True)

    written = [write_csv(args.run, rubric, out_dir, args.resolved)]
    # always mirror CSV into the run dir too if out differs
    if out_dir != args.run:
        written.append(write_csv(args.run, rubric, args.run, args.resolved))
    if args.sidecars:
        written += write_sidecars(args.run, rubric, out_dir)

    print(json.dumps({"written": written}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
