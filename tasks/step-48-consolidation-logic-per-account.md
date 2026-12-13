# Step 48: consolidation logic per account, like OneStream

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.1, 5.7 and 6.3). Approved by the owner on 13 December 2026 (plan plus Flow dimension).
**Goal:** each account knows how it consolidates, which dimensions it may use, and how a node shows its numbers: Local, Translated, Share, Elimination, Consolidated.

## In scope
1. Account catalogue in the tool (versioned, not editable on screen): account type (flow, stock, ratio, text), is consolidated, is intercompany (always no), FX rate (average for money).
2. Dimension constraints per account: allowed UDs and one branch per UD, with topic defaults and account overrides. A test checks every fact.
3. A Top member per UD (Top UD1 to Top UD8) over the allowed branch.
4. Columns Local, Translated (EUR, Cornerstone rate), Share (100%), Elimination (0) and Consolidated on the Accounts and dimensions page. Not-consolidated accounts show Local only.
5. Ratios recalculated at each node with the existing calculation modules. Ratio inputs shown per kind, not added together.
6. Flow dimension for permanent employees (S1-5_03): opening (S1_3), leavers (S1_4), other movements (calculated), closing.

## Not in scope
- Changes to the fact layer, the exports or the calculation rules. No CTA (one Cornerstone rate per year). No eliminations.

## Done-criteria
- [ ] Every fact of the fixtures respects the dimension constraints.
- [ ] Translated amounts match hand calculations with the fixture rates.
- [ ] Node ratios match hand calculations (turnover, invoices within terms).
- [ ] Flow: opening + other movements - leavers = closing, with hand values.
- [ ] Entity users get 403. All texts in the language file. Full test suite passes.
