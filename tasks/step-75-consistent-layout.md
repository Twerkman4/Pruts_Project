# Step 75: One consistent layout for every input screen

**Read first:** `CLAUDE.md`, `SPEC.md` 5.3 and 8. Asked by the owner on 15 December 2026 (layout audit in the project files: `layout-audit/layout-audit-en-plan.md`). Plan D approved on 15 December 2026, with help suggestion 4 (side panel) in a lighter form: two headings only (*What are we asking?* and *Example*) in the font and line of suggestion 3.
**Model:** Sonnet advised (templates and CSS); built in the owner's session.

## In scope (display only)
- **75a** Column headers are centred in every table. Cells keep their alignment (text left, numbers right). A matrix block names its row axis in the empty header cell.
- **75b** Input grids get a separate *Unit* column. The unit is no longer inside the value cell. A text that goes with a number in a matrix (*Kind of recovery*) sits on its own line under the row.
- **75c** A matrix is no longer a table inside the grid table: its column heads are a sub-heading row of the grid. The total row of a matrix only adds rows with the same unit: when the lines of a matrix have different units (S1-15 gross pay and paid hours), there is no total row.
- **75d** The `?` opens a side panel on the right; the grid gets narrower and does not move. The panel shows the question, its data ID and unit, *What are we asking?*, *Example*, the evidence and the row's own source and explanation. *Why do we ask this?* and *Where can you find it?* stay on the question detail screen.
- **75e** Policies, actions and targets: the list page has the stepper, *Add policy* (action, target) in the command bar, and the choice "the group has none" with its explanation saved with *Save* and *Save and close*. The edit form is split into titled blocks; the datapoint code is a small grey tag after the help text.
- **75f** Scope 3 (group): one table with status and reason per category and one *Save* / *Save and close*. Spend categories: the add row is the last row of the table. Scope 3 (entity): full width; the explanation folds open above the table; headings are not cut off.
- **75g** Group screens use the grid style: inputs are yellow cells (#FFFFCC) in a table with the columns *Data ID*, *Datapoint*, *Answer*, *Unit*, *Not applicable* and *Reason*. Add rows of group lists (key materials, key products, supplier categories, pollutants, biodiversity metrics) are the last, yellow row of their table, under the same column headers.
- **75h** No *Save* per table row (reporting periods, water stress). The phase-in *Save* is the main button. Every edit page has *Save* and *Save and close*.
- **75i** The question catalogue v1 and v2 pages open without an error.

## Not in scope
- No change to the data model, checks, calculations, rights, locking or the audit trail. The question texts *why* and *where* stay in the language file and on the detail screen.

## Done-criteria
- [x] Tests in `tests/test_step75_layout.py` and `tests/test_step75_save_pages.py` (unit column, centred headers, side panel with two headings, no mixed-unit total, Save and close on list pages, one Save on scope 3 and periods, catalogue v1/v2, entity isolation unchanged); full suite passes.
- [x] Texts in `src/locale/en.json`; SPEC v0.81; `docs/decisions.md`.
- [x] Screenshots of the changed screens in the project files.
