#!/usr/bin/env python3
"""
enrich.py — WITH-KEY enrichment fan-out. Security-driven (see references/fanout.md).

When a provider key exists, concurrency lives HERE (ThreadPool) so the key never
leaves the process: secrets.py loads it into os.environ, the provider SDK reads it,
and only results hit disk (runs/.../enrich/<stable_id>.json). Resumable + retryable
for free. Without a key, the AGENT fan-out path is used instead (a script cannot call
Claude web search) — this script is not invoked in that case.

Each lead is enriched independently and checkpointed:
  - skip if enrich/<stable_id>.json already exists (crash-safe resume)
  - retry x3 with backoff, then skip-report-continue (status: failed)

Modes:
  - live  : OPENROUTER_API_KEY present -> Perplexity sonar via litellm
  - mock  : ICP_SCORER_MOCK_ENRICH=1 or --mock -> deterministic canned enrichment
            (offline spine testing; no spend, perfectly reproducible)

Usage:
    enrich.py --run <run_dir> --leads <leads.json> [--workers 6] [--mock]

leads.json: array of {stable_id, name, company, domain, url, email, ...}
Writes one enrich/<stable_id>.json per lead and prints a JSON summary.
"""

import os
import sys
import json
import time
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

# Make shared/ + sibling secrets importable regardless of cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))

import secrets as secrets_mod  # noqa: E402  (sibling script)
import icp_store  # noqa: E402


ENRICH_MODEL = os.environ.get("ICP_SCORER_ENRICH_MODEL", "openrouter/perplexity/sonar-pro")


def _query_for(lead: dict) -> str:
    who = lead.get("company") or lead.get("name") or lead.get("domain") or "the company"
    dom = lead.get("domain") or lead.get("url") or lead.get("website") or ""
    return (
        f"Give a concise factual firmographic profile of {who} ({dom}). Include: "
        "industry/sub-vertical, estimated employee count, estimated revenue, HQ location, "
        "funding stage, primary product, target customer, and any signal that they are or "
        "are not an enterprise. Cite sources."
    )


def _mock_enrich(lead: dict) -> dict:
    """Deterministic canned enrichment for offline testing — no network, no key."""
    who = lead.get("company") or lead.get("name") or "Unknown"
    sid = lead.get("stable_id", "")
    # Pseudo-vary by a stable hash of the id so different leads differ but reproducibly.
    seed = int(sid[:6] or "0", 16) if sid else 0
    employees = [12, 85, 450, 2200, 14000][seed % 5]
    stage = ["seed", "series-b", "series-d", "public", "bootstrapped"][seed % 5]
    return {
        "answer": (
            f"{who} is a company in the financial technology sector. Estimated "
            f"{employees} employees. Funding stage: {stage}. HQ: United States. "
            f"Primary product: B2B SaaS platform. Target customer: mid-market and "
            f"enterprise finance teams."
        ),
        "citations": [f"mock://profile/{icp_store.slugify(who)}"],
        "structured": {"employees": employees, "stage": stage, "industry": "fintech"},
    }


def _live_enrich(lead: dict) -> dict:
    from litellm import completion
    resp = completion(
        model=ENRICH_MODEL,
        messages=[{"role": "user", "content": _query_for(lead)}],
        max_tokens=1200,
        temperature=0.1,
    )
    msg = resp.choices[0].message
    out = {"answer": msg.content, "citations": [], "structured": {}}
    if hasattr(msg, "citations") and msg.citations:
        out["citations"] = list(msg.citations)
    return out


def enrich_one(run_dir: str, lead: dict, mock: bool, retries: int = 3) -> dict:
    sid = lead["stable_id"]
    out_path = icp_store.enrich_path(run_dir, sid)
    if os.path.isfile(out_path):  # checkpoint-skip
        return {"stable_id": sid, "status": "skipped"}

    last_err = None
    for attempt in range(retries):
        try:
            data = _mock_enrich(lead) if mock else _live_enrich(lead)
            record = {"stable_id": sid, "name": lead.get("name"),
                      "company": lead.get("company"), "domain": lead.get("domain"),
                      "enrichment_status": "ok", **data}
            icp_store._write_json(out_path, record)
            return {"stable_id": sid, "status": "ok"}
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
            time.sleep(1.5 * (2 ** attempt))  # backoff

    # skip-report-continue
    record = {"stable_id": sid, "name": lead.get("name"), "company": lead.get("company"),
              "domain": lead.get("domain"), "enrichment_status": "failed",
              "answer": "", "citations": [], "error": last_err}
    icp_store._write_json(out_path, record)
    return {"stable_id": sid, "status": "failed", "error": last_err}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--leads", required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--mock", action="store_true")
    args = ap.parse_args(argv)

    mock = args.mock or os.environ.get("ICP_SCORER_MOCK_ENRICH") == "1"
    if not mock:
        try:
            import litellm  # noqa: F401  fail fast with guidance, not 3x retries
        except ImportError:
            print(json.dumps({"error": "litellm not installed for the live path. Run: "
                              "/opt/homebrew/bin/python3 -m pip install litellm  "
                              "(or use --mock / the no-key agent fan-out path)"}),
                  file=sys.stderr)
            return 3
        loaded = secrets_mod.load_into_env()  # names only; never prints values
        if not os.environ.get("OPENROUTER_API_KEY"):
            print(json.dumps({"error": "no OPENROUTER_API_KEY; use --mock or the "
                              "no-key agent fan-out path", "loaded": loaded}),
                  file=sys.stderr)
            return 2

    with open(args.leads) as fh:
        leads = json.load(fh)

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(enrich_one, args.run, ld, mock): ld for ld in leads}
        for fut in as_completed(futs):
            results.append(fut.result())

    summary = {"mode": "mock" if mock else "live", "total": len(leads),
               "ok": sum(r["status"] == "ok" for r in results),
               "skipped": sum(r["status"] == "skipped" for r in results),
               "failed": sum(r["status"] == "failed" for r in results)}
    print(json.dumps({"summary": summary, "results": results}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
