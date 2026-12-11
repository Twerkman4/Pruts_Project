# Step 27c: workers in the value chain (ESRS S2)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.6 and 5.9). Third step of the plan "Plan S1 tot en met S4" (approved by the owner on 10 December 2026). Builds on steps 22 and 27.
**Goal:** the group fills in S2 on one generic page that reads the datapoints from the catalogue; the group may leave out the whole topic in its first years.

## In scope
1. S2 as a topic of the group disclosures: policies, actions and targets (step 22) and every other S2 datapoint from the catalogue. Text, except the yes/no datapoints S2-1_02 (three parts), S2-1_03 and S2-2_05. Conditional datapoints are optional.
2. A generic builder (`structure.from_catalogue`) that S3 and S4 reuse.
3. Leave out the whole topic (S2, S3 and S4 only): one reason, one choice and log entry per datapoint, undo possible until the topic is approved. Approval no longer asks for policies, actions or targets that are left out.
4. Menu link and pages only when S2 is material.

## Not in scope
- Questions for entities (there are none in S2).
- S3 and S4: steps 27d and 27e (same pull request, own commit).

## Done-criteria
- [x] Every S2 datapoint has a place in the tool; conditional ones are optional.
- [x] Approval needs the required datapoints, or the whole topic left out.
- [x] Only the group admin leaves a topic out; entity users and other tenants cannot open the pages.
- [x] All texts in the language file.
- [x] Full test suite passes.
