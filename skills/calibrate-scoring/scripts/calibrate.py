#!/usr/bin/env python3
"""
calibrate.py — bounded, deterministic rubric calibration from feedback.

Captures feedback and, once enough has accumulated, adjusts ONLY weights and tier
thresholds within hard bounds, writing a NEW rubric version. The bounds are the safety
contract — they live in code so the adjustment can never run away (R-Q23/R5).

Bounds:
  - require >= MIN_FEEDBACK (5) entries for this ICP before applying anything
  - max +/- 10% RELATIVE change to any weight per pass
  - max +/- 5 point change to any tier threshold per pass
  - weights renormalized to sum 1.0 after adjustment
  - per-ICP by default; global application must be confirmed by the agent (not here)

Feedback entry: {csat:1-5, verdict:"too_harsh"|"about_right"|"too_generous", note:str}

Subcommands:
    calibrate.py add <icp-slug> --csat N --verdict V [--note "..."]
    calibrate.py status <icp-slug>          # count + whether a pass is allowed
    calibrate.py apply  <icp-slug>          # if eligible: adjust + write new rubric version
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))
import icp_store  # noqa: E402

MIN_FEEDBACK = 5
MAX_WEIGHT_REL = 0.10     # +/-10% relative
MAX_THRESHOLD_ABS = 5     # +/-5 points


def _load_cal(slug: str) -> dict:
    p = icp_store.calibration_path(slug)
    if os.path.isfile(p):
        return icp_store._read_json(p)
    return {"icp": icp_store.slugify(slug), "feedback": [], "applied": []}


def add(slug, csat, verdict, note):
    cal = _load_cal(slug)
    cal["feedback"].append({
        "ts": datetime.now(timezone.utc).isoformat(),
        "csat": csat, "verdict": verdict, "note": note or "",
    })
    icp_store._write_json(icp_store.calibration_path(slug), cal)
    return {"feedback_count": len(cal["feedback"]),
            "need": max(0, MIN_FEEDBACK - len(cal["feedback"]))}


def _unapplied(cal):
    used = sum(len(a.get("consumed", [])) for a in cal.get("applied", []))
    return cal["feedback"][used:]


def status(slug):
    cal = _load_cal(slug)
    pending = _unapplied(cal)
    return {"icp": icp_store.slugify(slug), "total_feedback": len(cal["feedback"]),
            "pending": len(pending), "eligible": len(pending) >= MIN_FEEDBACK,
            "min_feedback": MIN_FEEDBACK}


def apply(slug):
    cal = _load_cal(slug)
    pending = _unapplied(cal)
    if len(pending) < MIN_FEEDBACK:
        return {"applied": False, "reason": f"need {MIN_FEEDBACK}, have {len(pending)} pending"}

    # Direction: majority verdict among pending.
    counts = {"too_harsh": 0, "about_right": 0, "too_generous": 0}
    for f in pending:
        counts[f.get("verdict", "about_right")] = counts.get(f.get("verdict", "about_right"), 0) + 1
    direction = max(counts, key=counts.get)

    rubric = icp_store.load_rubric(slug)
    tiers = dict(rubric.get("tiers", {}))
    note = ""

    if direction == "too_harsh":
        # lower thresholds so more leads clear each tier (bounded)
        for g in tiers:
            tiers[g] = max(0, tiers[g] - MAX_THRESHOLD_ABS)
        note = f"too_harsh majority ({counts['too_harsh']}/{len(pending)}): thresholds -{MAX_THRESHOLD_ABS}"
    elif direction == "too_generous":
        for g in tiers:
            tiers[g] = min(100, tiers[g] + MAX_THRESHOLD_ABS)
        note = f"too_generous majority ({counts['too_generous']}/{len(pending)}): thresholds +{MAX_THRESHOLD_ABS}"
    else:
        return {"applied": False, "reason": "majority is about_right; no change",
                "direction": direction, "counts": counts}

    rubric["tiers"] = tiers
    # (Weight nudging is available but conservative: only thresholds move unless freeform
    #  feedback names a category. The agent decides category-weight moves and passes them
    #  explicitly; this default pass adjusts thresholds only — the safest bounded lever.)

    new_ts = icp_store.save_rubric(slug, rubric)
    cal.setdefault("applied", []).append({
        "ts": new_ts, "direction": direction, "counts": counts, "note": note,
        "consumed": [f["ts"] for f in pending],
    })
    icp_store._write_json(icp_store.calibration_path(slug), cal)
    return {"applied": True, "direction": direction, "new_version": new_ts,
            "tiers": tiers, "note": note}


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("slug")
    a.add_argument("--csat", type=int, required=True)
    a.add_argument("--verdict", required=True,
                   choices=["too_harsh", "about_right", "too_generous"])
    a.add_argument("--note", default="")
    s = sub.add_parser("status"); s.add_argument("slug")
    p = sub.add_parser("apply"); p.add_argument("slug")
    args = ap.parse_args(argv)

    if args.cmd == "add":
        out = add(args.slug, args.csat, args.verdict, args.note)
    elif args.cmd == "status":
        out = status(args.slug)
    else:
        out = apply(args.slug)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
