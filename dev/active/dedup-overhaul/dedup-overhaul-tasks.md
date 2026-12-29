# Dedup Overhaul — Tasks

Created: 2026-07-05
Last Updated: 2026-09-04
Status: Completed

All complete (2026-07-06). Commits 523d6a9..5d1c709 on master (local, not pushed).

- [x] Phase 0: migration (scraper_flags.secondary_product_id, brands.normalized_name backfill, dispensary_id nullable) + models.py — 523d6a9
- [x] A1: brand_aliases.py + normalize_brand_name/normalize_product_name rewrite — 5923bd4
- [x] A2: weight signal (0.60/0.20/0.20 renormalized) + strict category filter + weight preloads + isclose variant lookup — 5923bd4
- [x] A3: same-disp near-miss flags, secondary_product_id, normalized brand lookup, merge_product_pair helper, merge_duplicate_flag fix — 9a8b352
- [x] A4: backend tests (211 passed; 2 pre-existing failures unrelated: test_data_quality heavy_reduction_ratio, test_products get_related_products)
- [x] B1: POST /products/duplicate-scan, POST /products/merge-batch, duplicate_pair serializer, api.ts — 7a86106
- [x] B2/B3: Duplicates tab, DuplicatePairCard, CompareField extraction, data_cleanup compare, quality/ trimmed, SwipeView deleted, debounce, single stats, Load More, alert cleanup — fe196b7
- [x] B4: frontend tests + npm run build clean — 5d1c709

## Remaining / follow-ups
- Run `alembic upgrade head` against production Supabase before deploy (verified clean on scratch DB; local cannabis_local.db has a stale alembic stamp with no tables)
- Populate BRAND_ALIASES from real DB brand rows (`SELECT name FROM brands`) — currently seeded from known Utah brand variants
- Pre-existing test failures above were failing before this work — separate fix
- Nice-to-have skipped: keyboard shortcuts on Duplicates tab (j/k/1/2/m/d)
