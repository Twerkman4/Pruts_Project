# Step 10: input grid per topic with Calculate

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3 and 6.4).
**Goal:** an entity fills in all questions of a topic in one grid and sees a calculation preview, so it needs few screens and always knows where it stands.

Owner decision of 10 December 2026: build the grid per topic as the next step (option a). Scope 3 amounts stay on their own screen, linked from the grid.

## In scope
1. SPEC v0.13: input grid per topic and the Calculate preview (5.3).
2. Grid per topic for one entity: profile (sites, NACE code) on top, then rows of site × question × kind with value, unit, data quality, reason and evidence status.
3. One Save for the whole grid through the existing answer service; all or nothing; errors per row.
4. Calculate: preview of scope 1 and 2 for this entity with the existing engine; per row and per scope; not stored.
5. The "energy questions" step and the entity page open the grid.

## Out of scope
- Evidence upload in the grid (stays on the screen per question).
- Scope 3 amounts in the grid, other topics, changes to calculation rules.

## Done-criteria
- [x] Only people of the entity can save; group roles read only; other entities and tenants get 403.
- [x] Locked after submission; the lock of one entity does not lock another.
- [x] Only changed cells are stored, each with one audit entry (old and new value).
- [x] One wrong cell: nothing is stored and the row shows the error.
- [x] The preview equals the hand calculation of the fixture and the lines of a calculation run, and stores nothing.
- [x] All texts English in the language file; full test suite passes.
