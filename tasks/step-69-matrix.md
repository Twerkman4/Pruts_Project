# Step 69: matrix for questions with two axes

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3. Plan approved by the owner on 15 December 2026 (mockup v4, matrix A).
**Model:** Opus (owner's choice).

## In scope
1. S1_1, E5_1, E2_4 and E2_5 as a matrix: columns = first axis, rows = second axis, totals of saved values.
2. One data quality, source, explanation and evidence per block.
3. Rectangular paste and arrow keys inside the matrix.

## Done-criteria
- [x] Tests: `tests/test_step69_matrix.py` (hand-calculated totals, block details, evidence per block, isolation); full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.75; `docs/decisions.md`.
