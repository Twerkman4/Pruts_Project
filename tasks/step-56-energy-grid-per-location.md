# Step 56: energy grid per location, None of these, formula and MWh

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.3, "Energie per locatie en schatten"). Proposal approved by the owner on 14 December 2026.
**Model:** Sonnet. UI and display only; no change in calculation rules, storage, rights or the question catalogue.
**Goal:** a user who fills in E1 for one or more locations sees one block per location, can set a whole question to 0 in one click, and sees how each result is calculated.

## In scope
1. Rows of the input grid in one block per location (header row with the location name); questions for the whole entity last. The profile section stays as it was.
2. Button *None of these* for a question with several kinds: fills every empty value cell of that question at that location with 0 in the browser. Nothing is saved until *Save*; the server checks it like any other cell. Not offered when the theme is locked.
3. *Calculate* shows per row the formula `quantity unit × factor factor-unit = t CO2e` and the energy in MWh. Numbers in the notation of the user.
4. Estimating a part of the year: no new field. The entity enters the year total, label *estimated*, with an explanation (SPEC 5.3). All texts in `locale/en.json`.

## Out of scope
- Several lines per energy carrier with their own label (decided against by the owner: the estimate is based on the annual use).
- New questions, soorten or factors (steps 57 and 58).

## Done-criteria
- [x] Rows are in one block per location, entity rows last (test).
- [x] Button present per question with kinds and absent when locked (tests); saving a 0 is an explicit answer (test).
- [x] Formula and MWh in the preview match the hand calculation of `tests/fixtures/step05_emissions.json` (test); totals unchanged (test).
- [x] No change in permissions, URLs or stored data.
