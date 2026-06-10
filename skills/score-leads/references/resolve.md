# Identity resolution / dedup (optional Stage 4)

Offer this after enrichment, before scoring presentation. The user chooses:

## Declined (default)
Skip `resolve.py`. The `dupe_id` column stays as the first CSV column — duplicates of the same
account share a hash, so they are visible without being merged (R-Q14). Build outputs normally.

## Accepted
```bash
$PY "$S/resolve.py" --run "$RUN"            # report duplicate groups first (no mutation)
$PY "$S/resolve.py" --run "$RUN" --prune    # keep canonical (highest aggregate) per group
$PY "$S/build_outputs.py" --run "$RUN" --icp "<slug>" --resolved --sidecars
```
`--prune` moves non-canonical duplicate lead JSONs to `leads_merged_aside/` (reversible — nothing
deleted). `build_outputs --resolved` drops the `dupe_id` column.

## Exact vs fuzzy
`resolve.py` groups on the deterministic key (domain, else normalized company name) — exact/
normalized matches only, no LLM. For fuzzy merges across **conflicting** records (e.g. "IBM" vs
"International Business Machines" with different domains), you (the agent) decide using enrichment
evidence and can re-key leads before pruning. Record any manual merge rationale in the run summary.
