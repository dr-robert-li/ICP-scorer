# Enrichment fan-out (security-driven split)

Enrichment researches each lead independently → token-intensive. **Always disclose cost and gate
before any fan-out** (SKILL.md Step 2). Two execution paths, chosen by key presence.

## Path 1 — WITH a provider key → `enrich.py` (concurrency inside the script)

The key stays inside the process. `enrich.py` uses a `ThreadPoolExecutor`, so concurrency,
retries (×3 backoff), and checkpoint-skip are all free and the key never leaves the subprocess.

```bash
$PY "$S/enrich.py" --run "$RUN" --leads "$RUN/leads.json" --workers 6
```

Writes `runs/.../enrich/<stable_id>.json`. Re-runs skip already-enriched leads. Failed leads after
retries are recorded with `enrichment_status: "failed"` and the run continues (R-Q13).

## Path 2 — WITHOUT a key → agent fan-out

A python script cannot call Claude web search — only agents can. So fan research out across agents.

- **First fan-out in a session** → use the **Workflow** tool (deterministic, gated, opt-in). One
  agent per lead (or small batches), each performing web research.
- **Subsequent ad-hoc** → plain **Agent** calls (R-Q29).

Each agent MUST write the same record shape `enrich.py` produces, to the same path, so the
downstream `score.py` / `build_outputs.py` are path-agnostic:

```json
{
  "stable_id": "<id>", "name": "...", "company": "...", "domain": "...",
  "answer": "<concise firmographic profile prose>",
  "citations": ["<url>", "..."],
  "structured": {"employees": 0, "stage": "", "industry": ""},
  "enrichment_status": "ok"
}
```

Path: `runs/<...>/enrich/<stable_id>.json`. **Before writing, check if the file already exists →
skip** (crash-safe resume, same contract as the script path).

Agent research prompt (per lead): *"Research <company> (<domain>). Produce a concise factual
firmographic profile: industry/sub-vertical, employee count, revenue estimate, HQ, funding stage,
primary product, target customer, and any enterprise/non-enterprise signal. Cite every claim with a
URL. If sources conflict, prefer the most recent/authoritative and note which won."*

## PLG addendum

PLG enrichment also reads the connected CRM (usage/account data) via the shared discovery protocol
(`crm-discovery.md`). No CRM connected → disclose and degrade to web-search-only (R-Q17/Q18).

## Conflicting sources (both paths)

Resolve adversarially to the most-recent/authoritative value and record which source won inside
`citations` (R-Q10). Do not silently average conflicting facts.
