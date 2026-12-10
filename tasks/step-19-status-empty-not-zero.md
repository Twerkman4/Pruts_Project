# Step 19: one status model, empty is not 0

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.3). Step 4 of the refactor plan from the architecture audit.
**Goal:** one status model with one badge on every screen, and an empty field is never counted as 0.

## In scope
1. Entity lifecycle per period: Draft, Validated, Submitted, Reviewed, Approved. Derived from existing data.
2. One badge include and one colour mapping for all statuses (entity, period, comment, scope 3 category).
3. A question with kinds is answered only when every kind has a value (0 allowed) or the question is not applicable. The slot shows how many kinds are still empty.
4. Totals without delivered lines show a dash, not 0; an explicit 0 counts as delivered. The energy mix shows when it is incomplete.

## Done-criteria
- [x] An empty kind blocks submission; an explicit 0 does not.
- [x] Lifecycle and badge are the same on data request, submission and review screens.
- [x] A total without delivered lines shows a dash.
- [x] Full test suite passes.
