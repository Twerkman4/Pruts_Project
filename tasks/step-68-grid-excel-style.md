# Step 68: input grid in the style of the Excel formats

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3. Plan approved by the owner on 15 December 2026 (mockup v4, sections 7 to 9 of the advice).
**Model:** Opus (owner's choice).

## In scope
1. Columns Data ID, Question, Value, previous period, Data quality, Source, Evidence, Check.
2. Yellow input cells, instruction line per group, kinds indented under a question heading, bold subtotal.
3. Data quality empty until answered; explanation in the help row.
4. A source reference counts as evidence.
5. Question list download in the new paste order.

## Done-criteria
- [x] Tests: `tests/test_step68_grid_excel_style.py`, updated tests of steps 35, 64 and 65; full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.74; `docs/decisions.md`.
