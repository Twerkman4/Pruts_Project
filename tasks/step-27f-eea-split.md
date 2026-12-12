# Step 27f: EEA split of S1-7

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.9). Finishes the TODO of step 27. The owner supplied the EEA list as an Excel file on 11 December 2026 and prefers no external links.

## In scope
1. The owner's Excel file unchanged in `reference/lists/`, an extract with the 30 EEA countries (`reference/tools/build_eea_list.py`) and `calculations/eea.py`.
2. S1-7 paragraph 24 (b): yes/no for a collective bargaining agreement in the EEA (S1-7_02) and the coverage per EEA country with significant employment (S1-7_03); 24 (c): coverage outside the EEA (S1-7_04) per region that the group admin gives each non-EEA country in the S1 section (owner decision, 11 December 2026; page "Regions outside the EEA", logged, needed for approval when S1.2 is material); 25 (a): workers' representatives per such EEA country (S1-7_05).
3. Facts: S1-7_03 or S1-7_04 per entity by its country, S1-7_05 only in the EEA, S1-7_02 for the group. The workforce pages show the EEA column and the two group figures.

## Not in scope
- A fixed region list (UN M49): the owner chose regions by the group admin.

## Done-criteria
- [x] The extract equals the owner's Excel file (test).
- [x] The split matches the hand-calculated fixture of step 27, also with an entity outside the EEA.
- [x] Entity users and other tenants cannot see the group figures.
- [x] All texts in the language file.
- [x] Full test suite passes.
