# Plan: `ICP-scorer` plugin — ICP-driven lead scoring (SLG/PLG)

## Context

User wants a reusable Claude Code **plugin** that: elicits/saves an ICP (or builds a lookalike from
examples), then enriches + scores a list of leads against that ICP — producing a stack-ranked,
fully-explainable list of SQLs (SLG motion) or PQLs (PLG motion), a distribution chart, a CSV, and a
self-improving feedback loop. Enrichment fan-out is token-intensive → must disclose + gate. API keys
must be stored so they are **never re-exposed**. Optional final stage pushes scored leads into a
connected CRM (HubSpot/Salesforce MCP) + writes a review.

Standalone plugin, built at: `/Users/robertli/Desktop/consulting/OIF-ai-in-gtm-pres/ICP-scorer/`.
Does **not** extend the existing `gtm-coach/` plugin (distinct domain).

Locked decisions: see the 30-item Q&A + 8 specifics (R1–R8) from the design session, refined by
advisor review. Key refinements baked in below.

---

## Architecture

Plugin dir (NOT a single `.skill` — a plugin = manifest + skills/):

```
ICP-scorer/
├── .claude-plugin/plugin.json        # name, version, description, author
├── README.md                         # short user-facing (allowed for a plugin root)
├── skills/
│   ├── define-icp/                   # elicit / lookalike / build versioned RUBRIC / select
│   │   ├── SKILL.md
│   │   └── references/{slg.md, plg.md, rubric-schema.md}
│   ├── score-leads/                  # parse→enrich→resolve→score→output→(optional CRM ingest)
│   │   ├── SKILL.md
│   │   ├── scripts/{enrich.py, resolve.py, build_outputs.py, histogram.py, secrets.py}
│   │   └── references/{slg.md, plg.md, crm-discovery.md, fanout.md, security.md}
│   └── calibrate-scoring/            # feedback → adjust weights+thresholds (bounded)
│       ├── SKILL.md
│       └── references/calibration.md
└── shared/                           # plugin-local helpers reused across skills
    └── icp_store.py                  # read/write ~/.icp-scorer/ ICPs, rubrics, calibration, runs
```

Note: skills can't formally share a dir at runtime, so cross-skill python lives in `shared/` and is
invoked by path via `${CLAUDE_PLUGIN_ROOT}` from each skill's scripts. SKILL.md → SKILL.md references
use `skill: "name"`.

---

## Data model (single source of truth)

All persistent state in **`~/.icp-scorer/`** (portable across projects; advisor fix — not `~/.gtm-coach`):

```
~/.icp-scorer/
├── secrets.env                 # chmod 600, gitignored-by-nature; KEYS ONLY, never read by an agent
├── icps/<icp-slug>/
│   ├── rubric.json             # CURRENT versioned rubric (see schema below)
│   └── versions/<ts>.json      # timestamped history (R-Q2)
├── calibration/<icp-slug>.json # feedback log + applied adjustments
└── runs/<ts>-<icp-slug>/       # per-run output bundle (also mirrored to user-chosen output dir)
```

**Rubric schema** (`rubric.json`) — the spine; built by `define-icp`, applied verbatim by `score-leads`:
```json
{
  "icp": "enterprise-fintech", "motion": "SLG", "version_ts": "2026-06-10T...",
  "categories": [
    {"key":"firmographics","weight":0.30,"role":"weighted",
     "criteria":"...how to score 0-100...","tier_hint":"..."}
  ],
  "anti_icp": [
    {"signal":"is_competitor","type":"hard_gate","action":"exclude"},
    {"signal":"sub_10_employees","type":"soft_penalty","penalty":15}
  ],
  "aggregation":"weighted_sum_with_hard_gates",
  "tiers":{"A":90,"B":80,"C":70,"D":60,"F":0}
}
```
AI proposes categories/weights/roles/anti-ICP, user confirms (R-Q4/Q7/Q3); stored + timestamped.
**`score-leads` never re-derives this** → reproducibility (resolves Q7↔Q11 tension).

**Per-lead structured result** (checkpointed to `runs/.../leads/<stable_id>.json`) — everything else is derived:
```json
{"stable_id":"...", "name":"...", "dupe_id":"...",
 "categories":{"firmographics":{"score":82,"weight":0.30,"role":"weighted",
   "rationale":"...","citations":["url",...],"data_completeness":"high"}},
 "anti_icp_hits":[...], "confidence":74, "aggregate":81, "grade":"B",
 "enrichment_status":"ok|partial|failed"}
```
Crash-safe resume = on re-run, skip any `stable_id` whose JSON already exists (NOT the Workflow
in-session cache — won't survive a crash/new session).

---

## Skill responsibilities

### `define-icp`
- Select existing ICP or create new; **lock one ICP before any scoring** (R-Q1).
- Two paths: (a) Q&A elicitation across the SLG/PLG dimension menus (`references/slg.md`,`plg.md`);
  (b) **lookalike** from user examples (min 1, advise 3–5; optional closed-lost negatives; surface
  contradictions → user-or-AI resolves) (R-Q5).
- Produce the **complete versioned rubric** (categories+weights+roles+criteria+anti-ICP+tiers).
  AI proposes → user confirms per-item or accept-all (R-Q3/Q4). Save + timestamp version.
- Motion inferred, confirmed by user; user can override (R-Q28).

### `score-leads` (the heavy skill)
Pipeline, each stage checkpointed:
1. **Parse** — auto-detect per row (email/URL/company/LinkedIn); drop malformed → `dropped_rows.csv`,
   disclose at end (R-Q15).
2. **Disclose cost + gate** — no hard cap; show per-lead estimate × N; user picks confirm / sample N /
   refuse (R-Q12). First fan-out run = explicit opt-in; subsequent = ad-hoc (R-Q29).
3. **Enrich** — see Security/Fan-out below. PLG also pulls CRM via shared discovery; no CRM → disclose +
   degrade to search-only (R-Q17/Q18). Retry ×3 backoff → skip-report-continue (R-Q13). Conflicting
   sources → adversarial resolver picks most-recent/authoritative, recorded in citations (R-Q10).
4. **Resolve (optional)** — dedup/identity. If declined → emit `dupe_id` as first column, same
   hash for dupes (R-Q14).
5. **Score** — structured-output LLM applies the **stored rubric**; emits per-lead JSON above.
   Low-variance via fixed rubric + schema + deterministic instructions (no temp knob exists — R8).
   PLG: individuals roll up to account; SLG: rank at provided entity level, roll up only if asked
   (R-Q19/Q6).
6. **Build outputs** (pure python, derived from per-lead JSON) — see Output.
7. **Optional CRM ingest** — push scored leads to connected CRM (upsert by domain/stable ID via
   shared discovery util), then write a review/report of new leads (NEW requirement).

### `calibrate-scoring`
- Capture feedback: CSAT 1–5 + {too harsh / about right / too generous} + optional freeform —
  digestible prompt (R-Q22/R5).
- Adjust **weights + tier thresholds only**, bounded: ≥**N=5** feedback/ICP before applying,
  max **±10%** rel. weight, **±5pt** threshold per pass (R-Q23/R5). Per-ICP default; **ask before
  global** (R-Q23). Writes a new rubric version. Cold-start = defaults + note (R-Q24).

---

## Security model (hard requirement)

- Keys live **only** in `~/.icp-scorer/secrets.env` (chmod 600). **No agent and no Claude turn ever
  reads the key.** `scripts/secrets.py` loads it; `enrich.py` calls the provider API itself and returns
  only results to disk. Never echoed; deletable on request. Never written to memory/transcript.
- On first need: disclose this mechanism; also offer the **manual-safer alt** (user exports env var in
  their own shell / writes the file themselves) (R-Q20).
- Applies to **all non-Claude providers** — Perplexity/OpenRouter + any provider tokens (R-Q21).
- No key → fall back to Claude web search (agent path). PII: **disclaimer gate only**, no other guard
  (R-Q16).

Reuse: `/Users/robertli/.claude/skills/perplexity-search/scripts/perplexity_search.py` (env-key,
never-print, returns answer+citations via litellm) as the pattern for `enrich.py`.

---

## Enrichment fan-out (advisor split — security-driven)

- **With key** → concurrency **inside `enrich.py`** (ThreadPool, key stays internal). Secure + resumable
  + retryable for free. Writes per-lead raw enrichment to `runs/.../enrich/<stable_id>.json`.
- **Without key** → **agent fan-out** (only agents have WebSearch; a script can't call Claude search).
  Workflow tool first run (opt-in, deterministic, gate), ad-hoc Agent after.
- **Scoring** = structured-output LLM either path.
Detail in `references/fanout.md`.

---

## Output bundle (`runs/<ts>-<icp>/`, mirrored to user-chosen dir — R-Q4/R2)

- `leads_scored.csv` — columns: `dupe_id │ name │ <cat1..catN> │ confidence │ aggregate(0-100) │
  grade(A-F)`. `dupe_id` dropped if resolution accepted (R-Q26/Q9/Q6).
- `dropped_rows.csv` (R-Q15)
- `citations.json` — per-lead source inventory (R-Q10)
- `scoring_taxonomy.md` — snapshot of applied rubric (per-cat role/weight/criteria/aggregation) +
  per-lead rationale (derived, not a fresh decision — advisor point 2/4)
- `data_decisions.json` — per-lead missing-data handling (R-Q8)
- `distribution.png` — histogram of aggregates (homebrew matplotlib) **+ ASCII histogram printed
  inline** (terminal can't render PNG); save path user-chosen (R-Q7/Q25)
- CRM-ingest stage adds `crm_ingest_report.md`

All CSV/JSON/PNG generation is **pure python over the per-lead JSON** → explainability by construction.

---

## Reusable assets (pull, don't reinvent)

- `perplexity_search.py` (above) — enrich.py pattern.
- MCP/CRM **connector-discovery protocol** — replicate the pattern documented in
  `gtm-coach/gtm-coach/references/mcp-discovery.md` (enumerate tools by description not name; `crm`
  capability bucket = search/get/list/update; probe shape before bulk; paginate; backoff w/ resumable
  cursor; dedup by stable ID). Build **once** as `shared/` util — used for **both** PLG enrichment-read
  AND optional CRM ingest-write (advisor reuse note). Copy the *pattern*; do not depend on the gtm-coach
  plugin.
- Python: use **`/opt/homebrew/bin/python3`** (has matplotlib/pandas/requests/openpyxl; the shell-default
  caduceus venv lacks them).
- Scaffold via `skills/skill-creator/scripts/init_skill.py <name> --path skills/` then customize.
  Frontmatter = `name` (kebab, ≤64) + `description` (≤1024, includes WHEN-to-use) only.

---

## Build sequencing (vertical slice first — advisor point 1; do NOT big-bang)

1. **Scaffold** plugin dir + `plugin.json` + `shared/icp_store.py` + `secrets.py`.
2. **Slice 1 (prove the spine):** `define-icp` (Q&A → rubric, one ICP) → `score-leads` minimal
   (parse → enrich-with-key → score → `leads_scored.csv`) for **SLG, ~3 leads**. Run end-to-end,
   verify CSV + reproducibility.
3. **Layer:** no-key agent fan-out path; sidecar artifacts (citations/taxonomy/data_decisions);
   distribution.png + ASCII; dropped_rows; cost-gate + sample/refuse.
4. **Layer:** dedup/resolve stage; adversarial source resolver.
5. **Layer:** PLG motion (CRM read via shared discovery, account rollup) + `references/plg.md`.
6. **Layer:** lookalike ICP path + negatives + contradiction surfacing.
7. **Layer:** `calibrate-scoring` (feedback capture + bounded adjust + versioning).
8. **Layer:** optional CRM ingest + report (shared discovery write path).
9. **Resumability** pass: confirm checkpoint-skip works across a simulated crash.
10. Write `README.md`; validate each SKILL.md via `quick_validate.py`.

Deliverable = the **plugin directory** (manifest + skills), NOT a single `.skill` file
(advisor point 5 — don't run `package_skill.py` as the final step).

---

## Verification

- **Slice 1 E2E:** define an SLG ICP for ~3 known companies; run `score-leads`; confirm
  `leads_scored.csv` has correct dynamic columns, grades, and that re-running the same leads yields
  the **same** scores (reproducibility).
- **Security:** grep the session transcript + all run artifacts + memory for the key string → must be
  absent. Confirm `enrich.py` runs with key present and returns results without printing it. Delete-key
  path works.
- **No-key fallback:** unset key → enrichment routes to agent web search; run still completes.
- **Resumability:** kill mid-run after some `leads/<id>.json` exist; re-run; confirm skipped + completes.
- **Cost gate:** paste >threshold N leads → disclosure + confirm/sample/refuse appears before spend.
- **Sidecars:** open `scoring_taxonomy.md`/`citations.json`/`data_decisions.json` — every score
  traceable to rubric + source.
- **Distribution:** `distribution.png` written to chosen path + ASCII histogram printed.
- **PLG:** users roll up to accounts; no-CRM degrades to search w/ disclosure.
- **Calibrate:** 5 feedback entries → bounded weight/threshold change → new rubric version; <5 = no change.
- **CRM ingest:** dry-run upsert against a connected CRM MCP (or mocked) → `crm_ingest_report.md`.
- **Validate:** `quick_validate.py` passes for all 3 skills.
