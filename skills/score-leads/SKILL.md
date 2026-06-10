---
name: score-leads
description: >-
  Enrich and score a list of leads against a locked ICP, producing a stack-ranked, fully
  explainable output: a scored CSV, a score distribution chart, per-lead citations and rationale,
  and a dropped-rows report. Use when the user wants to score / rank / qualify / prioritize a list
  of leads, accounts, signups, or companies against their ICP — for SLG (SQL) or PLG (PQL) motions.
  Handles secure API-key storage for enrichment providers, discloses token cost before any fan-out
  and gates on user confirmation, resumes crash-safely, and can optionally push scored leads into a
  connected CRM. Trigger on "score these leads", "rank this list against my ICP", "which of these
  accounts are SQLs", "qualify these signups". Requires an ICP first (see define-icp).
---

# score-leads

Pipeline: **parse → disclose-cost+gate → enrich → resolve (optional) → score → build outputs →
(optional) CRM ingest**. Each stage is checkpointed to `~/.icp-scorer/runs/<ts>-<icp>/` so a
crash or re-run resumes without re-spending. All scripts use `/opt/homebrew/bin/python3` and live
in `${CLAUDE_PLUGIN_ROOT}/skills/score-leads/scripts/`. Shared state via `shared/icp_store.py`.

> **Set `S="${CLAUDE_PLUGIN_ROOT}/skills/score-leads/scripts"` and
> `PY=/opt/homebrew/bin/python3` for brevity below.**

## Step 0 — confirm the active ICP

A rubric must exist. `PY "${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py" list-icps`. If none, or the
user hasn't picked one, hand off to `skill: "define-icp"` first. Note the `<icp-slug>`.

Create the run dir:
```bash
RUN=$($PY "${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py" new-run "<icp-slug>")
```

## Step 1 — parse (auto-detect rows)

```bash
$PY "$S/parse.py" --in <user-leads-file> --run "$RUN"
```
Auto-detects email/URL/company/LinkedIn per row; malformed rows → `dropped_rows.csv`. **Disclose
the dropped count at the end of the whole run** (R-Q15), not mid-flow.

## Step 2 — disclose cost + gate (BEFORE any spend) — R-Q12/Q29

Enrichment fans out one research call per lead → token-intensive. **No hard cap, but always gate:**

1. Compute `N` = parsed leads. Estimate per-lead cost (provider call ≈ a few K tokens; agent
   web-search ≈ more). Show `N × per-lead ≈ total`.
2. Offer three choices: **confirm all / sample first N / refuse**.
3. First fan-out in a session = **explicit opt-in**; later fan-outs in the same session may proceed
   ad-hoc once the user has opted in.

Do not skip this even for small lists — state the estimate and get a yes.

## Step 3 — enrich

Two paths (security-driven — see `references/fanout.md`):

### With a provider key → `enrich.py` (concurrency stays inside the script)
First, check/establish the key WITHOUT ever reading its value (see `references/security.md`):
```bash
$PY "$S/secrets.py" status
```
If absent, disclose the storage mechanism and offer the **manual-safer alternative** (user writes
the file or exports the env var themselves), then if they opt in:
```bash
$PY "$S/secrets.py" set OPENROUTER_API_KEY    # value piped from the user via STDIN, never echoed
```
Then enrich (key is loaded internally; only results hit disk):
```bash
$PY "$S/enrich.py" --run "$RUN" --leads "$RUN/leads.json" --workers 6
```
Retries ×3 with backoff, then skip-report-continue. Re-runs skip already-enriched leads.

### Without a key → agent fan-out (only agents have web search)
A script cannot call Claude web search. Fan out research across agents instead — first run uses the
**Workflow** tool (deterministic, gated); ad-hoc **Agent** calls after. Each agent writes
`runs/.../enrich/<stable_id>.json` in the same shape `enrich.py` produces
(`{stable_id,name,company,domain,answer,citations,enrichment_status}`). See `references/fanout.md`
for the exact contract and prompt. **PLG** also reads the connected CRM via the shared discovery
util; no CRM → disclose and degrade to search-only (R-Q17/Q18).

Conflicting sources → resolve adversarially to the most-recent/authoritative and record which
source won in citations (R-Q10).

## Step 4 — resolve / dedup (optional) — R-Q14

Offer identity resolution. If **declined**, the output keeps a `dupe_id` first column (same hash for
dupes of one account). If **accepted**, run `resolve.py` and build with `--resolved` (drops the
column). See `references/resolve.md`.

## Step 5 — score (applies the STORED rubric)

Scoring splits into per-category **judgment** (intelligent) + **aggregation** (pure-python, always
done by `score.py` — weighted sum, hard gates, soft penalties, grade, confidence → identical math
every run). Branch the judgment half by key presence, mirroring Step 3:

**No key (default) — agent judges, script aggregates.** For each enriched lead, read
`enrich/<id>.json` + the stored rubric, judge each rubric category against its `criteria`, and write
`judgments/<stable_id>.json` (schema in `references/judgments.md`). Then:
```bash
$PY "$S/score.py" --run "$RUN" --icp "<icp-slug>"          # judgments mode — no key, no litellm
```

**With key — script calls the LLM itself:**
```bash
$PY "$S/score.py" --run "$RUN" --icp "<icp-slug>" --live   # needs OPENROUTER_API_KEY + litellm
```

Either way: never re-derive the rubric. Checkpoint-skip makes re-runs reproduce exact scores; a lead
missing its judgment file errors clearly (exit 4). PLG: individuals roll up to account; SLG: rank at
the provided entity level, roll up only if asked (R-Q19/Q6 — `references/plg.md`).

## Step 6 — build outputs (pure python, derived)

```bash
$PY "$S/build_outputs.py" --run "$RUN" --icp "<icp-slug>" --out <user-chosen-dir> --sidecars
$PY "$S/histogram.py"     --run "$RUN" --out <user-chosen-dir>   # PNG + inline ASCII
```
Bundle: `leads_scored.csv` (dynamic category columns), `citations.json`, `scoring_taxonomy.md`,
`data_decisions.json`, `distribution.png` (+ **ASCII histogram printed inline** since the terminal
can't render PNG), `dropped_rows.csv`. Mirror to the user's chosen dir. See `references/output.md`.

Present: top-ranked leads, the ASCII distribution, dropped count, and where files were written.

## Step 7 — CRM ingest (optional)

If the user wants scored leads pushed to a connected CRM, use the shared discovery util to find the
CRM write tools, upsert by domain/stable ID, then write `crm_ingest_report.md`. Dry-run first;
confirm before writing. See `references/crm-ingest.md`.

## Security (hard requirement — `references/security.md`)

Provider keys live **only** in `~/.icp-scorer/secrets.env` (chmod 600). No agent and no Claude turn
ever reads a key value — `secrets.py` loads it into the enrichment subprocess; `enrich.py` calls the
provider and returns only results. Never echo, never write a key to memory/transcript. Deletable on
request (`secrets.py delete <KEY>`). PII: disclaimer gate only. No key → Claude web-search fallback.

## References
`references/fanout.md`, `references/judgments.md`, `references/security.md`, `references/slg.md`,
`references/plg.md`, `references/output.md`, `references/resolve.md`, `references/crm-discovery.md`,
`references/crm-ingest.md`.
