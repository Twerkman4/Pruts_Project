# Step 52: the DMA first, a path per topic, compact DMA and disclosure screens

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.6 and 8, step 52). Plan approved by the owner on 14 December 2026, with the recommended answers to the open questions. Second of three steps (51 to 53) of the UX plan.
**Goal:** the user sees what comes first and what waits. Screens for scores and disclosures are compact and look the same.

## In scope
1. The phase-in column and leaving out datapoints only after the DMA is approved; leaving out only for a material topic (ESRS 2 always). Refused on the server. Earlier choices stay.
2. Menu items and steps that wait for the DMA show a lock with a tooltip. The data request, phase-in, topic, emissions and scope 3 pages explain the block and link to the first step.
3. Group step bar in five steps: DMA, Phase-in, Data request, Disclosures and figures, Review and approval.
4. A path per topic (Material?, Phase-in, Group disclosures, Entity data, Metrics, Approved) on every topic page, and as a matrix on the BP-2 page. Read only; nothing is stored (`core/flow.py`).
5. DMA sub-topic: both scores side by side as buttons 1 to 5, the meaning of the chosen score right under it, the scale folded below. Adding an IRO in one compact row.
6. Disclosure screens (E1-1 to E1-6 and others): one panel per datapoint, label next to the field. When the first questions hide every datapoint, a block panel links to those questions.

## Out of scope
- New statuses or stored workflow states. Changes to calculations or rights.

## Done-criteria
- [x] Server refuses phase-in choices before DMA approval and for topics that are not material (tests).
- [x] Locked menu and step bar, block panels with a link (tests).
- [x] Path per topic and BP-2 matrix (tests).
- [x] Compact DMA item; disclosure screens with label next to field; Save buttons never render the form itself (tests).
- [x] Entity users cannot open the phase-in page or the topic path (test).
- [x] All text in `src/locale/en.json`; full test suite passes.
