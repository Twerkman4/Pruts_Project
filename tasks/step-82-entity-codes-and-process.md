# Step 82: entity codes and the process per sub-consolidation

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.1). Step A1 of the sidebar plan of 16 December 2026. The SPEC change is proposed in the chat and waits for the owner's approval.
**Goal:** the structure knows the codes (NL10, NL20, NL01) and which sub-consolidations are a DMA scope, so later steps can show the right menu and give each entity the DMA of its own sub-holding.

## In scope
1. A `code` on the group, each sub-consolidation and each entity (optional, unique per group within a kind).
2. A `process` on a sub-consolidation: *DMA scope* or *Adds up only*. The group is always the *Group report*, an entity always *Detailed information only*.
3. A DMA scope never sits under or above another DMA scope; moving a node cannot break this.
4. `Entity.dma_node`: the nearest DMA scope above the entity (derived).
5. The structure screen shows code and process, and warns about active entities without a DMA scope (only when a DMA scope exists). The group admin edits codes and process; every change is in the audit trail.
6. Remove the unused `Entity.parent_entity`.

## Not in scope
- Any change to the DMA, the data request, rights or the menu (step 83 and later).
- The POV selector (step 83).

## Done-criteria
- [ ] Tests: codes, nesting rules, `dma_node`, warning, audit trail, rights (only the group admin).
- [ ] All texts in the language file. Docs updated. Full test suite passes.
