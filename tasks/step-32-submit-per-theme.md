# Step 32: submit per theme

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 4, 5.3 and 5.4). Plan "Plan indienen per thema", approved by the owner on 12 December 2026 with all five proposals.
**Goal:** an entity submits each theme on its own, so one theme does not wait for another.

## In scope
1. `EntitySubmission` per entity, period and theme; migration that keeps existing submissions for every theme.
2. Submit per theme by the entity manager, only when the theme and the profile are complete.
3. Lock per theme on the server for answers, evidence and the grid; the profile is locked while any theme is submitted.
4. Reopen per theme by the group admin, with a reason; a reviewed entity goes back to in review.
5. Entity status Submitted when every theme is submitted; review, progress page, step bar, calculation run and approval on the new conditions.
6. Entity page with one row per theme (status, submit, reopen); a locked section badge in the grid.

## Not in scope
- A "reopen all" button.
- Review status per theme.

## Done-criteria
- [x] A submitted theme locks its answers and evidence, not other themes; the profile locks with the first theme.
- [x] Only the entity manager submits; only the group admin reopens, with a reason in the audit trail.
- [x] Other entities are not affected and cannot submit or reopen.
- [x] Existing submissions move to every theme.
- [x] All texts in the language file.
- [x] Full test suite passes.
