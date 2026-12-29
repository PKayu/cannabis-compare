# Production UX migration tasks

- Created: 2026-09-25
- Last Updated: 2026-09-25
- Status: In Progress

## Foundation

- [x] Review production primers, architecture, and current visual implementation.
- [x] Establish the UX documentation package.
- [x] Record supported, hidden, and future-only capabilities.
- [x] Define hard acceptance gates and required evidence.
- [x] Define journey-by-journey execution and handoff rules.
- [x] Create and validate a project-specific UI design skill.
- [x] Link the UX package from repository instructions and documentation index.
- [x] Centralize compliance messaging in the production shell with focused test coverage.
- [x] Move the shared compliance notice into the footer while preserving COMP-01 copy and accessibility.

## Journey 1: discovery and product evaluation

- [x] Inventory the existing search and product-detail components against capability IDs.
- [x] Create focused local checkpoint commits without including unrelated changes.
- [x] Confirm public name: Mountain Bloom. Correct the visual reference to the prototype.
- [x] Establish shared public-page primitives; preserve homepage content.
- [x] Restyle search while preserving the production search contract and URL parameters.
- [x] Cover loading, initial, no-results, incomplete-data, and API-error states.
- [x] Restyle product detail, variant comparison, price observations, reviews, and related products.
- [x] Validate external dispensary URL selection and unavailable-offer behavior with focused tests.
- [ ] Pass desktop, 768px, and 390px acceptance gates.
- [x] Review loaded-image/font screenshots at all four widths and pass 10 production-browser scenarios.
- [x] Record capability mapping, validation limitations, and next-owner instructions in docs/ux/PILOT-HANDOFF.md.
- [x] Restore approved prototype hero imagery and leaf page-field treatment after visual review.
- [x] Recreate the Mountain Bloom visual system across the discovery and product-evaluation pilot: blue shell, warm task surface, avocado cards, colored tactile controls, prototype hero, and responsive motion.
- [ ] Confirm local test-data loading path; do not mask an empty API with frontend fixtures.
- [ ] Resolve or disposition 11 pre-existing full-suite test failures before approval.
- [ ] Complete assistive-technology and authenticated live integration verification before pilot approval.

## Journey 2: dispensary exploration and inventory

- [x] Load the pilot handoff, UX authority, active-task record, and current production route/API contracts.
- [x] Define the supported scope: DISP-01 directory, DISP-02 detail/promotions, and DISP-03 inventory.
- [x] Add production-shaped presentation contracts (migration-focused tests still pending).
- [x] Migrate directory, detail, promotion, and inventory states to Mountain Bloom without altering API/auth/route behavior.
- [x] Validate directory/detail/inventory loading, empty, error, filter, sort, and product-navigation states at four viewports; manual assistive-tech and real-data extremes remain approval gates.
- [x] Record a dispensary-journey handoff with validation evidence and remaining approval gates.

## Journey 3: saved products and authentication recovery

- [x] Inventory watchlist, auth callback, protected-route, API, and backend contracts.
- [x] Define SAVE-01/AUTH-01 correctness scope and pending-intent safety boundary.
- [x] Add an authenticated in-place watchlist settings update with focused backend coverage.
- [x] Replace remove/re-add threshold updates and expose recoverable pending/error states.
- [x] Replay a short-lived, product-specific pending save after successful authentication.
- [ ] Migrate the watchlist, login, and callback presentation to Mountain Bloom.
- [ ] Validate signed-out return, replay, save/remove, threshold update, empty/error/loading states, and responsive evidence.
- [ ] Record the account/watchlist journey handoff.

## Later journeys

- [ ] Migrate profile and notification preferences using production-supported settings only.
- [ ] Complete end-to-end accessibility and route compatibility review.
