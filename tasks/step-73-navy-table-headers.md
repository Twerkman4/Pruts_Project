# Step 73: Navy column headers and table titles

**Read first:** `CLAUDE.md`, `SPEC.md` 5.7. Chosen by the owner on 15 December 2026: option 5 (navy) of five suggestions, for every table in the tool.
**Model:** Sonnet (small, CSS only).

## In scope
1. Column headers (`thead th`, or a row with only `th`) are navy (#34495f) with white text, in the base table style.
2. Table titles (an `h2` before a table, and the matrix title in the grid) are a navy bar with white text.
3. Group and section rows stay light grey, so they stay different from the column header.

## Done-criteria
- [x] Test in `tests/test_step67_one_table_style.py`; screenshots of the grid and results pages checked; full suite passes.
- [x] SPEC v0.79; `docs/decisions.md`.
