# Step 53: admin input, Explanation, emissions drilldown, moving nodes in the tree

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 4, 5.1, 5.3 and 8, step 53). Plan approved by the owner on 14 December 2026, with the recommended answers to the open questions. Last of three steps (51 to 53) of the UX plan.
**Goal:** the group admin can see and fill in what entities see, every number leads to its source, and the tree can be changed by dragging.

## In scope
1. Group admin may edit entity answers, scope 3 amounts and evidence under the same lock as the entity; submit stays with the entity manager. Audit reason *Entered by the group admin for the entity.* A note above the grid.
2. The reason column is called *Explanation* (required for estimated and not applicable, optional for measured). Shown under the result line with a link to the input, and in the export Text.
3. Energy and emissions page: *How to read these figures* (location-based, market-based, both reported, explanations, drilldown). Scope numbers per entity link to the lines of that scope.
4. Consolidation tree: drag and drop of entities and sub-consolidations, *Move to* in each row without script. Checked on the server (same group, no cycles) and logged.

## Out of scope
- New calculation rules or new fields in the data model (the Explanation uses the existing field).

## Done-criteria
- [x] Permission matrix updated: admin edits, does not submit, is locked after submission; reviewer, auditor, other entities and other tenants still refused (tests).
- [x] Audit reason for admin input; none for the entity's own people (tests).
- [x] Explanation in grid, results and export; drilldown filter and links; entity users cannot drill into another entity (tests).
- [x] Moves by admin only, same group only, no cycles, logged (tests).
- [x] All text in `src/locale/en.json`; full test suite passes.
