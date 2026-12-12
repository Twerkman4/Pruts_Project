# Step 34: scope 3 amounts in a grid, and the "other" category

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.7 and 6.3). Plan approved by the owner on 12 December 2026, with the proposal for "other" categories.
**Goal:** an entity enters all scope 3 amounts on one screen, and can paste them from Excel or Word.

## In scope
1. Grid on the scope 3 page: every active spend category of the group is a fixed row group, with its lines and one empty line. Columns: amount, currency, supplier country, description, label, reason.
2. Paste from Excel or Word and keyboard moves, with the same script as the input grid. Save all or nothing; clearing the amount removes the line.
3. A spend category can require a description (setting by the group admin, in the audit trail). An amount in such a category needs a description.
4. Group overview: per entity and currency, the amount and share of the categories that require a description.

## Not in scope
- Choosing a Cornerstone sector for "other" categories (the group admin does that).
- A threshold or warning on the share of "other".

## Done-criteria
- [x] Grid saves all or nothing, with the same checks, rights, lock and audit trail as one line.
- [x] Other entities and group roles cannot change the amounts.
- [x] Description required where the group says so.
- [x] Share of "other" is calculated in code with exact decimals.
- [x] All texts in the language file.
- [x] Full test suite passes.
