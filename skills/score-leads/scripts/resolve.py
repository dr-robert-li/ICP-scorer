#!/usr/bin/env python3
"""
resolve.py — Stage 4 (optional): identity resolution / dedup over enriched leads.

Groups leads that resolve to the same account (by domain, else normalized company name)
and marks duplicates. When the user ACCEPTS resolution, build_outputs is run with
--resolved (dupe_id column dropped, one row per account kept — the highest-aggregate
member as canonical). When DECLINED, this stage is skipped and dupe_id stays as the first
CSV column so duplicates are still visible (R-Q14).

This is deterministic, pure python — it does not call an LLM. For fuzzy/adversarial
identity merges across conflicting records, the agent can override using enrichment
evidence; this script handles the exact/normalized-key case.

Usage:
    resolve.py --run <run_dir>            # report duplicate groups (no mutation)
    resolve.py --run <run_dir> --prune    # keep canonical per group; move dupes aside
"""

import os
import sys
import json
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))
import icp_store  # noqa: E402


def groups(run_dir):
    leads = icp_store.load_all_leads(run_dir)
    by_key = {}
    for ld in leads:
        by_key.setdefault(ld.get("dupe_id", ld["stable_id"]), []).append(ld)
    return {k: v for k, v in by_key.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--prune", action="store_true")
    args = ap.parse_args(argv)

    g = groups(args.run)
    dupes = {k: v for k, v in g.items() if len(v) > 1}

    if args.prune:
        moved = []
        aside = os.path.join(args.run, "leads_merged_aside")
        os.makedirs(aside, exist_ok=True)
        for k, members in dupes.items():
            members.sort(key=lambda x: x.get("aggregate", 0), reverse=True)
            for dup in members[1:]:  # keep canonical (highest aggregate)
                src = icp_store.lead_path(args.run, dup["stable_id"])
                if os.path.isfile(src):
                    os.replace(src, os.path.join(aside, os.path.basename(src)))
                    moved.append(dup["stable_id"])
        print(json.dumps({"pruned": True, "groups_with_dupes": len(dupes),
                          "moved": moved}, indent=2))
    else:
        print(json.dumps({
            "total_accounts": len(g),
            "groups_with_dupes": len(dupes),
            "duplicates": {k: [m.get("name") for m in v] for k, v in dupes.items()},
        }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
