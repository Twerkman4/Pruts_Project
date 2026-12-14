# Step 59: waste lines per stream, stream list for E5-5, radioactive waste start question

**Read first:** `CLAUDE.md`, `SPEC.md` (5.8, E5 waste) and the proposal of 14 December 2026 (gap-analysis E5, rows 5 to 7). Update the SPEC first and wait for approval.
**Model:** Sonnet. Needs a new table and a migration. Not started.
**Goal:** let the entity copy the annual overview of the waste company line by line, and let the group see the streams when it writes E5-5_05.

## In scope
1. Optional lines per waste stream: name, hazardous yes or no, treatment (the seven of E5 par. 16), tonnes, explanation. The tool adds the lines up into the 14 cells (E5_1). Per entity one way only: lines or the 14 cells, so nothing is counted twice.
2. The group sees the stream names of all entities next to the text field of E5-5_05.
3. Group start question: does an entity have radioactive waste? No: the group enters one 0 with an explanation and entities are not asked E5_2. Yes: entities fill in E5_2 as today.

## Done-criteria
- [ ] SPEC updated and approved; migration; existing 14-cell answers stay valid.
- [ ] Tests: sums equal the cells, no double counting, rights, isolation, locking, audit trail, percentages as in SPEC 5.8.

## Design notes from the code reading (14 December 2026)
- Keep everything downstream unchanged (`calculations/waste.py`, consolidation, facts, export) by making the lines the source and the 14 cells of E5_1 derived answers, written through `services.save_answer` so that locking, rights and the audit trail stay as they are. A cell without lines gets an explicit 0 once the entity confirms that the list is complete (otherwise 'empty is not 0' stays true).
- E5_1 requires evidence per answer. Decide whether the annual overview is attached once to the lines page and counts for all 14 cells, or per cell as today. This is a question for the owner.
- *Other recovery* needs a short text (`text_parts`); take it from the line explanation.
- Per entity one way only: when lines exist the 14 cells are read only in the grid.
