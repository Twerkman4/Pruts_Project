# Step 58: biogenic CO2, the paragraph 27 start question and the conditional E1-7 datapoints

**Read first:** `CLAUDE.md`, `SPEC.md` (5.5, 5.6, 6.4) and the proposal of 14 December 2026 (gap-analysis E1, rows 5 and 7). Update the SPEC first and wait for approval.
**Model:** Opus (calculation rules and the place where the result is stored). Not started: waits for the owner to start it on Opus.
**Goal:** report the datapoints that the revised ESRS requires and that are missing: ESRS26_E1-8_06 (biogenic CO2) and the conditional ESRS26_E1-7_05, _08 and _10.

## In scope
1. Group start question (E1 par. 27): operations in high climate impact sectors? Yes: the entity classifies "other fuel" as coal, other fossil or biomass (E1-7_05, _08). No: not asked.
2. Biogenic CO2 (E1-8_06): quantity × the biogenic factor from the factor file (`biogenic_per_unit` exists in the factor model). Found in `reference/factors/co2emissiefactoren-2026.extract.json`: diesel B7 0.176 kg per litre, petrol E10 0.149 kg per litre, natural gas 0 and LPG 0. There is no factor for heating oil, other fuel or biomass: "factor missing" and a TODO, never an invented factor. Shown apart from scope 1 and never added to it.
   - Design point for Opus: do not store it as an `EmissionResult` of scope 1, because `SUMMARY_KEYS` would add it to the scope 1 total. Choose between a separate result table, or a derived metric like waste and water (nothing stored) that records the factor version.
3. E1-7_10: non-renewable own energy production in MWh, from the "non-renewable" kind of step 57.

## Done-criteria
- [ ] SPEC updated and approved.
- [ ] Hand-calculated expected values; tests for rights, isolation, locking, audit trail and calculation.
- [ ] Opus review of the calculation rules done.
