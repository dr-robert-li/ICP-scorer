# PLG / PQL dimension menu (product-led)

Use to elicit a PLG ICP. Target a **product-qualified lead (PQL)**: a signup/account whose usage
signals readiness to expand or buy. PLG scores **individuals** but rolls them up to the **account**
(R-Q19/Q6). Map answers into rubric categories (`rubric-schema.md`).

## Account firmographics (lighter weight than SLG, still matters)
- Company size / segment the signup belongs to.
- Industry; target vs non-target.

## Usage / activation signals (usually highest weight for PLG)
- Activation milestone reached (the "aha" action).
- Depth of use — key feature adoption, frequency, recency.
- Breadth — number of active users / seats in the same account.
- Account expansion signals — multiple signups from one domain, invites sent.

## Fit signals
- Work email vs personal email (domain quality).
- Role / seniority of the signup(s).
- Self-reported use case at signup matching the value prop.

## Intent
- Pricing-page visits, upgrade clicks, limit-hit events (if available from CRM/product data).

## Anti-ICP
- **Hard gates**: competitor, spam/throwaway domain, prohibited segment.
- **Soft penalties**: personal-email-only, single low-activity user, hobbyist use case.

## Rollup
Define the account key (email domain). Individual scores aggregate to an account score (default:
max or weighted-mean of member scores — confirm with the user). The account is the PQL unit.

## Suggested default category split (user confirms)
`usage_signals 0.45 · fit 0.30 · account_firmographics 0.25`.

## Data source note
PLG enrichment reads the connected CRM / product-analytics tool via discovery
(`../../score-leads/references/crm-discovery.md`). No connector → degrade to web-search-only and
disclose that usage signals will be missing.
