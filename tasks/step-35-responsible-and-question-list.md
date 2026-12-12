# Step 35: responsible name per question and the question list in Excel

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.3). Plan approved by the owner on 12 December 2026: one user per entity, a name per question, and an export to share inside the entity.
**Goal:** the entity user can share the questions inside the company and paste the answers back.

## In scope
1. A responsible name per question and entity (free text, not a user account), on the start page, with the audit trail.
2. Download of the question list as .xlsx: one sheet per theme, rows in the order of the grid, with question, site, kind, unit, responsible, help texts and the columns value, text, label, reason (same order as the grid, to paste back).
3. Rights: only users of the entity change names; group roles read. The export follows the rights and is logged.

## Not in scope
- Assigning questions to user accounts (owner decision: one user per entity).
- Importing the Excel file (the user pastes in the grid).

## Done-criteria
- [x] Names are saved and logged; other entities cannot read or change them.
- [x] The export has the rows of the grid in the same order and the same column order to paste back.
- [x] All texts in the language file.
- [x] Full test suite passes.
