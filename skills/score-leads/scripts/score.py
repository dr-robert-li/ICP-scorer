#!/usr/bin/env python3
"""
score.py — apply the STORED rubric to enriched leads -> per-lead structured JSON.

Division of labor (explainability by construction):
  - PER-CATEGORY JUDGMENT (0-100 + rationale + data_completeness) comes from ONE of three
    sources (below). AGGREGATION (weighted sum, hard gates, soft penalties, grade,
    confidence) is ALWAYS the same pure-python `aggregate_lead` -> identical math, fully
    traceable to the rubric, reachable on every path including the no-key default.

Sources:
  - judgments : DEFAULT, NO-KEY path. Read agent-written judgments/<id>.json. The agent
                did the per-category scoring (its own web-search enrichment + structured
                output); this script only aggregates. No LLM / key / litellm required.
  - live      : --live + OPENROUTER_API_KEY -> this script calls an LLM (litellm) itself.
  - mock      : --mock / ICP_SCORER_MOCK_ENRICH=1 -> deterministic heuristic (offline test).
                Mock leads are stamped scoring_source="mock" so fabricated scores can never
                be mistaken for real ones.

Judgment file schema (agent writes one per lead before this runs, see references/judgments.md):
  {"categories": {"<cat_key>": {"score": 0-100, "rationale": "...",
                                "data_completeness": "high|medium|low",
                                "citations": ["url", ...]}},
   "anti_icp_hits": [{"signal": "...", "type": "hard_gate|soft_penalty", "penalty": 0}]}

score-leads NEVER re-derives the rubric; it applies the version saved by define-icp.
Per-lead JSON is checkpointed (skip if present) so re-runs reproduce and crashes resume.

Usage:
    score.py --run <run_dir> --icp <icp-slug>          # judgments mode (default, no key)
    score.py --run <run_dir> --icp <icp-slug> --live    # script calls the LLM
    score.py --run <run_dir> --icp <icp-slug> --mock    # offline heuristic
    score.py --run <run_dir> --rubric <rubric.json>     # explicit rubric file
"""

import os
import sys
import json
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))
import icp_store  # noqa: E402

SCORE_MODEL = os.environ.get("ICP_SCORER_SCORE_MODEL", "openrouter/anthropic/claude-sonnet-4-6")


# --------------------------------------------------------------------------- #
# Aggregation — pure python, deterministic. The spine of explainability.
# --------------------------------------------------------------------------- #

def grade_for(aggregate: float, tiers: dict) -> str:
    # tiers: {"A":90,"B":80,...}; pick highest tier whose threshold is met.
    for g, thr in sorted(tiers.items(), key=lambda kv: kv[1], reverse=True):
        if aggregate >= thr:
            return g
    return min(tiers, key=lambda g: tiers[g]) if tiers else "F"


def aggregate_lead(cat_results: dict, rubric: dict, anti_hits: list) -> dict:
    """cat_results: {key: {"score":int,"rationale":str,"citations":[],"data_completeness":str}}"""
    cats = {c["key"]: c for c in rubric.get("categories", [])}
    weighted_sum, total_weight = 0.0, 0.0
    for key, cfg in cats.items():
        r = cat_results.get(key, {"score": 0, "data_completeness": "none"})
        role = cfg.get("role", "weighted")
        w = float(cfg.get("weight", 0))
        if role == "weighted":
            weighted_sum += r.get("score", 0) * w
            total_weight += w
    base = (weighted_sum / total_weight) if total_weight else 0.0

    # Anti-ICP: hard gates exclude (aggregate 0, grade F); soft penalties subtract.
    excluded = False
    penalty = 0
    for hit in anti_hits:
        if hit.get("type") == "hard_gate":
            excluded = True
        elif hit.get("type") == "soft_penalty":
            penalty += int(hit.get("penalty", 0))

    aggregate = 0.0 if excluded else max(0.0, base - penalty)

    # Confidence = mean data completeness across weighted categories (high/med/low->100/60/25).
    comp_map = {"high": 100, "medium": 60, "med": 60, "low": 25, "none": 0}
    comps = [comp_map.get(cat_results.get(k, {}).get("data_completeness", "none"), 0)
             for k in cats]
    confidence = round(sum(comps) / len(comps)) if comps else 0

    tiers = rubric.get("tiers", {"A": 90, "B": 80, "C": 70, "D": 60, "F": 0})
    grade = "F" if excluded else grade_for(aggregate, tiers)
    return {"aggregate": round(aggregate, 1), "grade": grade,
            "confidence": confidence, "excluded": excluded, "penalty": penalty}


# --------------------------------------------------------------------------- #
# Per-category judgment
# --------------------------------------------------------------------------- #

def _mock_categories(enrich: dict, rubric: dict) -> tuple:
    """Deterministic heuristic scorer for offline spine testing."""
    st = enrich.get("structured", {}) or {}
    emp = st.get("employees", 0)
    stage = st.get("stage", "")
    # crude firmographic fit: bigger + later-stage -> higher
    fit = min(100, 30 + (emp // 30) + (40 if stage in ("series-d", "public") else 0))
    cat_results = {}
    for c in rubric.get("categories", []):
        cat_results[c["key"]] = {
            "score": int(max(0, min(100, fit))),
            "rationale": f"Heuristic on enrichment: ~{emp} employees, stage {stage}.",
            "citations": enrich.get("citations", []),
            "data_completeness": "high" if st else "low",
        }
    # anti-ICP: flag sub-10-employees style soft penalties if present in rubric
    anti_hits = []
    for a in rubric.get("anti_icp", []):
        if a.get("signal") == "sub_10_employees" and emp and emp < 10:
            anti_hits.append(a)
    return cat_results, anti_hits


def _live_categories(enrich: dict, rubric: dict) -> tuple:
    from litellm import completion
    cats = rubric.get("categories", [])
    schema_hint = {c["key"]: {"score": "0-100 int", "rationale": "str",
                              "data_completeness": "high|medium|low"} for c in cats}
    prompt = (
        "You are scoring a lead against a fixed ICP rubric. Apply the criteria EXACTLY; "
        "do not invent categories. Return ONLY JSON.\n\n"
        f"RUBRIC CATEGORIES:\n{json.dumps(cats, indent=2)}\n\n"
        f"ANTI-ICP SIGNALS:\n{json.dumps(rubric.get('anti_icp', []), indent=2)}\n\n"
        f"LEAD ENRICHMENT:\n{enrich.get('answer','')}\n\n"
        "Output JSON shape:\n"
        '{"categories": ' + json.dumps(schema_hint) +
        ', "anti_icp_hits": [{"signal":"...","type":"hard_gate|soft_penalty","penalty":0}]}'
    )
    resp = completion(model=SCORE_MODEL,
                      messages=[{"role": "user", "content": prompt}],
                      max_tokens=2000, temperature=0,
                      response_format={"type": "json_object"})
    data = json.loads(resp.choices[0].message.content)
    cat_results = data.get("categories", {})
    for k, v in cat_results.items():
        v.setdefault("citations", enrich.get("citations", []))
    return cat_results, data.get("anti_icp_hits", [])


def _judgment_categories(run_dir: str, enrich: dict, rubric: dict) -> tuple:
    """NO-KEY default: read the agent-written per-category judgment for this lead."""
    jp = icp_store.judgment_path(run_dir, enrich["stable_id"])
    if not os.path.isfile(jp):
        raise FileNotFoundError(
            f"no judgment for {enrich.get('name') or enrich['stable_id']} at {jp}. "
            "In the no-key path the agent must write judgments/<id>.json before scoring "
            "(see references/judgments.md), or pass --live / --mock."
        )
    data = icp_store._read_json(jp)
    cat_results = data.get("categories", {})
    for k, v in cat_results.items():
        v.setdefault("citations", enrich.get("citations", []))
        v.setdefault("data_completeness", "medium")
    return cat_results, data.get("anti_icp_hits", [])


# --------------------------------------------------------------------------- #

def score_run(run_dir: str, rubric: dict, source: str) -> dict:
    """source in {'judgments','live','mock'}. Aggregation identical on all three."""
    edir = os.path.join(run_dir, "enrich")
    skipped, scored = 0, 0
    for fn in sorted(os.listdir(edir)):
        if not fn.endswith(".json"):
            continue
        enrich = icp_store._read_json(os.path.join(edir, fn))
        sid = enrich["stable_id"]
        if icp_store.lead_exists(run_dir, sid):  # checkpoint-skip -> reproducibility
            skipped += 1
            continue
        if enrich.get("enrichment_status") == "failed":
            cat_results, anti_hits = ({c["key"]: {"score": 0, "rationale": "enrichment failed",
                                       "citations": [], "data_completeness": "none"}
                                       for c in rubric.get("categories", [])}, [])
        elif source == "mock":
            cat_results, anti_hits = _mock_categories(enrich, rubric)
        elif source == "live":
            cat_results, anti_hits = _live_categories(enrich, rubric)
        else:  # judgments (default, no key)
            cat_results, anti_hits = _judgment_categories(run_dir, enrich, rubric)
        # attach weight/role from rubric for the per-lead record
        cfg_by_key = {c["key"]: c for c in rubric.get("categories", [])}
        for k, v in cat_results.items():
            v["weight"] = cfg_by_key.get(k, {}).get("weight")
            v["role"] = cfg_by_key.get(k, {}).get("role", "weighted")
        agg = aggregate_lead(cat_results, rubric, anti_hits)
        lead = {
            "stable_id": sid, "name": enrich.get("name"), "company": enrich.get("company"),
            "domain": enrich.get("domain"),
            "dupe_id": icp_store.dupe_id(enrich),
            "categories": cat_results, "anti_icp_hits": anti_hits,
            "confidence": agg["confidence"], "aggregate": agg["aggregate"],
            "grade": agg["grade"], "enrichment_status": enrich.get("enrichment_status", "ok"),
            "scoring_source": source,
        }
        icp_store.save_lead(run_dir, lead)
        scored += 1
    return {"source": source, "scored": scored, "skipped": skipped,
            "total_leads": len(icp_store.load_all_leads(run_dir))}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--icp")
    ap.add_argument("--rubric")
    ap.add_argument("--live", action="store_true", help="script calls the LLM (needs key+litellm)")
    ap.add_argument("--mock", action="store_true", help="offline deterministic heuristic")
    args = ap.parse_args(argv)

    if args.rubric:
        rubric = icp_store._read_json(args.rubric)
    elif args.icp:
        rubric = icp_store.load_rubric(args.icp)
    else:
        print("error: pass --icp <slug> or --rubric <file>", file=sys.stderr)
        return 2

    # Source selection: mock > live > judgments(default, no-key).
    if args.mock or os.environ.get("ICP_SCORER_MOCK_ENRICH") == "1":
        source = "mock"
    elif args.live:
        source = "live"
        try:
            import litellm  # noqa: F401
        except ImportError:
            print(json.dumps({"error": "litellm not installed for --live. Run: "
                              "/opt/homebrew/bin/python3 -m pip install litellm  (or drop --live "
                              "to use the no-key judgments path, or use --mock)"}), file=sys.stderr)
            return 3
    else:
        source = "judgments"  # default: no key, no litellm; agent wrote judgments/<id>.json

    try:
        summary = score_run(args.run, rubric, source)
    except FileNotFoundError as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 4
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
