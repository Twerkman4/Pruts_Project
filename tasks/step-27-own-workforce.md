# Step 27: own workforce, part 1 (ESRS S1-1 to S1-7)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.6, 5.7 and 5.9). First step of the plan "Plan S1 tot en met S4" (approved by the owner on 10 December 2026, with 14 decisions). Builds on steps 21, 22 and 24.
**Goal:** entities give the counts of S1-5 to S1-7 in the S1 grid; the group fills in S1-1 to S1-3, the start question on non-employees, S1-5 (e) and S1-7 (b); the tool calculates totals and percentages.

## In scope
1. Question catalogue v7: S1_1 employees per gender x contract (8 cells), S1_2 non-guaranteed hours, S1_3 permanent at the start, S1_4 permanent who left, S1_5 non-employees, S1_6 covered by collective bargaining, S1_7 at sites with workers' representatives. Per entity, whole numbers, no evidence required. S1_1 to S1_5 linked to every S1 sub-topic, S1_6 and S1_7 to S1.2.
2. S1_5 only when the group answers yes to the start question on non-employees (S1 AR 12): hidden in the grid, refused by the answer service and the question page otherwise.
3. Calculation (deterministic, exact decimals, not stored): employees in total, per gender and per contract; rate of turnover (AR 11, average = (start + end) / 2); collective bargaining coverage (AR 14); coverage by workers' representatives (AR 16); employees and coverage per country (country of the entity); countries with 50 or more employees, at most ten (paragraph 20 (b)). Counts are added first, then divided. Totals per entity, sub-consolidation and group.
4. Group: S1-1_01, S1-1_02 (three yes/no parts), S1-2_01 to S1-2_06, S1-3_01 and S1-3_02, S1-5_07 (optional), S1-7_06; policies, actions and targets as in step 22.
5. Facts and export: the S1_1 cells on S1-5_03 / S1-5_04 with UD1 gender and UD2 contract; S1_2 to S1_7 on their datapoints; calculated S1-5_01 (also per gender), S1-5_06, S1-7_01 and S1-7_05 per entity.
6. Screens: grid "Fill in (S1)", "Workforce metrics (S1-5 to S1-7)" for the group and per entity, S1 disclosures. Menu links only when S1 is material.

## Not in scope
- The EEA / non-EEA split of S1-7 (paragraphs 24 (b), 24 (c), 25 (a)): waits for the EEA list and the UN M49 regions, which the owner adds (TODO).
- S1-8 to S1-16: step 27b (part 2).
- Submitting each topic on its own: as for E3 and E5, the S1 questions are part of the entity's data request submission.

## Done-criteria
- [x] The fixture `tests/fixtures/step27_workforce.json` gives exactly the hand-calculated totals per entity and for the group.
- [x] S1_5 is only asked after the group says yes; only the group admin answers the start question.
- [x] Entity users see only their own workforce (pages and facts); they cannot see the group page.
- [x] All texts in the language file.
- [x] Full test suite passes.
