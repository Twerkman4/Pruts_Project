# Step 05: emission calculation scope 1 and 2

**Read first:** `CLAUDE.md` and `SPEC.md` (especially sections 3, 6.1 and 6.4).
**Goal:** turn the energy answers from step 04 into tonnes CO2e (scope 1, scope 2 location-based and market-based) and MWh, with deterministic code and official factors.

Plan approved by the owner on 9 December 2026 (document "Step 05: emissieberekening scope 1 en 2", including the answers to the seven open questions).

## In scope
1. Factor libraries from `reference/factors/`: CO2emissiefactoren.nl 2026 and AIB European Residual Mixes 2025. Source files unchanged, a map file per source, an extract checked against the source by a test. Read-only after release.
2. Question catalogue v2 with E9 (supplier emission factor). Updating a running data request moves it to v2.
3. Engine without database: scope 1 (stationary, mobile, fugitive), scope 2 location-based and market-based (guarantees of origin, supplier factor, residual mix), energy in MWh.
4. Calculation run by the group admin; runs and results cannot change.
5. Screens: group overview (totals, per entity, lines without result, all runs) and entity results with origin per line.

## Out of scope
- Scope 3 and spend-based (Cornerstone).
- Factors for countries outside the two sources (TODO, shown as "factor missing").
- Well-to-tank emissions, report export, review flow.

## Done-criteria
- [x] Spec v0.7 with section 6.4.
- [x] Extracts match the official files; released libraries cannot change.
- [x] Hand-calculated results in `tests/fixtures/step05_emissions.json` match to the last decimal (lines, totals, energy).
- [x] Location-based and market-based side by side; guarantees above purchase give a message; no double counting.
- [x] Missing factor or wrong unit: no result, a clear message.
- [x] Only the group admin runs a calculation; entities see only their own results (403 otherwise).
- [x] Every run in the audit trail; results append-only; all texts in the language file; full test suite passes.
