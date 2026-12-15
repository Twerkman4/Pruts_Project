# Step 65: entity stage plan in the sidebar and a compact input grid

**Read first:** `CLAUDE.md` and `SPEC.md` (5.3 and 8). Plan approved by the owner on 15 December 2026 (tabs per location, no Excel upload for now, entity-level questions stay visible, open points before *Submit* are allowed as for the group in step 62, scope 3 grid unchanged).
**Model:** Sonnet (screen work, no new calculation or rights logic).

## In scope
1. Entity sidebar as a stage plan: Overview, 1 Profile and sites (marked *Start here* while open), one numbered stage per theme in ESRS order (the input grid, then scope 3 and results of that theme), then Review. Each stage shows "n open" or a tick. No duplicate links.
2. The entity step bar above the content is removed. The group step bar is unchanged.
3. A theme grid holds only the questions of that theme. When the profile is open, one line links to step 1.
4. A site-level theme without sites shows one empty state with the button *Go to Step 1: Add sites*.
5. Grid: tabs per location (and *Whole entity*), accordion groups with a progress counter, columns Question (with a `?` icon for help), Value (unit as suffix), Data quality, Explanation, Evidence. The columns *For* and *Unit* are gone. Paste, arrow keys, *Show only open rows* and the Save buttons work as before; hidden tabs and closed groups are skipped by paste and arrow keys.

## Out of scope
- Excel upload (decision of the owner). Download and paste stay.
- Scope 3 grid layout. Submit buttons stay on the Overview page.

## Done-criteria
- [x] Tests: `tests/test_step65_entity_stage_plan_grid.py`; full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.71; `docs/decisions.md`.
