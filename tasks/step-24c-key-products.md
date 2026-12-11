# Step 24c: key products (ESRS E5 paragraph 15)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.7 and 5.8). Last part of E5 in the plan "Plan E2 tot en met E5". Owner choice, 11 December 2026: build the key products before E2. Builds on steps 24 and 24b.
**Goal:** the group lists its key products with durability and repairability, and the tool calculates the designed recyclability rates of each product and its packaging.

## In scope
1. Key-product list on the E5 section: name, expected durability (E5-5_01), repairability (E5-5_02), weight of one product and its part designed to be recycled, and the same for the packaging (both empty when there is no packaging). Only the group admin, only E5, logged; locked with the E5 approval. E5 needs at least one key product when E5.2 is material.
2. Calculation (deterministic, exact decimals, not stored): designed recyclability rate = recyclable weight / weight x 100, half up to 0.1, for the product (E5-5_03) and its packaging (E5-5_04). A recyclable part above its weight is refused.
3. Facts at group level per key product with UD6: the two texts and the two rates.
4. Screen: "Key products" under the E5 disclosures.
5. E5-1 start question (owner, 11 December 2026): yes/no first; E5-1_01 is asked only for yes.

## Not in scope
- Entity input for key products (the group knows its products).

## Done-criteria
- [x] The fixture `tests/fixtures/step24c_key_products.json` gives exactly the hand-calculated rates.
- [x] Only the group admin changes the list; every change is logged; wrong weights are refused.
- [x] Entity users cannot open the page and get no key-product facts.
- [x] All texts in the language file.
- [x] Full test suite passes.
