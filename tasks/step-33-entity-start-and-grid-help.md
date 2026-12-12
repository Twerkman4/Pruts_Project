# Step 33: entity start page per theme, help in the grid, grid improvements

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3 and 5.7). Plan approved by the owner on 12 December 2026, with both open questions answered as proposed.
**Goal:** an entity user sees at once where to start, and gets help and evidence next to each row of the grid.

## In scope
1. Entity start page: one block per theme with progress (questions done of total, evidence missing), status, *Continue* to the grid, submit or reopen. One line on top with the next step and the deadline (days left or days late). The single questions per theme are folded.
2. Grid: a *Help* button per row opens a panel with the four help headings and the evidence of the row. A file can be added there once the answer is saved; the upload returns to the grid. The screen per question stays.
3. Grid: warning when leaving with unsaved changes; filter *Show only open rows* (paste and arrow keys skip hidden rows); number of open rows per block; after a failed *Save* a summary on top and the cursor on the first wrong row.

## Not in scope
- Folding per question in the grid.
- Hiding the reason column when the label does not need it (the reason also explains a 0).
- Any change in rights, locking or calculation.

## Done-criteria
- [ ] Progress, next step and deadline on the entity page are correct, also for a submitted theme.
- [ ] Help texts of every row come from the language file.
- [ ] Upload from the grid follows the same rights and lock as the screen per question, and returns to the grid.
- [ ] Other entities still get no access.
- [ ] All texts in the language file.
- [ ] Full test suite passes.
