# Step 49: consolidation columns in Excel, and the Flow for more S1 balances

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.1, 5.7 and 5.9). Approved by the owner on 13 December 2026 (proposals 2 and 3 after step 48).
**Goal:** the five consolidation columns of step 48 are also in the Excel export of the group, and the Flow dimension covers more S1 balances than the permanent employees.

## In scope
1. A sheet *Accounts and dimensions* in the group Excel export: per node of the entity tree (group (cons), each sub-consolidation (cons), each entity, in tree order) and per topic, the account tree of the page with Local, Local unit, Translated (EUR), Share, Elimination and Consolidated. The same code as the page. The theme and sub-consolidation filters apply.
2. The Flow dimension for the other S1 balances (see SPEC 5.1 and 5.9, decided by the owner).

## Not in scope
- The export of one entity (no sheet). Changes to the fact layer or the calculation rules of other topics. No CTA, no eliminations.

## Done-criteria
- [ ] The Excel values match the page and the hand calculations of the step 27 and 28b fixtures (108 permanent employees, turnover 9.5% and 13.3%, B 500 GBP = 578.05 EUR).
- [ ] Flow: opening + movements = closing with hand values, per balance.
- [ ] Entity users get 403 on the group export. All texts in the language file. Full test suite passes.
