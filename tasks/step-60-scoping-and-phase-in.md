# Step 60: scoping status, phase-in until a financial year, missing datapoints (review cluster A)

**Read first:** `CLAUDE.md`, `SPEC.md` 5.6 and 5.12. Plan approved by the owner on 15 December 2026 (review points 4 and 5).
**Model:** Opus (rights, audit trail, scoping logic).

## Audit of the datapoints (point 4)
- The catalogue in `reference/esrs-datapoints-2026-1563.json` holds all 359 datapoints of the EFRAG list (same sha256 as the
  file in the project files). Nothing was missing in the catalogue itself.
- The overview (BP-2 page) used only a hand-made list to say where the tool holds a datapoint. It missed 34 datapoints that
  the tool does hold through the entity grids and their calculations: E2-4, E2-5, E3-4, E5-4 and E5-5. Now the facts layer
  (`facts.mapping.all_datapoints`) is used as well.
- Really missing and added: BP-2 (9 datapoints, the use of phase-ins), GDR-P_04 (stakeholder interests in social policies),
  GDR-P_05 and GDR-P_06 (an overarching human rights policy).
- Still not in the tool, by decision: SBM-1 to SBM-3 (SPEC 9). Not yet in the tool: GDR-M (the group's own entity-specific
  metrics); a later step if the owner wants it.

## In scope
1. Scoping status per datapoint, derived (nothing stored): entity level, group level only, excluded (phase-in), not in this
   tool, not yet in the tool. Shown on the overview and on each topic page with a legend.
2. An excluded datapoint is no longer asked from the entities: a question whose datapoints are all left out disappears from
   the grid and does not count for completeness (`datarequests.conditions`). Answers stay.
3. First reporting year next to the phase-in column; the tool shows *Phase-in until FY …* and blocks an ended phase-in.
4. BP-2 and GDR-P_04 to _06 as above.

## Not in scope
- Central entry at group level of data that entities deliver today (owner decision, 15 December 2026).
- Partial phase-ins (only the non-employees part): the whole datapoint is left out, as before.

## Done-criteria
- [x] SPEC updated (v0.66), migration for the first reporting year and the policy field.
- [x] Tests: `tests/test_step60_scoping.py` (parsing, coverage, statuses, ended phase-in, entity question switched off,
      BP-2, GDR-P, screens, rights). Existing tests updated where the change is intended.
- [x] All texts in `src/locale/en.json`.
