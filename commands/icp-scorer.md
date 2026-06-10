---
description: Define an ICP and score a lead list end-to-end (SLG/PLG)
argument-hint: [lead-file-or-description]
---

Kick off the full ICP-scorer flow. The user invoked `/icp-scorer` with arguments: `$ARGUMENTS`.

Drive these three skills in order. Each is a separate skill — invoke it, follow its SKILL.md, then
continue. Do not re-implement their logic here; this command is the orchestrator/front door.

## 1. Lock an ICP — `skill: "define-icp"`
List existing ICPs (`${CLAUDE_PLUGIN_ROOT}/shared/icp_store.py list-icps`).
- If one exists and the user is happy with it → confirm it as active, skip to step 2.
- Otherwise run **define-icp** to elicit (Q&A) or lookalike-build a versioned rubric. Confirm the
  motion (SLG/SQL vs PLG/PQL) and lock exactly one ICP before any scoring.

## 2. Score the leads — `skill: "score-leads"`
If `$ARGUMENTS` names a lead file (CSV / list of companies, emails, domains, LinkedIn URLs), use it;
otherwise ask the user for the list. Then run **score-leads**:
parse → **disclose token cost + gate (get explicit confirmation before any spend)** → enrich
(with stored provider key, else Claude web-search agent fan-out) → optional dedup → score with the
stored rubric → build the output bundle (CSV, distribution chart + inline ASCII, citations,
rationale, dropped rows). Present the stack-ranked top leads, the distribution, and where files
were written. Offer the optional CRM-ingest stage only if the user asks.

## 3. Offer calibration — `skill: "calibrate-scoring"`
After showing results, ask the user how the scoring felt (CSAT + too harsh / about right / too
generous). Log it via **calibrate-scoring**. If ≥5 feedback entries have accumulated for this ICP,
apply the bounded adjustment (new rubric version) and tell them the next run will use it.

## Guardrails
- One ICP locked before scoring; never score against an unconfirmed rubric.
- Never echo a provider API key. Keys live only in `~/.icp-scorer/secrets.env` (chmod 600).
- Always gate on cost before enrichment fan-out — no silent spend.
- Use `/opt/homebrew/bin/python3` for all scripts; reference scripts via `${CLAUDE_PLUGIN_ROOT}`.
