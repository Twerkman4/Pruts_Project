# Step 28a: business conduct, group part (ESRS G1)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.6, 5.7 and 5.10). First step of the plan "Plan G1 Business conduct" (approved by the owner on 11 December 2026, with the proposals for all 7 open questions). Builds on steps 22 and 27c.
**Goal:** the group fills in G1 on the generic page from the catalogue and lists its supplier categories with the standard payment terms.

## In scope
1. G1 as a topic of the group disclosures: policies, actions and targets (step 22) and the G1 datapoints that the group answers. Text, except the yes/no datapoints G1-1_01, G1-1_02 and G1-2_03. G1-2_02 (conditional) is optional. Each ask counts only when its sub-topic (G1.1, G1.2, G1.3) is material.
2. `structure.from_catalogue` gets `sub_topics` and `exclude`. The entity datapoints (G1-4_01, G1-4_02, G1-5_01, G1-6_04, G1-6_05) are not on the group page.
3. List of supplier categories (G1-6_02, G1-6_03): name, standard payment terms in days, SME terms only when different. Only the group admin, only G1, logged, locked with the G1 approval. G1 needs at least one category when G1.3 is material.
4. Facts per category at group level with UD8 *Supplier category*.
5. No "leave out the whole topic": G1 has no phase-in for other undertakings (ESRS 1 paragraph 127).

## Not in scope
- Questions for entities and the calculations: step 28b.
- Limiting phase-in choices to the group's column: a later step (owner, 11 December 2026).

## Done-criteria
- [x] Every G1 datapoint has a place in the tool; conditional ones are optional.
- [x] Approval needs the asks of material sub-topics only, and a supplier category when G1.3 is material.
- [x] Only the group admin changes the page and the list; entity users and other tenants cannot open the pages.
- [x] All texts in the language file.
- [x] Full test suite passes.
