# Dedup Overhaul — Context

Created: 2026-07-05
Last Updated: 2026-09-04
Status: Completed

Key facts from exploration (2026-07-05):
- Real thresholds: AUTO_MERGE 0.85, REVIEW 0.65 (matcher.py:20-24); docs stale at 90/60.
- Weights: NAME 0.75, BRAND 0.25, THC 0.0 (dead). Category = pre-filter only, with dangerous ALL-candidates fallback (matcher.py:138).
- `normalize_brand_name` unanchored `.replace("inc","")` corrupts "Incredibles".
- Near-miss branch creates a NEW product + flag, but only cross-dispensary (scorer.py:267 guard). New product id only recorded in merge_reason text.
- `merge_duplicate_flag` (flag_processor.py:485-590) broken: single-element candidate set → StopIteration; also misses loser's variants (prices live on variants).
- Frontend: cleanup/ (FlagCard 843 lines, FilterTabs, BulkActions, AdvancedFilters) + quality/page.tsx (1097 lines, Potential Duplicates + dispensary dedup). localStorage key `dismissed_duplicate_pairs_v2`. Orphaned CleanupSwipeView.tsx. Refetch storms: AdvancedFilters onChange per keystroke; loadTabCounts + loadListData both call flags.stats().
- lib/api.ts holds all endpoint defs; `useCleanupSession.ts` is types-only.
