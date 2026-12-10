# Step 17: consolidation service and one source for energy totals

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.1). Step 2 of the refactor plan from the architecture audit.
**Goal:** totals per entity, sub-consolidation and group are made by one service, not in a screen; energy totals have one source.

## In scope
1. `calculations/consolidation.py`: `totals()` and `per_structure()` (moved from the view). Subsidiaries count for 100%; the ownership share is not applied (owner decision, SPEC 5.1).
2. `energy_summary` takes its total and renewable part from the E1-7 energy mix, so the summary and the mix show the same numbers.
3. The per-line column on the entity page says what it holds: renewable by guarantees of origin or own generation.

## Done-criteria
- [x] Sub-consolidation totals equal the sum of their entities (test, via the service).
- [x] Summary and mix give the same total and renewable energy (test, hand-calculated values).
- [x] Full test suite passes.
