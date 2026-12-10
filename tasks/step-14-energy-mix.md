# Step 14: energy mix of ESRS E1-7

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.6).
**Goal:** split the energy use of a calculation run by source, as asked in ESRS E1-7, with the AIB residual mix (owner decision, 10 December 2026).

## In scope
1. SPEC v0.17.
2. Read the composition (renewable, nuclear, fossil) of each country's residual mix from Table 2 of the AIB file in `reference/factors/`.
3. Deterministic split per line: guarantees of origin are renewable; the rest of bought electricity follows the residual mix; fuels by carrier; own generation is renewable production.
4. Lines without a source (no residual mix, own supplier factor, heat, other fuel, no energy value) are listed as open with a reason.
5. Table "Energy mix (ESRS E1-7)" with datapoint IDs on the group calculation page and on the entity calculation page.
6. Datapoints E1-7 01, 02, 03, 04, 06, 07, 09 and 11 count as calculated in the coverage overview.

## Out of scope
- Coal (E1-7_05), other fossil sources (E1-7_08), non-renewable production (E1-7_10), biogenic CO2 (E1-8_06): no source yet.
- A residual mix for NL.

## Done-criteria
- [x] Expected values calculated by hand (`tests/fixtures/step14_energy_mix.json`) and matched.
- [x] Extract equals a fresh read of the official file.
- [x] Entity users see only their own mix; other entities get 403.
- [x] E1 coverage 83 of 87; the 4 left are listed in a test.
- [x] All texts in `src/locale/en.json`.
- [x] Full test suite passes.
