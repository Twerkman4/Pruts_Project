# Step 24b: key materials (ESRS E5-4)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.7 and 5.8). Part of E5 in the plan "Plan E2 tot en met E5". Owner decision, 11 December 2026: the group admin makes the list of key materials. Builds on step 24.
**Goal:** the group lists its key materials; entities give the weight and the secondary part per key material; the tool calculates the E5-4 metrics.

## In scope
1. Key-material list on the E5 section: name, short description, critical or strategic raw materials. Only the group admin, only E5, logged; locked with the E5 approval. A key material with answers cannot be removed. E5 needs at least one key material when E5.1 is material.
2. Question catalogue v6: E5_3, per entity, in tonnes, linked to E5.1. Its kinds come from the list: total weight and secondary material per key material. While the list is empty the question waits.
3. Calculation (deterministic, exact decimals, not stored): total of all key materials, weight and share per key material, secondary weight and share. Secondary above total is listed.
4. Facts: E5-4_03 and E5-4_04 per answer with UD6; E5-4_02 per entity; E5-4_01 per key material at group level.
5. Screens: "Key materials" under the E5 disclosures, "Key materials (E5-4)" for the group and per entity.

## Not in scope
- Key products: durability, repairability and designed recyclability rate (E5-5_01 to _04).

## Done-criteria
- [x] The fixture `tests/fixtures/step24b_key_materials.json` gives exactly the hand-calculated totals and shares.
- [x] Only the group admin changes the list; every change is logged; a used key material cannot be removed.
- [x] Entity users see only their own weights; they cannot see the group page or change the list.
- [x] All texts in the language file.
- [x] Full test suite passes.
