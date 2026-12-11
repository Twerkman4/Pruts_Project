# Step 27b: own workforce, part 2 (ESRS S1-8, S1-9 and S1-11 to S1-16)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.6, 5.7 and 5.9). Second step of the plan "Plan S1 tot en met S4" (approved by the owner on 10 December 2026, with 14 decisions). Builds on step 27.
**Goal:** entities give the counts, hours and amounts of S1-9 and S1-11 to S1-16 in the S1 grid; the group gives top management, the adequate wage start question, social protection per country and the two amounts of the remuneration ratio; the tool calculates every share, rate, the gender pay gap and the ratio.

## In scope
1. Question catalogue v8: S1_8 to S1_23 per entity (see SPEC 5.9), no evidence required. Persons, cases and days are whole numbers; hours and amounts may have decimals. Amounts in the entity's local currency.
2. Start questions of the group: S1_8 only when the group says that not all employees are paid an adequate wage (AR 18); the kind `non_employee` of S1_12, S1_13, S1_15 and S1_16 only when non-employees are switched on (AR 12). Hidden in the grid, refused by the answer service, left out of the calculation and of the export otherwise.
3. Calculation (deterministic, exact decimals, not stored): shares of employees (S1-9_03 also per country, S1-11_01, S1-12_01, S1-14_01), training hours per employee, health and safety coverage, accident rate per 1,000,000 hours (total and per kind of worker), gender pay gap in EUR, sums of fatalities, accidents, ill health, days lost and incidents, fines in EUR; group: top management in % per gender, remuneration ratio. Local currency to EUR with the Cornerstone rates (SPEC 6.3).
4. Group: S1-8_01 (count per gender), switch S1-9_01 and S1-9_02, S1-10_01 to S1-10_04 (yes/no per country of the entities), S1-15_02 (two amounts). Each only when its sub-topic is material.
5. Facts and export: the answers on their datapoints with UD1 gender (S1_20) and UD2 worker type (S1_12, S1_13, S1_15, S1_16); calculated figures per entity; the group's counts, percentages and ratio. The two amounts of the ratio are not exported.
6. Screens: the workforce metrics pages for the group and per entity also show these figures.

## Not in scope
- Partial phase-ins (only non-employees, or only outside the EEA): the group admin omits a whole datapoint as in SPEC 5.6.
- The EEA split (TODO from step 27).
- S2, S3 and S4: next steps.

## Done-criteria
- [x] The fixture `tests/fixtures/step27b_conditions.json` gives exactly the hand-calculated figures per entity and for the group, also with non-employees off and with a non-EUR currency.
- [x] S1_8 and the non-employee kinds only appear after the group's answer; only the group admin answers the start questions.
- [x] Entity users see only their own figures; they cannot see the group page or the remuneration amounts.
- [x] All texts in the language file.
- [x] Full test suite passes.
