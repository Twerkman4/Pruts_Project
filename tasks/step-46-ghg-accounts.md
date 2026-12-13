# Step 46: GHG accounts like OneStream

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.1, 5.7 and 6.6). Approved by the owner on 13 December 2026.
**Goal:** the group sees how each GHG total is built up, from the sources and spend categories to the total.

## In scope
1. An account tree on the emissions page: scope 1, scope 2 location-based, scope 2 market-based and scope 3 (categories, then spend categories), with two totals on top. Expand and collapse.
2. Each parent is the sum of its children; only lines with status ok count; open lines per account; a dash, never 0, when there is no ok line.
3. A choice of node of the entity tree: group (cons), sub-consolidation (cons) or entity. Group roles only.
4. A sheet "GHG accounts" in the group Excel export: a row per account, a column per node of the entity tree.

## Not in scope
- Account trees for energy, water, waste, S1 and G1.

## Done-criteria
- [ ] The scope 1 total and the location-based total match the hand calculation of the step 05 fixture.
- [ ] Parents equal the sum of their children; an entity node shows only that entity.
- [ ] Entity users cannot open the page. All texts in the language file. Full test suite passes.
