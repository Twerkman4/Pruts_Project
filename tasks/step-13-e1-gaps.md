# Step 13: close the E1 gaps (E1-6, E1-8, E1-9 to E1-11)

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.6).
**Goal:** every E1 datapoint has a place in the tool, except the energy mix split of E1-7 (step 14) and biogenic CO2 (no source yet).

## In scope
1. SPEC v0.16.
2. E1-6 values by scope and intensity: covered by the target screen (mapping only).
3. Page "Other E1 disclosures (E1-8 to E1-11)" for the group admin: E1-8 % of scope 1 under EU ETS, E1-9, E1-10, E1-11; value in a fixed unit, text, or not applicable with reason; time horizons where the list says "shall".
4. These answers are needed for the E1 approval (unless left out by phase-in), stored in the approval record and locked after it.

## Done-criteria
- [x] Exact decimals only; percent at most 100; reason for not applicable; all or nothing on the page.
- [x] Only the group admin edits; readers read; entity users and other tenants get 403.
- [x] Every change in the audit trail.
- [x] E1 coverage 78 of 87; the 9 left are listed in a test.
- [x] Full test suite passes.
