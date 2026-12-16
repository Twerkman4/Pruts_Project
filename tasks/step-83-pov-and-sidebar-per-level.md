# Step 83: POV selector and sidebar per level

**Read first:** `CLAUDE.md`, `SPEC.md` (sections 5.1 and 8) and the report *Sidebar per entiteit en workflow* (16 December 2026). Needs step 82.
**Goal:** the admin chooses a node (group, sub-consolidation or entity) in the top bar and the left menu shows only what belongs to that level.

## In scope (outline, to be planned in detail before building)
1. A POV choice per user, kept between pages and sessions, logged like *Show/Hide entities*.
2. A tree selector in the top bar (code and name, icon per level).
3. One function `workflow_for(node, period)` that decides the sections; the sidebar, context card and empty states read only this.
4. A context card at the top of the sidebar: path, level badge, link one level up. Switching keeps your place.
5. The POV only filters the view. Rights stay in `decide()` and `entities_visible_to()`.

## Not in scope
- The DMA per sub-holding, the consolidated DMA, the new sub-holding role (step B, planned with Opus).
