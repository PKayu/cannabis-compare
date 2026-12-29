# Mountain Bloom dispensary migration plan

- Created: 2026-09-25
- Last Updated: 2026-09-25
- Status: Implemented; manual approval gates remain open

## Objective

Migrate the dispensary directory, detail, promotions, and inventory journey to Mountain Bloom while preserving `DISP-01`, `DISP-02`, `DISP-03`, compliance, external destinations, and production API behavior.

## Implementation plan

1. Create shared dispensary presentation contracts and URL helpers from the existing endpoint shapes; keep nulls explicit, validate external websites with `safeDispensaryUrl`, and never infer licensing, deal eligibility, or product availability beyond returned fields.
2. Rebuild `/dispensaries` as a Bloom blue leaf-field page with a camper-van orientation band, a parchment directory work surface, and asymmetric dispensary cards. Cards link internally; any external website action is a sibling action, never nested inside the card link. Show returned product and active-promotion counts only when the API supplies them.
3. Rebuild `/dispensaries/[id]` with independent directory-detail and inventory boundaries: decorative hero, location/hours/missing-data treatment, validated external website action with leave-site disclosure, promotion list, and inventory controls/results.
4. Restyle inventory as a responsive comparison region: labeled product-type controls and sort select, desktop table or structured rows, mobile comparison cards, explicit in-stock/out-of-stock meaning, missing potency/weight/timestamp labels, canonical-product links, loading, empty, unavailable, error, and retry states.
5. Restyle promotion presentation without implying product-specific eligibility; show title, optional description, discount fields, recurrence, and end date only when supplied. Do not add calendar behavior, deal aggregation, or unsupported filters.
6. Add typed Playwright fixtures for directory/detail/inventory; cover success, no directory results, detail 404, detail/inventory errors and retry, incomplete fields, inventory type/sort controls, external-link safety/disclosure, keyboard flow, and four required widths.

## Acceptance decisions

- Capability scope: DISP-01, DISP-02, DISP-03, and COMP-01 only.
- Directory product count means distinct in-stock price records resolved by the production API; it is not a full catalog count.
- Inventory defaults to the current in-stock-only production behavior. Out-of-stock data is not invented or surfaced without an explicit supported control.
- Inventory price rows remain variant-derived; links use the returned canonical product ID.
- A dispensary website is optional. Invalid/missing URLs show no external action; valid actions state that the user is leaving Mountain Bloom and purchases happen there.
- The homepage and discovery pilot remain dependency routes but are not modified.
