# Step 54: sidebar as a four-phase stage plan

**Read first:** `CLAUDE.md` and `SPEC.md` (section 8, navigation). Plan approved by the owner on 14 December 2026 (questions 4 and 6 answered: the step bar is hidden outside a topic; no phase-in before the DMA is approved).
**Goal:** the group sidebar shows the reporting process as four numbered phases, so users see where they are and what waits for the DMA.

## In scope
1. Phase 1 Setup and scoping (1.1 Start, 1.2 Double materiality, 1.3 Scoping and phase-ins, 1.4 Data request), phase 2 General disclosures, phase 3 Topical standards (one accordion per topic, the active topic open, non-material topics dimmed at the bottom), phase 4 Review and approval.
2. The repeated "Datapoints and phase-in" links are gone. Datapoints of every topic stay reachable from the scoping page (1.3).
3. Locks and done ticks: 1.3, 1.4 and the E1 links are locked until the DMA is approved (server rules from step 52 unchanged); 1.2 and 1.3 show a tick when done.
4. The group step bar shows only inside a topic. Entity bars are unchanged.
5. Collapsible sidebar (codes only), choice kept in `localStorage`. All texts in `locale/en.json`.

## Out of scope (follow-up)
- "N open" counts per line (needs the status service of the plan, section 5.3).
- Separate menu profile for entity users, Company profile (step 55, SPEC change needed), Completeness and validation page (does not exist yet).

## Done-criteria
- [x] Menu order, locks and the missing repeated links covered by tests; step bar only in a topic.
- [x] No change in permissions or URLs.

## Added on request of the owner (14 December 2026): clearer DMA
- Short explanation on the DMA page ("How this assessment works", two sides, what the outcome means) and help text on every IRO field, with the ESRS 1 paragraph numbers (39 to 43, 47 to 50, 79). Texts only, in `locale/en.json`; no change to rules or fields.
