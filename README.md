# ICP-scorer

A Claude Code **plugin** that turns a list of leads into a stack-ranked, fully-explainable set of
qualified leads — **SQLs** for a sales-led (SLG) motion or **PQLs** for a product-led (PLG) motion —
scored against *your* Ideal Customer Profile.

Define (or lookalike-build) a versioned ICP rubric once, then enrich + score any lead list against
it. Output is explainable by construction: every score traces back to the rubric and a cited source.

## Skills

| Skill | What it does |
|-------|--------------|
| **define-icp** | Elicit an ICP via guided Q&A, or build a **lookalike** from example customers. Produces a versioned scoring rubric (weighted categories, anti-ICP signals, grade tiers). Lock one ICP before scoring. |
| **score-leads** | The pipeline: parse → disclose-cost+gate → enrich → resolve → score → build outputs → optional CRM ingest. Stack-ranked CSV, distribution chart, citations, rationale, dropped-rows report. Crash-safe + resumable. |
| **calibrate-scoring** | Capture feedback and make a **bounded** adjustment to the rubric (weights/thresholds), saved as a new version. Self-improves without drifting. |

Typical flow: `define-icp` → `score-leads` → review → `calibrate-scoring` → re-run.

## Data & state

All persistent state lives under **`~/.icp-scorer/`** (portable across projects):

```
~/.icp-scorer/
├── secrets.env                 # chmod 600; provider keys ONLY — never read by an agent
├── icps/<slug>/rubric.json     # current rubric  + versions/<ts>.json history
├── calibration/<slug>.json     # feedback log + applied adjustments
└── runs/<ts>-<slug>/           # per-run output bundle (mirrored to your chosen dir)
```

## Security

Enrichment provider keys (OpenRouter / Perplexity / any non-Claude token) are stored **only** in
`~/.icp-scorer/secrets.env` (chmod 600) and are **never re-exposed** — no agent and no Claude turn
ever reads a key value. `secrets.py` loads it into the enrichment subprocess; `enrich.py` calls the
provider and returns only results to disk. Keys are deletable on request. With no key, enrichment
falls back to Claude web search via agent fan-out. See `skills/score-leads/references/security.md`.

## Requirements

- **Python**: `/opt/homebrew/bin/python3` (has matplotlib for the distribution chart).
- **Live enrichment/scoring path** (optional — only when using a provider key) needs `litellm`:
  `/opt/homebrew/bin/python3 -m pip install litellm`. Without it, use the no-key agent fan-out
  path; the whole pipeline still runs.

## Cost

Enrichment fans out one research call per lead → token-intensive. `score-leads` **always discloses
the estimated cost and gates on your confirmation** before any spend (confirm all / sample N /
refuse). The first fan-out in a session is an explicit opt-in.

## Reproducibility

`score-leads` applies the **stored rubric verbatim** and checkpoints each scored lead, so re-running
the same leads yields the same scored set, and a crash mid-run resumes without re-spending.
