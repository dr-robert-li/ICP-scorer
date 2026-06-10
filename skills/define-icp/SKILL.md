---
name: define-icp
description: >-
  Define, build, or select the Ideal Customer Profile (ICP) used to score leads. Use BEFORE
  scoring any leads, or whenever the user wants to create a new ICP, edit an existing one, build
  a "lookalike" ICP from example customers, or switch which ICP is active. Elicits the ICP via
  guided Q&A (SLG/SQL or PLG/PQL motion) or infers it from example accounts, then produces a
  versioned scoring rubric (weighted categories, anti-ICP signals, grade tiers) that score-leads
  applies verbatim. Trigger on "define an ICP", "set up my ideal customer profile", "build a
  lookalike from these customers", "pick which ICP to score against".
---

# define-icp

Produce a **versioned rubric** — the spine the `score-leads` skill applies verbatim. One ICP
must be locked before any scoring happens. The rubric, not a re-derivation at scoring time, is
what makes scores reproducible.

State lives in `~/.icp-scorer/` via `${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py`. Use
`/opt/homebrew/bin/python3` for all scripts.

## When to run

- No ICP exists yet, or the user names a new segment to target.
- User wants to edit weights/criteria/anti-ICP, or build a lookalike from examples.
- User wants to choose among existing ICPs before scoring.

## Step 0 — select or create

List existing ICPs:

```bash
/opt/homebrew/bin/python3 "${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py" list-icps
```

- If the user wants an existing one and no edits → confirm it is the active ICP, stop. `score-leads`
  will load it by slug.
- Otherwise create/edit below. **Lock exactly one ICP before scoring** (R-Q1).

## Step 1 — motion

Infer the motion from how the user talks about leads, then **confirm and allow override** (R-Q28):

- **SLG / SQL** — selling to accounts; reps work a list; "sales-qualified". See `references/slg.md`.
- **PLG / PQL** — self-serve signups; usage signals; individuals roll up to accounts. See
  `references/plg.md`.

## Step 2 — two build paths

### Path A — guided elicitation
Walk the dimension menu for the chosen motion (`references/slg.md` or `references/plg.md`). Ask in
small digestible batches, not a wall of questions. Cover firmographics, technographics, buying
signals, anti-signals, and (PLG) usage/activation signals.

### Path B — lookalike from examples (R-Q5)
Ask for example customers (min 1; **advise 3–5** for a stable pattern). Optionally ask for
closed-lost / bad-fit **negatives**. Research each example (via `score-leads` enrichment tools or
web search), extract shared attributes, and **surface contradictions** between examples explicitly —
let the user resolve them, or propose a resolution and have them confirm. Negatives become anti-ICP
signals.

## Step 3 — propose the rubric, user confirms

Build the rubric per `references/rubric-schema.md`. **You propose** categories, weights, roles,
per-category 0–100 criteria, anti-ICP signals, and grade tiers; the user confirms **per-item or
accept-all** (R-Q3/Q4). Weights of `weighted`-role categories should sum to ~1.0.

Anti-ICP signals are either:
- `hard_gate` → excludes the lead (aggregate 0, grade F). E.g. `is_competitor`.
- `soft_penalty` → subtracts N points. E.g. `sub_10_employees` penalty 15.

## Step 4 — save (versioned)

Write the confirmed rubric. Every save also timestamps a version under `versions/` (R-Q2):

```bash
echo '<rubric json>' | /opt/homebrew/bin/python3 \
  "${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py" save-rubric "<icp-slug>" -
```

Confirm the saved slug + version back to the user, and tell them they can now run `score-leads`.

## Guardrails

- Do not start scoring from here — that is the `score-leads` skill (`skill: "score-leads"`).
- Never invent example-customer facts; if research is thin, say so and lower the affected criteria.
- Keep the rubric human-readable: criteria are the instructions a scorer follows, so write them
  as concrete, checkable conditions.

## References

- `references/slg.md` — SLG/SQL dimension menu
- `references/plg.md` — PLG/PQL dimension menu + usage signals
- `references/rubric-schema.md` — exact rubric JSON schema + a worked example
