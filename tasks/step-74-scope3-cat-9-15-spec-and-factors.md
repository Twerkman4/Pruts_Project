# Step 74: Scope 3 categories 9 to 15, spec and factors

**Read first:** `CLAUDE.md`, `SPEC.md` 6.2 and 6.7. Plan approved by the owner on 15 December 2026, with all proposals (plan document "Plan scope 3 categorieën 9 tot 15").
**Model:** Sonnet (small: spec, factor map and status rule).

## In scope
1. SPEC: 6.2 table and status rule, new 6.7, section 9, data quality label *reported by third party* (6.1 and glossary), change log v0.80.
2. Factor map and extract `reference/factors/co2emissiefactoren-2026-downstream.*.json`: 30 freight rows (tonne-km, WTW) and 26 waste rows (tonne, NL), found by section and name.
3. Migration that loads and releases the library.
4. Every category 9 to 15 can be set to *relevant*; the overview shows the method of each category.

## Not in scope
Input grids, calculation and account tree for categories 9 to 15 (steps 75 to 80).

## Next steps (plan)
- 75: shared base and category 9 · 76: category 12 · 77: categories 13 and 14 · 78: category 11 · 79: category 10 · 80: category 15 (Opus).

## Done-criteria
- [x] `tests/test_step74_downstream_factors.py`: extract matches the source file, wrong column is refused, values copied by hand, library released, no negative waste factor, hand-calculated examples, method texts.
- [x] `tests/test_scope3.py`: categories 9 to 15 can be relevant.
- [x] Full suite passes.
- [x] SPEC v0.80; `docs/decisions.md`.
