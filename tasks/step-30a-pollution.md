# Step 30a: pollution, pollutants and microplastics (ESRS E2-4)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.7 and 5.8). E2 part of the plan "Plan E2 tot en met E5". Reference files from the owner, 11 December 2026 (no external links, owner's wish). Builds on step 24b (group lists as kinds).
**Goal:** the group lists its material pollutants per medium; entities give the amount per site; the tool adds them up and exports them.

## In scope
1. Reference: `reference/E2_IEPR_Annex_II_DRAFT.xlsx` and `reference/E2_SVHC_hazard_classes.xlsx` unchanged, with JSON built by `reference/tools/build_e2_lists.py`. Status draft_unverified is kept and shown.
2. Pollutant list on the E2 section: per medium (air, water, soil) from Annex II or the group's own. Only the group admin, only E2, only material media, logged, locked with the E2 approval; a used pollutant cannot be removed; each material medium needs at least one pollutant before approval.
3. Question catalogue v10: E2_1 per site, kg, kinds from the list; E2_2 primary microplastics per entity (used, released), kg.
4. Calculation (deterministic, exact decimals, not stored): totals per pollutant and microplastics kind.
5. Facts: E2-4_01 to _03 by medium with UD2 = pollutant; E2-4_04 and _05.
6. Screens: "Material pollutants" under the E2 disclosures, "Pollution metrics (E2-4)" for the group and per entity.

## Not in scope
- Substances of concern and SVHC (E2-5): step 30b.
- The Annex II thresholds.

## Done-criteria
- [x] The fixture `tests/fixtures/step30a_pollution.json` gives exactly the hand-calculated totals.
- [x] Only the group admin changes the list; every change is logged; wrong pollutants are refused.
- [x] Entity users see only their own pollution; they cannot see the group page or the list.
- [x] The draft status of the reference is shown on the screens.
- [x] All texts in the language file.
- [x] Full test suite passes.
