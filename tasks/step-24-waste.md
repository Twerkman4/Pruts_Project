# Step 24: waste (ESRS E5)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.6, 5.7 and 5.8). Second topic of the plan "Plan E2 tot en met E5" (approved by the owner on 10 December 2026). Builds on steps 21 to 23.
**Goal:** entities give their waste per hazardousness and treatment in the E5 grid; the tool calculates the E5-5 waste metrics; the group fills in E5-1 and the waste streams.

## In scope
1. Question catalogue v5: E5_1 waste of the own operations, per entity, in tonnes, 14 cells (hazardous / non-hazardous x preparation for reuse, recycling, other recovery, incineration, landfill, other disposal, destination unknown); evidence required; a short text for other recovery. E5_2 radioactive waste, per entity, in kg. Linked to sub-topic E5.3.
2. Calculation (deterministic, exact decimals, not stored): total waste; shares diverted, disposal and unknown of the total, also per hazardousness and per treatment, each rounded half up to 0.1. Entities with fewer than 14 cells are listed. Totals per entity, sub-consolidation and group.
3. Group: E5-1_01 and E5-5_05 as text; policies, actions and targets as in step 22.
4. Facts and export: the cells on E5-5_06 with UD2 and UD7; E5_2 on E5-5_10; shares per entity on E5-5_07 to E5-5_09.
5. Screens: grid "Fill in (E5)", "Waste metrics (E5-5)" for the group and per entity. Menu links only when E5 is material.

## Not in scope
- Key materials and key products (E5-4, E5-5_01 to _04): waits for the owner's decision on who makes the list of key materials (UD6).
- Submitting each topic on its own (separate step).
- Waste to other group entities (owner: not counted).

## Done-criteria
- [x] The fixture `tests/fixtures/step24_waste.json` gives exactly the hand-calculated totals and shares per entity and for the group.
- [x] Other recovery cannot be saved without a short text.
- [x] Entity users see only their own waste (pages and facts); they cannot see the group page.
- [x] All texts in the language file.
- [x] Full test suite passes.
