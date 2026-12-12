# Step 30b: substances of concern and SVHC (ESRS E2-5)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.6, 5.7 and 5.8). E2 part of the plan "Plan E2 tot en met E5". Hazard classes from the owner's file of 11 December 2026 (no external links). Builds on step 30a and on the start questions of step 27 (`datarequests.conditions`).
**Goal:** the group says which parts of E2-5 apply; entities give the weights; the tool adds them up and exports them.

## In scope
1. Three start questions in the E2 section, only when E2.4 is material: manufacturer, formulator or importer (paragraph 18), user of SVHC (paragraph 19), SVHC above 0.1% in components or articles (paragraph 20).
2. Question catalogue v11: E2_3 SoC (procured, manufactured, placed on the market, released), E2_4 SVHC per main hazard class (the same four), E2_5 SVHC used and released per main hazard class; all per entity, in kg. E2_3 and E2_4 only after "yes" to paragraph 18, E2_5 only after "yes" to paragraph 19.
3. Group texts E2-5_11 and E2-5_12 (names of SVHC) after "yes" to paragraph 20.
4. Calculation (deterministic, exact decimals, not stored): totals per kind and per hazard class, and the SVHC total over the classes.
5. Facts: E2-5_01 to _10, UD2 = hazard class for SVHC.
6. Screens: the start questions on the E2 overview; the totals on "Pollution metrics (E2-4 and E2-5)" for the group and per entity, with the draft status of the hazard classes.

## Not in scope
- Names or CAS numbers of single substances per entity.
- A check of the hazard classes against the official text (the file is a draft).

## Done-criteria
- [x] The fixture `tests/fixtures/step30b_substances.json` gives exactly the hand-calculated totals.
- [x] Entity questions follow the start questions; switched-off answers do not count.
- [x] Only the group admin answers the start questions.
- [x] Entity users see only their own substances; they cannot see the group page.
- [x] The draft status of the hazard classes is shown.
- [x] All texts in the language file.
- [x] Full test suite passes.
