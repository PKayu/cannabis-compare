# Dedup Overhaul — Plan

Created: 2026-07-05
Last Updated: 2026-09-04
Status: Completed

The implementation scope approved on 2026-07-05 is summarized below. This task record is self-contained; no machine-local planning file is required.

Summary: two workstreams.
- **A: Matching quality (backend)** — fix brand normalization corruption, add brand aliases, weight signal (0.60/0.25/0.15 with renormalization), strict category pre-filter (no ALL fallback), same-dispensary near-miss flags, `secondary_product_id` on flags, shared `merge_product_pair` helper fixing the broken `merge_duplicate_flag`.
- **B: Unified dedup UI** — persist duplicate pairs as `flag_type="duplicate_pair"` ScraperFlags, `duplicate-scan` + `merge-batch` endpoints, fold Potential Duplicates into cleanup/ as a Duplicates tab with choose-winner DuplicatePairCard, data_cleanup side-by-side, debounce/pagination/stats dedupe.

Phases: 0 (migration) → A1–A4 → B1–B4. Commit per phase.
