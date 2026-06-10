# Security model (hard requirement)

Provider API keys (OpenRouter, Perplexity, any non-Claude token) are handled so they are
**never re-exposed** — not to an agent, not in a Claude turn, not in memory or the transcript.

## The mechanism

- Keys live **only** in `~/.icp-scorer/secrets.env`, `chmod 600`.
- `scripts/secrets.py` is the only thing that touches the file. It exposes:
  - `secrets.py status` → presence booleans + provider names (never values)
  - `secrets.py set <KEY>` → reads the value from **STDIN** (so it never lands in argv, the
    process list, or shell history), writes it, re-applies chmod 600
  - `secrets.py has <KEY>` → exit code only
  - `secrets.py delete <KEY>` → remove on request
  - `load_into_env()` (in-process) → loads keys into the subprocess `os.environ` and returns
    the key **names** loaded, never values
- `enrich.py` calls `secrets.load_into_env()`, then the provider SDK reads `os.environ` itself
  and makes the API call. Only enrichment **results** are written to disk.

## Rules for the agent (you)

1. **Never read, echo, print, or paste a key value.** Not to confirm it, not to "show what was
   saved", not in a summary.
2. To store a key, pipe it from the user into `secrets.py set` via STDIN. Do not put it in a
   command argument.
3. On first need, **disclose** the mechanism above, and offer the **manual-safer alternative**:
   the user writes `~/.icp-scorer/secrets.env` themselves, or exports the env var in their own
   shell before the run. Some users prefer never handing the key to the agent at all (R-Q20).
4. Applies to **all non-Claude providers** (R-Q21).
5. **No key** → fall back to Claude web search via the agent fan-out path. Enrichment still works,
   just slower/per-lead-costlier. See `fanout.md`.
6. **PII**: disclaimer gate only — tell the user enrichment may surface personal data and proceed
   on confirmation. No other guard (R-Q16).

## Verification (run after building)

- Write a **dummy** value, confirm load-and-never-print, then grep transcript + run artifacts +
  memory for it → must be absent. Never use a real key for this.
- Confirm `secrets.env` is `-rw-------` (0600).
- Confirm `secrets.py delete <KEY>` removes it.
