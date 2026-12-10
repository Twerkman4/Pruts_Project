# Step 21: question keys follow the simplified ESRS

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 6.2 and 6.4). First part of the groundwork for E2 to E5 (plan "Plan E2 tot en met E5", approved by the owner on 10 December 2026).
**Goal:** a question key never looks like a topic code. Topic questions are `<topic>_<number>` (owner decision, 10 December 2026): the energy questions E1 to E9 become E1_1 to E1_9; the questions of E2 to E5 will be E2_1, E3_1, and so on.

## In scope
1. Question catalogue v3 in `reference/`: the same 11 questions as v2, with the new keys and `previous_key`.
2. Migration: load and release v3, then move every data request to v3 by `previous_key`. Answers and their history do not change. v1 and v2 stay released and read-only.
3. Code, language file (`q.<key>.*`), datapoint mapping, calculation engine and tests use the new keys.
4. Calculation lines made before v3 keep their old key (runs cannot change); `datarequests/keys.py` reads an old key as its new key for display.
5. Updating a data request to a newer catalogue matches an old key to its new key.

## Not in scope
- Profile questions P1 and P2 keep their keys: they are not topic questions.
- New questions for E2 to E5 (later steps).

## Done-criteria
- [x] v3 asks exactly what v2 asked (test), and every topic key is `<topic>_<number>` with the topic of its ESRS reference (test).
- [x] A data request on v1 or v2 moves to v3 with its answers (tests for the update and for the migration).
- [x] Old calculation lines still show their question title.
- [x] Full test suite passes.
