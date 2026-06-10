# SLG / SQL dimension menu (sales-led)

Use to elicit an SLG ICP. Ask in small batches; propose defaults the user edits. Map answers into
rubric categories (`rubric-schema.md`). Target a **sales-qualified lead (SQL)**: an account a rep
should work.

## Firmographics (usually highest weight)
- Company size — employee count band; revenue band.
- Industry / sub-vertical (and explicit non-target industries → anti-ICP).
- Geography / region (non-target geo → soft penalty).
- Business model (B2B/B2C, sells-to-whom).
- Maturity / funding stage (seed → public).

## Technographics
- Required tech stack / integrations present.
- Disqualifying stack (a competitor's platform entrenched → anti-ICP).

## Buying signals (intent / timing)
- Recent funding, M&A, leadership change.
- Hiring in the target function.
- Public initiatives matching the value prop.
- Engagement (site visits, content, events) if known.

## Org / persona
- Target buyer titles / functions; champion vs economic buyer.
- Department size for the relevant function.

## Anti-ICP (always ask)
- **Hard gates** (exclude): direct competitor, existing customer (if dedup desired), prohibited
  industry/geo for compliance.
- **Soft penalties** (subtract points): too small, wrong segment, weak signals.

## Suggested default category split (user confirms)
`firmographics 0.30 · product_fit 0.40 · buying_signals 0.30` — adjust to the user's reality.

## Tiers
Default `A≥90 B≥80 C≥70 D≥60 F≥0`. SQLs are typically A/B; C is nurture; D/F deprioritize.
