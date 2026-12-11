# Step 22: groundwork for E2 to E5

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.5, 5.6 and 8). Second part of the groundwork in the plan "Plan E2 tot en met E5" (approved by the owner on 10 December 2026). Builds on step 21.
**Goal:** the group can fill in, approve and reopen policies, actions and targets for every material topic of E1 to E5, each topic on its own; an input grid can ask kinds as a combination of axes.

## In scope
1. Group disclosures per topic: one section per period and topic (E1 to E5), with its own start, lock, approval and reopening. The access policy decides per topic.
2. Policies (GDR-P), actions (GDR-A) and targets (GDR-T) on the same screens for every topic. Disclosure requirement codes and official paragraphs come from the datapoint catalogue (E2-1, E3-1, E4-2, E5-1, ...).
3. Climate fields stay E1 only (E1 paragraphs 22 and 24): mitigation or adaptation, decarbonisation lever, GHG reductions, GHG emission reduction targets. The forms of E2 to E5 do not show them and the service refuses them.
4. Menu: a material topic of E2 to E5 shows its disclosures link above its datapoints. An entity sees one input grid link per topic with questions.
5. Combined kinds: a catalogue question can give axes instead of kinds; its kinds are every combination (for example 2 × 7 waste cells). A combined kind shows the text of each part. Kind keys may be up to 60 characters.
6. URLs: every disclosure page also exists with the topic in the path; the E1 paths stay.

## Not in scope
- Topic-specific datapoints and questions of E2 to E5 (steps 23 to 26).
- Calculated targets for E2 to E5: targets have their own unit and values entered by the group.

## Done-criteria
- [x] A group admin starts, fills in, approves and reopens water (E3) without touching E1; approving E3 does not lock E1 (test).
- [x] A topic that is not material, or not E1 to E5, gets no section (test).
- [x] Entity users cannot see topic disclosures (test); unknown topics give 404.
- [x] Climate fields are refused outside E1 (tests).
- [x] Axes expand to every combination and show each part's text (tests).
- [x] Full test suite passes.
