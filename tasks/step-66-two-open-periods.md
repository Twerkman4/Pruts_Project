# Step 66: two periods open at the same time

**Read first:** `CLAUDE.md`, `SPEC.md` 5.11. Plan approved by the owner on 15 December 2026 (thread "Vergelijk Excel-formats met invulschermen", section 8 of the advice).
**Model:** Opus (owner's choice).

## In scope
1. At most two open periods per group; a third is refused with a message.
2. Top bar: the period choice is marked when two periods are open. The input grid and the scope 3 grid name the period.

## Out of scope
- Entering comparative figures in the grid of the new period (owner: not wanted).

## Done-criteria
- [x] Tests: `tests/test_step66_two_open_periods.py` (two open, third refused, rights, audit trail, isolation and locks per period); full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.72; `docs/decisions.md`.
