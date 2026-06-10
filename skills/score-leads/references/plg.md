# PLG scoring notes (product-led)

For the ICP dimension menu, see `define-icp/references/plg.md`. This covers scoring-time behavior.

## Account rollup (the PLG default)
Individuals are scored, then **rolled up to the account** (email domain) — the account is the PQL
unit (R-Q19/Q6).

1. Score each individual lead normally (usage + fit + firmographics).
2. Group by account key (`dupe_id` / domain).
3. Account score = confirm the rule with the user; default = **weighted mean** of member scores,
   with a bonus for breadth (multiple active users in one account is a strong PLG signal). Max-of-
   members is the simpler alternative.
4. Emit the account as the ranked row; keep member rows available in the per-lead JSON for drill-in.

## Data sources
PLG enrichment pulls the connected CRM / product-analytics tool via `crm-discovery.md` for usage
signals (activation, feature adoption, seats, intent events). **No connector → disclose and degrade
to web-search-only**; note in `data_decisions.json` that usage signals were unavailable, which
should lower `data_completeness` (and thus confidence) on the usage categories (R-Q17/Q18).

## Anti-ICP
Throwaway/personal-email-only signups and single low-activity users are typical soft penalties;
competitor or spam domains are hard gates.
