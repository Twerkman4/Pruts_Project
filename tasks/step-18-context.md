# Step 18: one period context in the top bar

**Read first:** `CLAUDE.md` and `SPEC.md` (section 8). Step 3 of the refactor plan from the architecture audit.
**Goal:** the user chooses the period once, in the top bar; every module shows that period.

## In scope
1. Period choice in the top bar, per group, kept in the session. Open and closed periods can be chosen; draft periods not. A closed period is read only: the access rules refuse every change.
2. `access.policy.current_period()` returns the chosen period, so all modules follow it without own selectors. The local period lists on the DMA and E1 disclosures pages are removed.
3. Scenario shown in the top bar: *Actual* (the only scenario, SPEC 5.7).

## Done-criteria
- [x] The chosen period holds on calculation, DMA, disclosures and datapoint pages.
- [x] Changes in a closed period are refused.
- [x] No choice in a group without a role, or of a period of another group, or of a draft period; POST only; safe redirect.
- [x] Full test suite passes.
