# Step 72: Calmer E1-7 / E1-8 grid (look and feel only)

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3. Asked by the owner on 15 December 2026: improve only the look and feel of the energy and emissions grid.
**Model:** Opus (owner's choice).

## In scope
1. Rows high enough for two calculated lines (*Location* and *Market*); nothing is cut off.
2. A text that goes with a number (supplier name, source and version of a factor) gets its own line under the row; the *Value* column holds only the number and its unit.
3. *MWh* and *t CO2e* with two decimals in the user's number format; the formula tooltip keeps three.
4. *None of these* sits in the question heading, above the values.
5. Subtotals and the group fields (*Source*, *Evidence*, *Explanation*) follow the columns; the group fields are framed.

## Not in scope
- No change to saving, checks, calculation or rights.

## Done-criteria
- [x] Tests: `tests/test_step72_calm_e1_grid.py` (text line saves, heading button, two decimals, columns in totals and group fields, isolation); updated MWh assertions in `test_grid` and `test_step70`; full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.78; `docs/decisions.md`.
