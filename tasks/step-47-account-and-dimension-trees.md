# Step 47: account and dimension trees like OneStream

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.1, 5.7 and 6.6). Approved by the owner on 13 December 2026.
**Goal:** every number rolls up like in OneStream: accounts to their parent accounts, and each dimension member to its total.

## In scope
1. Account tree per topic: disclosure requirements as headers, accounts (datapoints) under them, parent accounts as the sum of their children where the ESRS builds them up (SPEC 5.1).
2. A tree with totals for UD1 to UD7 (no total for pollutants and supplier categories).
3. Only summable facts add up; other values only where there is one value.
4. A group page "Accounts and dimensions": topic and entity node to choose, expand and collapse. Group roles only.

## Not in scope
- Changes to the fact layer, the exports or the calculation rules.

## Done-criteria
- [ ] Gender totals, contract totals and the UD7 groups match hand sums of the fixture.
- [ ] Parent accounts equal the sum of their children (or show their own stored facts).
- [ ] Entity users get 403. All texts in the language file. Full test suite passes.
