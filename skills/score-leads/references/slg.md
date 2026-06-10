# SLG scoring notes (sales-led)

For the ICP dimension menu, see `define-icp/references/slg.md`. This covers scoring-time behavior.

- **Rank at the entity level provided.** If the list is accounts, score accounts. If it is
  contacts, score contacts. Do **not** roll up to accounts unless the user asks (R-Q6).
- Enrichment focuses on firmographics + buying signals (the SLG weight centers there).
- A `hard_gate` anti-ICP hit (competitor, existing customer) → aggregate 0, grade F. Surface these
  separately in the summary so the user sees *why* an otherwise-large account was excluded.
- SQL cut line is the user's call; default treat A/B as SQL-ready, C as nurture.
- If the same account appears as multiple contact rows and the user did not run resolution, the
  `dupe_id` column reveals the grouping without forcing a merge.
