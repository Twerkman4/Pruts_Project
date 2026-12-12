# Step 38: Excel export

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.4 and 5.7). Plan approved by the owner on 12 December 2026, with openpyxl.
**Goal:** the group analyses the data in Excel without rebuilding it first.

## In scope
1. *Download Excel* on the group overviews and the entity results.
2. Sheets: Facts (as the CSV), one wide sheet per theme with group, sub-consolidation and entity rows, data quality (group only).
3. Group and sub-consolidation rows add up only summable values (inputs, emissions, energy, energy mix, water, key material weights).
4. Filters: theme and sub-consolidation. Rights as the CSV; every export in the audit trail.

## Not in scope
- Charts, formulas or formatting beyond bold headers.
- Import from Excel.

## Done-criteria
- [x] Facts sheet has the same rows as the CSV.
- [x] Subtotals are the exact sum of the entities under them; shares are not added up.
- [x] An entity gets only its own data.
- [x] All texts in the language file.
- [x] Full test suite passes.
