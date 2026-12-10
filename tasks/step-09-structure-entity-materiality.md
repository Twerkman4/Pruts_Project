# Step 09: consolidation tree and materiality per entity

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.1, 5.2, 5.3 and 6.3).
**Goal:** the group can model its sub-consolidations and decide for which entities a material sub-topic applies, so each entity gets only its own questions.

Owner decisions of 10 December 2026, after comparing the full CSRD workflow with the tool (document "Wensen versus huidige tool: verschillenanalyse"): materiality per entity yes; consolidation tree as in a consolidation tool yes; scoring stays per sub-topic; status per entity is enough, as long as the entity can see where it stands; value chain, plausibility checks and an audit dossier export later; ESRS 2 and the other topics later.

## In scope
1. SPEC v0.12 with these decisions.
2. Sub-consolidations (any depth) and the entity's sub-consolidation; admin screen; audit trail.
3. "Applies to" per material sub-topic: all entities (default) or chosen sub-consolidations and entities. Locked with the DMA approval and stored in the approval record.
4. Data request: an entity sees and answers only questions that apply to it; completeness counts only those.
5. Emission results per sub-consolidation (sum of the entities under it).
6. Step bar for an entity: energy questions, scope 3 amounts, submitted, reviewed.
7. Clearer intercompany instruction for scope 3 amounts.

## Out of scope
- One input grid per topic with a Calculate button for entities (owner to decide: next step or not).
- DMA per entity or per sub-consolidation, value chain, plausibility checks, audit dossier export, other topics.

## Done-criteria
- [x] Only the group admin changes the tree and the "applies to" choice; other roles and other tenants get 403.
- [x] No cycles and no units or entities from another group.
- [x] Default behaviour unchanged: every entity gets every question.
- [x] An entity outside the scope gets only the questions that are always needed, cannot answer the others (refused in the service, 404 on screen) and can still be complete.
- [x] A sub-consolidation covers entities added to it later.
- [x] Subtotals per sub-consolidation equal the sum of their entities.
- [x] Every change in the audit trail with old and new value.
- [x] All texts English in the language file; full test suite passes.
