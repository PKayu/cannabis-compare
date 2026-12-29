# Mountain Bloom dispensary exploration handoff

- Created: 2026-09-25
- Last Updated: 2026-09-25
- Status: Implemented; manual approval gates remain open

## Journey

Browse Utah dispensaries, review dispensary-level offers, filter current in-stock inventory, open a canonical product comparison, or continue to a valid dispensary website.

## Capability coverage

- DISP-01: `/dispensaries`, `DispensaryList`, explicit loading/list/empty/error/retry states.
- DISP-02: `/dispensaries/[id]`, production detail fields, current promotions, incomplete location/hours/website handling.
- DISP-03: `DispensaryInventory`, supported format filters and API sort values, results/empty/error/retry states.
- COMP-01: shared footer notice remains present at every tested viewport.

## Production mapping

Production routes remain `/dispensaries` and `/dispensaries/[id]`. Data continues through `api.dispensaries.list`, `get`, and `getInventory`, backed by `backend/routers/dispensaries.py`. Inventory product links use the canonical `product_id`, retain a safe dispensary return path, and do not substitute `variant_id`. External dispensary actions accept only validated HTTP(S) destinations and disclose that they open a new tab. Promotions are labeled as dispensary offers; eligibility is not inferred for inventory products.

## Validation

- Focused Jest: 4/4 pass (`dispensary-contracts`, `CurrentPromotions`).
- Typecheck, lint, and production build pass; lint retains three unrelated hook warnings in admin cleanup, admin scrapers, and `WatchlistButton`.
- Standalone production browser: 10/10 pass at 390, 768, 1280, and 1440px. Coverage includes directory/detail navigation, overflow and console-error assertions, empty/error/retry states, detail 404, incomplete data, unsafe external-link suppression, supported inventory filter/sort requests, canonical product return links, keyboard activation, and screenshots.
- Evidence: `frontend/test-results/ux/dispensaries.e2e.ts-dispensary-journey-at-{width}px/`.
- The production test launcher now assembles `.next/static` and `public` into the standalone runtime, matching the Docker packaging requirement; production tests use port 4012 and cannot reuse a stale dev server.

Directory and detail screenshots were visually reviewed at 390px, 768px, 1280px, and 1440px. Essential labels, values, controls, compliance copy, and external-handoff language are visible without page overflow.

## Deferred decisions and approval gates

- Actual screen-reader walkthrough, complete keyboard/focus/target-size audit, and 200% zoom remain manual gates.
- Real-data extremes, long location/product names, slow network behavior, and the final Docker image remain to be validated.
- No unsupported map, distance, license-status, low-stock, product-specific promotion, or purchasing behavior was added.

## Migration boundary

Journey files: dispensary directory/detail routes, `DispensaryList`, `DispensaryInventory`, `CurrentPromotions`, `dispensary-contracts`, focused tests, and dispensary browser tests. Shared API/auth contracts were not changed. The standalone test launcher and Playwright configuration are test infrastructure only.
