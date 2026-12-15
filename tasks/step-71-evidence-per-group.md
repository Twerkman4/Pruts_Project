# Step 71: Source and evidence once per group

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3. Chosen by the owner on 15 December 2026 ("Ja, bron en bewijs per groep"): evidence was asked too often.
**Model:** Opus (owner's choice).

## In scope
1. Remove the columns *Source* and *Evidence* from the rows of the grid. *Check* per row shows only *Done*, *Open* or *Error*.
2. At the bottom of each group, one line: *Source*, evidence files with *Upload file (optional)*, *Explanation*, and the check of the group.
3. The group source and explanation go to every answered row of the group, unless the row has its own (typed under `?`).
4. One file or one source on any answer of the group covers the evidence of the whole group, in the grid and in the completeness check.
5. The matrix keeps only one *Data quality* per block; source and explanation move to the group line.

## Not in scope
- Data quality stays per row (owner's choice).
- No model change: source, explanation and files stay on the answers, with the same audit trail.

## Done-criteria
- [x] Tests: `tests/test_step71_evidence_per_group.py` (group fields saved, own source kept, one source or file covers the group, open count, isolation); updated tests of steps 65, 68 and 69; full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.77; `docs/decisions.md`.
