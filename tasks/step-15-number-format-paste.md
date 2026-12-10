# Step 15: number format per user and paste from Excel

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.7).
**Goal:** every user reads and types numbers in one fixed notation, and can paste a block of cells from Excel into the input grid.

## In scope
1. SPEC v0.18.
2. Setting per user in the top bar: *1.234,56* (default) or *1,234.56*. Logged in the audit trail.
3. One module (`core/numbers.py`) reads and shows numbers. Text outside the chosen notation is refused, never guessed. Services and stored values stay exact decimals.
4. All number inputs (grid, question page, scope 3 amounts, group answers, E1 disclosures) and number displays use the notation.
5. Paste from Excel in the grid: a block of cells fills value, text, label and reason from the cell where the cursor is. Nothing is saved until *Save*; the server checks all and saves all or nothing.
6. *Save* and *Save and calculate* also in the command bar at the top.

## Out of scope
- Dimensions UD1–UD8 (step 16) and the CSV export (step 17).

## Done-criteria
- [x] Parse and show tests for both notations; wrong notation gives an error and saves nothing.
- [x] Setting: logged, safe redirect, POST only, login needed.
- [x] Grid reads and shows the notation of each user.
- [x] Paste checked in a real browser (Chromium): 2 rows × 4 columns pasted and saved.
- [x] All texts in `src/locale/en.json`.
- [x] Full test suite passes.
