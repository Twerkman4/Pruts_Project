# Step 70: Save also calculates

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3. Plan approved by the owner on 15 December 2026 (no live values; Save calculates; the button Save and calculate goes).
**Model:** Opus (owner's choice).

## In scope
1. E1 grid: columns MWh and t CO2e per row and the preview totals, always, from saved answers.
2. S1 and E5 grids: the summary of the entity under the grid.
3. Remove *Save and calculate* and *Calculate*.

## Done-criteria
- [x] Tests: `tests/test_step70_calculated_on_save.py` (hand-calculated values, nothing stored, isolation); full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.76; `docs/decisions.md`.
