# Step 28b: business conduct, entity part and calculations (ESRS G1-4 to G1-6)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.7, 5.9 and 5.10). Second step of the plan "Plan G1 Business conduct" (approved by the owner on 11 December 2026). Builds on step 28a and on the currency conversion of step 27b.
**Goal:** entities give five counts and amounts for G1; the tool calculates the group's G1 metrics and exports them.

## In scope
1. Question catalogue v9 = v8 plus G1_1 to G1_5 (grid *Fill in (G1)*): G1_1 convictions and sanctions (G1.1), G1_2 fines in local currency (G1.1), G1_3 political contributions in local currency per type of recipient (G1.2), G1_4 supplier invoices paid, all and within standard terms (G1.3), G1_5 outstanding legal proceedings for late payment (G1.3). Counts are whole numbers; 0 must be explicit.
2. Calculation (deterministic, exact decimals, not stored), per entity, sub-consolidation and group: totals of G1_1 and G1_5; fines and political contributions in EUR (Cornerstone rates, to cents), contributions also per country and per type of recipient; percentage of invoices paid within standard terms = within / all x 100 on the number of invoices, half up to 0.1. Errors and incomplete entities are listed.
3. Facts: the answers on G1-4_01, G1-4_02, G1-5_01 (UD2 = type of recipient), G1-6_04 and G1-6_05; the calculated EUR amounts and the percentage per entity.
4. Screens: "Business conduct metrics" for the group (menu under G1) and per entity.

## Not in scope
- An entity-specific metric for late payment to SMEs (G1 AR 10).

## Done-criteria
- [x] The fixture `tests/fixtures/step28b_business_conduct.json` gives exactly the hand-calculated values.
- [x] Entity users answer and see only their own entity; answers are locked after submission and logged.
- [x] All texts in the language file.
- [x] Full test suite passes.
