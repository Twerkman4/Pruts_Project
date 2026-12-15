# Step 67: one table style in the whole tool

**Read first:** `CLAUDE.md`, `SPEC.md` 8. Plan approved by the owner on 15 December 2026 (mockup v4, section 9 of the advice).
**Model:** Opus (owner's choice).

## In scope
1. One base style for every table: same border colour on every cell, light header, rounded corners, grey section row, indented components, bold totals, figures right-aligned.
2. Remove the deviating table looks (no vertical lines, zebra rows, block shades, thick borders).
3. Result tables: total rows use `tr.total`, figure tables use `table.figures`.

## Done-criteria
- [x] Tests: `tests/test_step67_one_table_style.py`; full suite passes.
- [x] SPEC v0.73; `docs/decisions.md`.
