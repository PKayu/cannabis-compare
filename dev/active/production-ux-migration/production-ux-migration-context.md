# Production UX migration context

- Created: 2026-09-25
- Last Updated: 2026-09-25
- Status: In Progress

## Current state

- Production is a Next.js 14 application using Tailwind, Supabase authentication, and FastAPI APIs.
- The production homepage already establishes a warm, groovy visual direction using Fredoka, Nunito, cream, amber, teal, sun yellow, dark green, outlined surfaces, and hard offset shadows.
- Most non-home public routes still use older styling and require convergence.
- The Lovable prototype is an interaction reference, not portable application code.
- Its strongest ideas are product decision hierarchy, explicit external handoff, freshness language, auth-intent recovery, and approachable empty states.
- Its unsupported additions and simplified data models must not enter production silently.

## Decisions

- Production remains the source of truth for data, routes, auth, compliance, and state behavior.
- Patient Guidance is future-only and must not be linked, routed, or implemented in the current redesign.
- Correction: the Mountain Bloom prototype is the visual reference, as requested in the original plan. The old production homepage is not the new design authority.
- The user approved the short public name Mountain Bloom on 2026-09-25.
- Botanical elements may be used as sparse accents, but not as repeating wallpaper behind task-heavy content.
- Public UI work must use the hard gates in `docs/ux/ACCEPTANCE-GATES.md`.
- Prototype-only capabilities must be classified in `docs/ux/CAPABILITY-STATUS.md` before implementation.

## Implemented foundation

- Added one shared responsive compliance notice to the production root shell; it now lives in the footer.
- Removed duplicated route-level compliance banners from home, search, product detail, dispensary directory, and dispensary detail.
- Added focused compliance-copy coverage so future visual changes cannot silently drop the no-sale, external-purchase, or age requirements.

## Shared shell follow-up: footer compliance notice

- The user requested the shared yellow notice move into the existing navy footer so it remains present without dominating the top of every page.
- The exact informational, no-sale, licensed-dispensary, and 21+ copy remains unchanged and accessible as an `Important site information` complementary region inside the footer.
- Age-gate and login-page disclosures remain unchanged because they are contextual notices rather than the shared shell notice.

## Validation

The following foundation results predate the pilot. Pilot validation is recorded separately below.

- `cannabis-compare-ui` skill validation: passed.
- Focused footer compliance test: passed.
- Frontend TypeScript check: passed.
- Frontend lint: passed with nine pre-existing React Hook dependency warnings.
- Frontend production build: passed with the same warnings.

## Source locations

- Production APIs: `backend/routers/`, `backend/models.py`
- Production auth: `frontend/lib/AuthContext.tsx`, `frontend/lib/api.ts`
- Visual reference: `C:/Projects/mountain-bloom-sanctuary/src/index.css` and prototype components. Production tokens adapt these within Next.js.
- Lovable interaction reference: `C:/Projects/mountain-bloom-sanctuary`
- Review findings: `dev/active/lovable-latest-review/`

## Checkpoint and pilot

- `8a46607`: UX documentation, task notes, and reusable skill checkpoint.
- `ddf430a`: shared compliance notice checkpoint.
- User authorized migration and local checkpoint commits; unrelated changes remain untouched.
- Pilot mappings: DISC-01/02/03 -> search, SearchBar, FilterPanel, ResultsTable; EVAL-01/PRICE-01/HANDOFF-01 -> product detail and PriceComparisonTable; PRICE-02 -> PricingChart. Existing reviews, related products, and watchlist actions remain accessible.
- Identified defects: search failures become empty results; deep-linked query is absent from input; missing-weight prices are duplicated into every known weight; advertised best price includes out-of-stock offers. Fix within the pilot.

## Pilot implementation

- Search and filters round-trip URL state, validate ranges, distinguish failed requests from empty results, and ignore stale responses.
- Product details, prices, related products, reviews, and price observations have independent failure boundaries.
- Package selection retains variant IDs; unknown sizes are never merged into known packages. Variants with no price records remain reachable.
- Listed-price comparisons exclude out-of-stock offers from the lowest-price label. Promotion estimates are secondary and explicitly conditional.
- The pricing-history endpoint groups current price records by update date across package sizes. UI now says "Price observations," not a complete historical trend.
- External product links use validated HTTP(S) destinations, explicit website fallbacks, or no external action. No invented product URLs.
- Save/review actions retain production authentication. Signed-out save preserves path and query in returnUrl; pending-action replay and alert-setting lifecycle remain later account-journey work.
- api.ts has a generic post method; ReviewForm's previous call was valid. Switching to api.reviews.create is endpoint centralization, not a backend bug fix.
- Five representative prototype JPG assets total 472,831 bytes. No new runtime dependency or icon library.
- Initial 14 focused Jest tests pass; typecheck and production build pass. Five existing hook warnings remain (admin, dispensary and watchlist code).
- Initial seven browser scenarios passed with fixture API responses. That run used fallback fonts and did not wait for images, so it is not accepted as visual evidence. Production rerun adds loaded-image checks and two additional state/filter scenarios.

## Final pilot validation (2026-09-25)

- Final production build, typecheck and focused 14-test suite pass.
- Final browser suite: 10/10 pass against production build with fixture APIs, including 390/768/1280/1440 screenshots, loaded fonts/images, no page overflow, no main-journey console errors, keyboard interactions and shared-shell regressions.
- Screenshots visually inspected. Mobile price observations use a readable summary and exact-value disclosure instead of a tiny SVG.
- Root layout owns the main landmark; home/terms/privacy wrappers changed to div without content changes to avoid nested main landmarks.
- Full Jest: 36 pass / 11 fail in existing unchanged AgeGate and API tests; stale DOB workflow and automatic-401-signout expectations. No compliance/auth changes made to satisfy those old tests.
- Acceptance is still open: actual screen reader, complete target/focus/zoom audit, authenticated integration and interrupted action replay, baseline test disposition, live-data extremes, Docker smoke test and user visual approval.
- See docs/ux/PILOT-HANDOFF.md for exact commands, mappings, evidence paths and migration boundaries.
- Saved pilot frontend/assets/tests as local commit a73a350. No push or deployment.

## Follow-up: visual convergence and local data (2026-09-25)

- User review found the search pilot had over-corrected away from the approved prototype by replacing the greenhouse header image and leaf page-field texture with a generic navy ring.
- Restoring the prototype hero artwork and low-contrast leaf texture is Frontend-only. The texture remains outside opaque, task-heavy panels so it does not weaken comparison readability.
- The local API at http://127.0.0.1:8000 is healthy, but `/api/products/search?q=blue` and `/api/dispensaries` both returned empty arrays. This is an empty local data store, not a search UI failure. `backend/seed_test_data.py` is the documented local test-data path; do not show fixture results as production results.

## Correction: prototype fidelity (2026-09-25)

- User clarified that migration means recreating a similar Mountain Bloom experience, not applying a restrained interpretation of isolated tokens.
- Required visual translation now includes the saturated blue leaf-pattern shell, warm patterned task surface, groovy camper-van hero, avocado cards, rounded colored controls, tactile transform/offset-shadow motion, and full visual hierarchy from the prototype search/product routes.
- Production behavior remains authoritative. Unsupported stock sub-states, rating aggregates, original-price deals in search, guest reviews, guidance, personalization and in-app purchasing remain absent rather than visually simulated.

## Visual reconstruction in progress (2026-09-25)

- The discovery route now uses the prototype's actual camper-van hero asset, saturated blue shell, parchment work surface, blue search field, horizontal filter field, avocado result cards, and offset-shadow control motion.
- Search capabilities remain limited to the production query, filters, product price ranges, weights, potency, and dispensary counts. No prototype-only ratings, discounts, precise stock level, or checkout UI was brought over.
- Visual review was performed at 1280px for discovery and product evaluation. Focused browser coverage passed in ten scenarios across 390px, 768px, 1280px, and 1440px; it includes comparison, error recovery, filters, keyboard navigation, signed-out saving, and shell landmarks. The isolated test environment fell back from Google fonts because external font downloads are sandbox-blocked.

## Dispensary journey execution started (2026-09-25)

- The pilot handoff identifies dispensary exploration and inventory as the next implementation journey; pilot approval gates remain open and are not being represented as complete.
- In scope: DISP-01 directory, DISP-02 detail and promotions, DISP-03 inventory. The existing API surface is `api.dispensaries.list/get/getInventory`, backed by `backend/routers/dispensaries.py`.
- Initial implementation inventory: directory, detail, list, inventory, and promotions retain legacy gray/groovy presentation and need migration to the existing Bloom shell. Current inventory controls are local component state, and every data state needs a visible, recoverable Bloom presentation.
- Contract constraints confirmed: production routes remain `/dispensaries` and `/dispensaries/[id]`; inventory product links must retain canonical parent product IDs; promotions cannot be implied to apply to every product; external website actions require validated HTTP(S) URLs and explicit handoff copy.
- Implemented the first DISP slice: `DispensaryList`, directory, detail, `CurrentPromotions`, and `DispensaryInventory` now use the Bloom shell and existing API calls. `frontend/lib/dispensary-contracts.ts` keeps response nullability explicit and reuses the established safe URL and timestamp helpers.
- Removed the unsupported “License active” presentation claim; the API has no license-status field. Current inventory is explicitly described as the in-stock API response, and an empty filtered response does not imply a closed or empty dispensary.
- `npm --prefix frontend run type-check` passes. `npm --prefix frontend run lint` passes with three unchanged warnings in admin cleanup, admin scrapers, and WatchlistButton.
- Focused dispensary Jest coverage passes 4/4. The standalone production browser suite passes 10/10 at 390, 768, 1280, and 1440px after correcting the test runtime to copy `.next/static` and `public`, as required by the Docker standalone layout. It covers error/retry boundaries, 404 and empty states, incomplete fields, unsafe URL suppression, supported filter/sort requests, keyboard activation, canonical product navigation, overflow, and console errors. Screenshots were visually reviewed at all four widths.
- The apparent auth/database hang was a non-hydrated standalone HTML response caused by missing client assets, not a Supabase or dispensary API defect. Production browser tests now use isolated port 4012 and never reuse a stale development server.
- Handoff evidence and remaining manual gates are recorded in `docs/ux/DISPENSARY-HANDOFF.md`.

## Save and authentication-recovery journey started (2026-09-26)

- Active capabilities: SAVE-01 and AUTH-01. Existing Supabase `useAuth()`, safe callback return URL, backend JWT verification, canonical parent-product resolution, and production routes remain authoritative.
- Confirmed correctness gaps: `WatchlistButton` updates thresholds by deleting and re-adding the record, creating an avoidable failure window; signed-out save preserves the return page but does not replay the explicit save action after authentication.
- Initial execution scope: add an authenticated in-place watchlist settings update, replace remove/re-add behavior, and persist only a short-lived matching pending save intent through the existing login callback return flow.
- Pending intent must be same-origin, product-specific, user-initiated, single-use, and time-limited. It must not create a general localStorage auth or action system.
- Added `PATCH /api/watchlist/{product_id}` to update alert settings in place, including canonical resolution, authenticated ownership, empty-update rejection, and a 1–100 threshold boundary. Focused backend coverage passes 3/3.
- `WatchlistButton` now uses the update endpoint with optimistic rollback and user feedback instead of remove/re-add. Its status initializer is callback-stable, eliminating the prior watchlist hook warning.
- A signed-out save stores one session-scoped action for 30 minutes. It is consumed once, only by the matching product after `useAuth()` confirms a user, and unsafe/mismatched/expired intents are discarded. Focused frontend coverage passes 3/3.
- Frontend typecheck passes. Lint passes with two unrelated existing admin hook warnings (down from three because the WatchlistButton dependency issue was corrected).
