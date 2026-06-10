# CRM ingest (optional Stage 7)

Push scored leads into the connected CRM and write a review. Opt-in only — confirm before any write.

## Flow
1. **Discover** the CRM write capability via `crm-discovery.md` (the `update`/`create` bucket). No
   CRM → tell the user, skip the stage.
2. **Map fields**: decide which scored fields land on which CRM properties — at minimum
   `aggregate` (score), `grade`, `confidence`, and a link/citation summary. Confirm the mapping.
3. **Upsert by domain / stable id** so re-running updates the same record instead of duplicating.
4. **Dry-run first**: show the user the exact upsert payload for 1–2 records. Get a go.
5. **Batch** the writes, paginate/back off, persist progress so it is resumable.
6. **Write `crm_ingest_report.md`** into the run + mirror dir: per-record action (created/updated/
   skipped), the property mapping used, any failures, and a short review of the **new** leads
   pushed (top grades, notable hard-gate exclusions held back).

## Safety
- Never write keys or PII beyond what the user approved.
- Hard-gated (excluded) leads: ask whether to push them flagged-as-excluded or hold them back.
- Report faithfully — if some writes failed, say so with counts; do not claim a clean ingest.
