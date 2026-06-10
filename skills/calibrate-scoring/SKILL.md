---
name: calibrate-scoring
description: >-
  Capture feedback on a scoring run and, once enough has accumulated, make a bounded adjustment to
  the ICP rubric (weights and grade thresholds) — then save it as a new rubric version. Use when the
  user reacts to scored leads with "this scoring is too harsh / too generous", "these grades feel
  off", "the scores don't match my gut", or wants to record satisfaction and improve future runs.
  Adjustments are deliberately small and gated (needs at least 5 feedback entries per ICP, capped at
  10 percent weight and 5-point threshold change per pass) so the rubric self-improves without
  drifting. Trigger on "calibrate
  the scoring", "this run was too strict", "give feedback on these scores".
---

# calibrate-scoring

Closes the loop: feedback → bounded adjustment → new rubric version. Bounds live in
`scripts/calibrate.py` so the rubric can self-improve but never run away. State in
`~/.icp-scorer/calibration/<icp-slug>.json`. Use `/opt/homebrew/bin/python3`.

> `PY=/opt/homebrew/bin/python3`; `C="${CLAUDE_PLUGIN_ROOT}/skills/calibrate-scoring/scripts"`

## Step 1 — capture feedback (digestible)

Ask three short things (R-Q22/R5), not a survey:
1. **CSAT 1–5** — how useful was this scored list?
2. **Verdict** — was scoring `too_harsh`, `about_right`, or `too_generous`?
3. **Optional freeform** — anything specific (e.g. "fintech weighted too low").

Record it:
```bash
$PY "$C/calibrate.py" add "<icp-slug>" --csat <1-5> --verdict <too_harsh|about_right|too_generous> --note "<freeform>"
```

## Step 2 — check eligibility

```bash
$PY "$C/calibrate.py" status "<icp-slug>"
```
Cold start / fewer than 5 pending entries → tell the user feedback is logged and changes apply once
**5** entries accumulate (R-Q24). Do not adjust early.

## Step 3 — apply a bounded pass (per-ICP)

When eligible:
```bash
$PY "$C/calibrate.py" apply "<icp-slug>"
```
This moves grade thresholds within ±5 points in the direction of the majority verdict and writes a
**new rubric version** (old versions retained). It is **per-ICP by default**. If the user wants the
change applied **globally** across all ICPs, you must **ask first** (R-Q23), then repeat `apply` per
ICP.

Freeform feedback naming a category (e.g. "fintech weighted too low") is the one case to nudge a
**weight**: propose a ≤±10% relative change to that category, confirm with the user, then re-save the
rubric via `define-icp`'s save path (`shared/icp_store.py save-rubric`) with weights renormalized to
sum 1.0. The default `apply` pass touches thresholds only — the safest lever.

## Step 4 — report

Tell the user what moved (direction, new thresholds, new version timestamp) and that the next
`score-leads` run will use it. Re-scoring an existing run requires a fresh run (rubric version is
pinned per run for reproducibility).

## References
`references/calibration.md` — bounds rationale, the feedback schema, and the cold-start policy.
