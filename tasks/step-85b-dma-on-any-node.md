# Step 85b: A DMA on an entity and DMA scopes inside each other

**Read first:** `CLAUDE.md`, `SPEC.md` (sections 5.1 and 5.2) and the plan change of 17 December 2026 in *Stap B*. Needs steps 84b and 85.
**Goal:** the admin decides beforehand which nodes have their own DMA; the nearest DMA applies to each entity.

## In scope
1. DMA scopes may sit inside each other; `Entity.dma_owner`, `structure.dma_coverage`.
2. *Own DMA* on the entity screen; pages to start, fill in, approve and report the DMA of an entity (`dma/<group>/entities/<entity>/`).
3. "Applies to" limited to what the DMA covers; the approval record stores the covered nodes.
4. Group DMA page lists sub-holdings and entities with their state; the structure screen shows *Own DMA*.

## Not in scope
- Menu links (step 88), the derived top DMA (step 86), the data request per DMA (step 87).

## Done-criteria
- [x] Tests: nesting allowed, nearest DMA, coverage, own DMA lock, entity DMA rights and pages, record with covered nodes, outer manager cannot fill in the inner DMA.
- [x] All texts in the language file. Docs updated. Full test suite passes.
