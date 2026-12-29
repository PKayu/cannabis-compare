# Mountain Bloom dispensary migration context

- Created: 2026-09-25
- Last Updated: 2026-09-25
- Status: Implemented; manual approval gates remain open

## Confirmed production contract

- `/api/dispensaries` returns name, location, optional hours/website, in-stock parent-product count, and active-promotion count.
- `/api/dispensaries/{id}` returns the directory fields plus active promotions.
- `/api/dispensaries/{id}/inventory` supports product type, in-stock-only filtering, and name/price/THC/CBD sorting; each row has canonical product identity, variant identity, price, binary stock, optional potency, optional weight, and timestamp.
- Existing routes are `/dispensaries` and `/dispensaries/[id]`; no route or backend change is authorized.

## Risks to resolve in plan

- Do not label a dispensary as licensed/active beyond the production contract.
- Promotions are dispensary-level and must not be presented as guaranteed product discounts.
- Inventory can contain multiple variants/offers for one canonical product; preserve variant/price truth and unknown potency/weight states.

## Implementation findings

- The directory currently nests a website anchor inside its destination link; the migration will make those separate sibling actions.
- Current detail UI shows an "Active" license claim unsupported by the endpoint. The migration removes that claim rather than styling it.
- Current promotions have no reliable product matching. Promotional language must be dispensary-level and conditional.
- Reuse `safeDispensaryUrl`, `money`, `potency`, and `updatedLabel` rather than adding inconsistent URL/data formatters.

## Continuation audit

- A partial implementation and draft handoff were present when work resumed. They are being preserved and verified rather than replaced.
- The draft UI used a "Licensed dispensary" label even though the endpoint does not expose license status; this must be neutralized before validation.
- The first browser draft covered the happy path, directory recovery, and empty inventory, but did not yet substantiate all state and interaction claims in the plan or handoff.

## Completed implementation

- Directory and detail heroes now reuse the approved camper-van artwork, Bloom tokens, leaf-field task surface, and responsive public shell.
- UI labels no longer infer license status from the dispensary response. The shared compliance notice continues to explain that purchases occur on licensed dispensary websites.
- Directory, detail, and inventory failures clear stale response data and expose distinct recovery paths. Missing location, hours, brand, size, potency, timestamp, promotion, and external-URL states remain explicit.
- Inventory controls send only the supported `product_type` and `sort_by` values; canonical `product_id` remains the product comparison destination.
- Production validation passes: focused Jest 4/4, TypeScript, lint with three unrelated existing warnings, production build, and Playwright 10/10.
- Screenshots were inspected at 390, 768, 1280, and 1440 pixels with no page overflow or missing essential task/legal content.
