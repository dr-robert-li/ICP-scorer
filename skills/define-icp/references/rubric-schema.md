# Rubric schema

The rubric is the single source of truth. `define-icp` writes it; `score-leads` applies it
**verbatim** (never re-derives). Saved at `~/.icp-scorer/icps/<slug>/rubric.json`, with every
save also timestamped under `versions/<ts>.json`.

```json
{
  "icp": "enterprise-fintech",
  "motion": "SLG",
  "version_ts": "2026-06-10T14-30-05Z",
  "categories": [
    {
      "key": "firmographics",
      "weight": 0.30,
      "role": "weighted",
      "criteria": "Score 0-100 on enterprise fit: >1000 employees = 90-100; 200-1000 = 70-89; 50-199 = 50-69; <50 = below 50. Regulated-industry posture adds confidence.",
      "tier_hint": "Employee count is the primary lever; revenue secondary."
    },
    {
      "key": "product_fit",
      "weight": 0.40,
      "role": "weighted",
      "criteria": "B2B SaaS selling to finance/treasury teams. Direct fit 80-100; adjacent 50-79; unrelated <40."
    },
    {
      "key": "buying_signals",
      "weight": 0.30,
      "role": "weighted",
      "criteria": "Recent funding, hiring in target function, public initiatives matching our value prop. Strong recent signal 80-100."
    }
  ],
  "anti_icp": [
    {"signal": "is_competitor",      "type": "hard_gate",    "action": "exclude"},
    {"signal": "sub_10_employees",   "type": "soft_penalty", "penalty": 15},
    {"signal": "non_target_geo",     "type": "soft_penalty", "penalty": 10}
  ],
  "aggregation": "weighted_sum_with_hard_gates",
  "tiers": {"A": 90, "B": 80, "C": 70, "D": 60, "F": 0}
}
```

## Field rules

- **categories[].key** — short snake_case; becomes a CSV column. Stable across versions.
- **categories[].weight** — float. `weighted`-role weights should sum to ~1.0.
- **categories[].role** — `weighted` (counts in the weighted sum). Reserved for future roles
  (e.g. informational-only categories that score but don't weight).
- **categories[].criteria** — the *instructions a scorer follows* to assign 0–100. Write concrete,
  checkable conditions with numeric anchors, not vibes. This is what makes scoring repeatable.
- **anti_icp[].type** — `hard_gate` (aggregate→0, grade F) or `soft_penalty` (subtract `penalty`).
- **tiers** — grade → minimum aggregate. Highest satisfied tier wins.

## Aggregation (done in pure python by `score.py`, not the LLM)

```
base       = sum(score_i * weight_i for weighted cats) / sum(weight_i)
if any hard_gate hit: aggregate = 0, grade = F
else: aggregate = max(0, base - sum(soft_penalties))
grade      = highest tier whose threshold <= aggregate
confidence = mean(data_completeness across categories)  [high=100, medium=60, low=25, none=0]
```

The LLM only supplies per-category `score`, `rationale`, `data_completeness`, and `anti_icp_hits`.
All arithmetic is deterministic → identical on every run.
