# Step 57: electricity line, guarantees of origin, cooling, own generation in two kinds

**Read first:** `CLAUDE.md`, `SPEC.md` (5.3, 5.6, 6.4) and the proposal of 14 December 2026 (gap-analysis E1, rows 3, 6, 8, 9). Update the SPEC first (sections 5.6 and 6.4 and the change log) and wait for the owner to approve the text.
**Model:** Opus (catalogue v12, data migration of E1_6 and the scope 2 rules). Not started: waits for the owner to start it on Opus.
**Goal:** one clear electricity line per location instead of three separate questions, and the missing energy kinds of ESRS E1-7.

## In scope
1. Electricity line per location: bought (kWh), of which with guarantees of origin (kWh), country of the guarantees, optional supplier factor. Today these are E1_1, E1_2 and E1_9. Question keys stay; the screen shows them as one line. Catalogue v12; running requests move over and answers stay.
2. Guarantees of origin: country and a tick "cancelled for this period". Show a warning (no block) when the country is outside the EU or EEA (the list `reference/lists/eea-countries-2026-12-11.json`). The check that a guarantee is from the same market and period follows the Scope 2 Guidance; the tool records, it does not verify.
3. E1_5 becomes *Heat, steam or cooling bought* with two kinds (E1 par. 27 e). A cooling factor is **not** invented: if `reference/factors/` has none, the result is "factor missing" and a TODO is recorded.
4. E1_6 *Electricity made on site* gets two kinds: renewable and non-renewable (feeds E1-7_10 in step 58).

## Open questions for the owner before the build
- Source for the split fossil / nuclear / renewable of Dutch grid electricity (E1-7_02 to _04). Until a source is approved it stays an open line.
- Whether a guarantee from outside the EU or EEA only warns or also blocks (proposal: warns).

## Done-criteria
- [ ] SPEC updated and approved; catalogue v12 loaded; answers kept.
- [ ] Hand-calculated expected values for market-based and location-based scope 2 in `tests/fixtures/`; tests pass, including entity isolation, locking and audit trail.
- [ ] Opus review of the scope 2 rules done.
