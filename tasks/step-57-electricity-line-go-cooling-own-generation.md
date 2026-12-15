# Step 57: electricity line, guarantees of origin, cooling, own generation in two kinds

**Read first:** `CLAUDE.md`, `SPEC.md` (5.3, 5.6, 6.4) and the proposal of 14 December 2026 (gap-analysis E1, rows 3, 6, 8, 9). Update the SPEC first (sections 5.6 and 6.4 and the change log) and wait for the owner to approve the text.
**Model:** Opus. Built on 14 December 2026 with new question keys instead of new kinds, so no answer had to be migrated.
**Goal:** one clear electricity line per location instead of three separate questions, and the missing energy kinds of ESRS E1-7.

## In scope
1. Electricity line per location: bought (kWh), of which with guarantees of origin (kWh), country of the guarantees, optional supplier factor. Today these are E1_1, E1_2 and E1_9. Question keys stay; the screen shows them as one line. Catalogue v12; running requests move over and answers stay.
2. Guarantees of origin: country and a tick "cancelled for this period". Show a warning (no block) when the country is outside the EU or EEA (the list `reference/lists/eea-countries-2026-12-11.json`). The check that a guarantee is from the same market and period follows the Scope 2 Guidance; the tool records, it does not verify.
3. E1_5 becomes *Heat, steam or cooling bought* with two kinds (E1 par. 27 e). A cooling factor is **not** invented: if `reference/factors/` has none, the result is "factor missing" and a TODO is recorded.
4. E1_6 *Electricity made on site* gets two kinds: renewable and non-renewable (feeds E1-7_10 in step 58).

## Open questions for the owner before the build
- Source for the split fossil / nuclear / renewable of Dutch grid electricity (E1-7_02 to _04). Until a source is approved it stays an open line.
- Whether a guarantee from outside the EU or EEA only warns or also blocks (proposal: warns).

## As built
- New keys E1_10 (cooling, GJ), E1_11 (non-renewable own electricity, kWh) and E1_12 (country of the guarantees, ISO code). E1_5 and E1_6 keep their meaning, so existing answers need no migration.
- The tick "cancelled for this period" is not a separate field: the help text asks for it and the guarantees statement is already required evidence on E1_2.
- The scope 2 rules did not change: the country is recorded and warned on, not used in the calculation.

## Done-criteria
- [x] SPEC 6.4 and 5.6 updated (v0.64); catalogue v12 loaded; answers kept (update test).
- [x] Hand-calculated values in `tests/test_energy_v12.py`: cooling 120 GJ / 3.6 = 33.333 MWh, factor missing; non-renewable production 48,000 kWh = 48 MWh, not in consumption; country validation and the warning.
- [ ] Open: the source for the split of Dutch grid electricity (E1-7_02 to _04) is still for the owner.
