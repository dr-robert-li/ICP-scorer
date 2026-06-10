# Output bundle

Written to `runs/<ts>-<icp>/` and mirrored to the user-chosen directory (R-Q4/R2). Every artifact
is a **pure-python projection** of the per-lead JSON + stored rubric — no fresh decisions, so the
output is explainable by construction.

| File | Built by | Contents |
|------|----------|----------|
| `leads_scored.csv` | `build_outputs.py` | `dupe_id │ name │ <cat1..catN> │ confidence │ aggregate │ grade`, sorted aggregate desc (stack-ranked). `dupe_id` dropped with `--resolved`. |
| `dropped_rows.csv` | `parse.py` | Malformed rows that could not be parsed (R-Q15). |
| `citations.json` | `build_outputs.py --sidecars` | Per-lead source inventory (R-Q10). |
| `scoring_taxonomy.md` | `build_outputs.py --sidecars` | Snapshot of the applied rubric (per-cat role/weight/criteria/aggregation) + per-lead rationale. |
| `data_decisions.json` | `build_outputs.py --sidecars` | Per-lead missing-data handling + completeness (R-Q8). |
| `distribution.png` | `histogram.py` | Histogram of aggregates (matplotlib). |
| _ASCII histogram_ | `histogram.py` | Printed **inline** — the terminal can't render the PNG (R-Q7/Q25). |
| `crm_ingest_report.md` | CRM ingest stage | Only if the optional ingest stage runs. |

## Columns are dynamic
CSV category columns come straight from `rubric.categories[].key`, in rubric order. A different ICP
→ different columns. Never hardcode column names.

## What to present to the user
1. Top-ranked leads (head of the CSV) with grades.
2. The inline ASCII distribution.
3. Dropped-row count (and where the file is).
4. Where everything was written (run dir + mirror dir).
5. Any hard-gate exclusions, called out separately with the reason.
