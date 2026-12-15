# Step 64: sheet-like grid, evidence per row, scope help, supplier factor source, own generation split (review cluster E)

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3 and 5.5. Plan approved by the owner on 15 December 2026 (review point 11;
decision Q1: the entity-specific factor is for market-based scope 2 only, needs a source and version, falls back to
the standard factor).
**Model:** Opus (calculation rule for own use and production); the screen work alone would fit Sonnet.

## In scope
1. Input grid like a sheet (CSS only), shade per question block, kinds indented, subtotal per unit of the saved values
   under a question with several kinds (E1_7, E1_8 and others). Display only, exact decimals.
2. Evidence column per row: open (`evidence_file`, read right, logged), upload, replace (`evidence_replace`, edit right,
   both steps logged), source reference (`Answer.source`, migration 0021, logged).
3. Scope 1 and scope 2 explanation above the E1 table.
4. Catalogue v14 (migration 0020): E1_9 needs a source and version; E1_13 fed into the grid. Engine: own use = E1_6 − E1_13
   (consumption), production = E1_6 (E1-7_11); E1_13 > E1_6 gives status `exported_exceeds` (migration calculations 0005).

## Done-criteria
- [x] Tests: `tests/test_step64_grid_evidence_energy.py` (hand values, entity isolation, read and edit rights).
- [x] Fixture `step05_emissions.json`: the supplier factor has a source.
- [x] Texts in `src/locale/en.json`; SPEC v0.70.

## Still open
- An E1_9 answer saved before v14 without a source becomes open after the data request moves to v14.
