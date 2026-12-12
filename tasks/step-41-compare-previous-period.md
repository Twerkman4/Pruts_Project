# Step 41: compare with the previous period

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.7 and 5.11). Plan "Plan vergelijken met vorig jaar", approved by the owner on 12 December 2026 with all five proposals.
**Goal:** the group sees at a glance how each number changed since last year.

## In scope
1. A comparison service on the fact layer: numeric facts of both periods, summed per datapoint, unit, source and user-defined dimensions, for the group, a sub-consolidation or one entity.
2. Difference = current - previous; change % = (current - previous) / previous x 100, half up to 0.1. A missing side or a previous 0 shows a dash, never 0. List members match by name.
3. Emissions and energy from the approved run of each period; else the latest run, labelled "not approved".
4. A group page "Compare with previous period" with a topic and scope filter, for the group admin, the group reviewer and the auditor. A CSV download of the same table, logged in the audit trail.
5. A read-only "Previous period" column in the entity grid, and last year's total per spend category and currency on the scope 3 screen; an entity sees only its own values (checked on the server for both periods).

## Not in scope
- Flags for large changes (SPEC section 9).
- Pre-filling numbers.
- An Excel export.

## Done-criteria
- [x] Differences and percentages match the hand calculation in `tests/fixtures/step41_compare.json`.
- [x] Entity users cannot open the page or the CSV; an entity sees no previous value of another entity.
- [x] All texts in the language file.
- [x] Full test suite passes.
