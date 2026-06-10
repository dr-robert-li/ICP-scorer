# Calibration bounds & policy

Calibration is a **bounded** feedback loop. The bounds live in `scripts/calibrate.py` so the rubric
can self-improve but never drift. Every applied pass writes a **new rubric version** (old versions
retained); runs pin the rubric version they used, so calibration never silently re-scores past runs.

## Feedback schema (`~/.icp-scorer/calibration/<icp-slug>.json`)
```json
{
  "icp": "enterprise-fintech",
  "feedback": [
    {"ts": "2026-06-10T...", "csat": 4, "verdict": "too_harsh", "note": "fintech weighted too low"}
  ],
  "applied": [
    {"ts": "2026-06-11T...", "direction": "too_harsh", "counts": {...},
     "note": "thresholds -5", "consumed": ["<feedback ts>", "..."]}
  ]
}
```
`verdict` ∈ `too_harsh | about_right | too_generous`. CSAT is 1–5.

## Bounds (hard)
- **Gate**: ≥ **5** *pending* (unconsumed) feedback entries for the ICP before any pass applies.
- **Thresholds**: max **±5 points** per pass, in the direction of the majority verdict.
- **Weights**: max **±10% relative** per pass, and only when freeform feedback names a category;
  the agent proposes, the user confirms, weights renormalize to sum 1.0.
- **Scope**: per-ICP by default. Global application must be explicitly confirmed (R-Q23).

## Direction logic
Majority verdict among pending feedback:
- `too_harsh` → lower all tier thresholds by 5 (more leads clear each grade).
- `too_generous` → raise all tier thresholds by 5.
- `about_right` → no change.

## Cold start (R-Q24)
Fewer than 5 entries → no adjustment. Log the feedback, tell the user the rubric stays at defaults
until enough signal accumulates, and note this rather than silently doing nothing.
