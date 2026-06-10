# Per-category judgments (the no-key scoring contract)

Scoring has two halves, deliberately split so the deterministic half is always reachable:

1. **Per-category judgment** — assign each rubric category a 0–100 score with a rationale.
   This is the *intelligent* half. It can come from the agent (no-key default), an LLM the
   script calls (`--live`), or the offline heuristic (`--mock`).
2. **Aggregation** — weighted sum, hard gates, soft penalties, grade, confidence. This is the
   *deterministic* half, always done by `score.py`'s pure-python `aggregate_lead`. Identical math
   on every path → explainable + reproducible.

In the **no-key default path** the agent does half 1 and `score.py` does half 2. The handoff is a
JSON file per lead the agent writes **before** running `score.py` (no `--live`/`--mock`):

```
runs/<ts>-<icp>/judgments/<stable_id>.json
```

## Schema

```json
{
  "categories": {
    "firmographics": {
      "score": 82,
      "rationale": "≈2,200 employees, regulated fintech — strong enterprise fit.",
      "data_completeness": "high",
      "citations": ["https://...", "https://..."]
    },
    "product_fit": { "score": 70, "rationale": "...", "data_completeness": "medium" }
  },
  "anti_icp_hits": [
    {"signal": "is_competitor", "type": "hard_gate"}
  ]
}
```

- One entry per rubric category `key` (read the rubric first; do not invent keys).
- `score` 0–100 int; apply the category's `criteria` from the rubric **exactly**.
- `data_completeness` high/medium/low — drives the confidence score. If enrichment was thin or a
  source was missing (e.g. no CRM for PLG usage signals), say `low`.
- `anti_icp_hits` — only signals that actually fired. `hard_gate` → the lead is excluded (grade F);
  `soft_penalty` must include the `penalty` value from the rubric.
- `citations` per category (or rely on the enrichment record's citations).

## How the agent produces these (no key)

For each lead, after enrichment (`enrich/<id>.json` written by agent web-search fan-out):
read the enrichment + the stored rubric, judge each category against its criteria, and write the
judgment file above. Then:

```bash
$PY "$S/score.py" --run "$RUN" --icp "<slug>"   # judgments mode: aggregates only, no key/LLM
```

`score.py` checkpoint-skips leads already in `leads/`, so writing judgments incrementally and
re-running is safe. A lead with no judgment file errors clearly (exit 4) naming the missing path —
write it, re-run.
