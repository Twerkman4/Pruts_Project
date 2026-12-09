# CLAUDE.md: working rules for the CSRD reporting tool

This file is read at the start of every session. Follow it. If a rule here conflicts with a request, say so and ask before continuing.

## 1. What we are building

A web tool for CSRD sustainability reporting. A group and its entities prepare the report together: scope, double materiality, data entry, emission calculation, review, export.

**`SPEC.md` is the single source of truth.** Read it fully at the start of every session. It is written in Dutch. Everything the tool does and does not do is defined there.

- Do not build anything that is not in `SPEC.md`.
- Do not change `SPEC.md` yourself. If you think it needs a change, propose the change in the chat and wait for approval. After approval, update the spec and its change log.
- Items marked **[OPEN]** or **[AANNAME]** in the spec are not decided. Do not guess. Ask.

## 2. Language rules

- **The tool is 100% English.** Every screen, label, question, explanation, error message, email and export is in plain English (CEFR B1: short sentences, no idiom, no jargon without explanation).
- Use the official English ESRS and GHG Protocol terms. Use each term in one spelling only. The glossary in `SPEC.md` (Appendix A) is leading.
- **Never hard-code user-facing text in the code.** Put all texts in language files so that another language can be added later.
- Code, comments, commit messages and technical docs are in English.
- Input data (ledger descriptions, supplier names) may be Dutch or another language. Handle it correctly, but show the user English.

## 3. How we work: one small step at a time

1. At the start of a task, read `SPEC.md` and the task file in `tasks/`.
2. **Write a plan first and wait for approval.** The plan names the files you will create or change, the risks, and any open questions. Do not start building before the owner says yes.
3. Build only the current step. No extra features, no "while I'm here" refactors.
4. Write the tests together with the code. A step is **not done** until the tests pass and the done-criteria in the task file are met.
5. Make small commits with clear messages (one logical change per commit).
6. At the end, report in a few sentences: what was built, what was tested, what is still open. Do not retell every step.

If you are not sure what the owner wants, ask one short question instead of guessing.

## 4. Calculation rules (very important)

- **All numbers are calculated by deterministic code. Never by AI.** AI may explain, suggest, and flag. It may not calculate, round or change values.
- Use exact decimal arithmetic for money and emissions. Never use floating point for stored amounts.
- Emission method order (see `SPEC.md` section 6): supplier-specific, then market-based, then location-based (always shown next to market-based for scope 2), then spend-based. The tool picks the highest possible level per line.
- **No double counting.** One purchase line gets exactly one method.
- Every result must show: source, method, emission factor (with version), unit, who entered it, when, and a data quality label (*measured*, *calculated from quantity*, *estimated (spend-based)*).
- **Never invent an emission factor, ESRS datapoint, or regulatory text.** Load them from the official files in `reference/` (for example the Cornerstone EEIO file). If a value is not there, mark it as TODO and ask.
- Unit tests use hand-calculated expected values from the test fixture (see section 7).

## 5. Security and privacy rules

- **Access rights are enforced on the server side.** Hiding a button in the screen is not security.
- An entity user can never see or change data of another entity. Write a test for this for every endpoint that returns data.
- Roles and rights are exactly as in `SPEC.md` section 4. After an entity submits, the data is locked. Only the group admin can reopen it, with a reason in the log.
- **Audit trail:** every change is logged (who, what, when, old value, new value). The log cannot be edited by normal users.
- Only fictional test data until the owner says otherwise. No real company or personal data in the repository.
- Never commit secrets (keys, passwords, tokens). Use environment variables.
- Hosting, back-ups and any AI service that processes data must be in the EU.

## 6. AI features inside the tool

- AI output is always a **suggestion**, clearly marked, and needs a human to confirm. Examples: mapping a ledger account to an EEIO category, flagging an unusual value, drafting report text.
- Log every AI suggestion and the human decision.
- AI never fills in or changes a value by itself.

## 7. Tests and quality

- Keep a fixed **test fixture** in `tests/fixtures/`: 1 group, 2 entities, about 30 purchase lines, 6 energy invoices, users for every role. Expected results are calculated by hand and stored next to it.
- Every step must run the full test suite. If a test fails, the step is not done.
- Include tests for: permissions per role, entity isolation, locking after submission, audit trail, and calculation correctness.
- Target: works well for at least 50 concurrent users, on laptop browsers. Mobile is not required.

## 8. Folder structure

```
/SPEC.md            requirements (Dutch, source of truth)
/CLAUDE.md          these rules
/reference/         official sources: ESRS text, GHG Protocol notes, Cornerstone EEIO .xlsx
/docs/              technical docs (data model, decisions)
/tasks/             one file per build step (step-02-data-model.md, ...)
/src/               application code
/tests/             tests and fixtures
```

## 9. Technology choices

The technology stack is **not decided yet.** Propose options in your plan for the owner to approve. Constraints: EU hosting, relational database, server-side login and roles, works for 50 concurrent users, modern desktop browsers. Prefer mainstream, well-documented tools over exotic ones. Record the decision in `docs/decisions.md`.

## 10. Definition of done (every step)

- [ ] Meets the done-criteria in the task file
- [ ] Tests written and passing (including permissions where relevant)
- [ ] All user-facing text is English and in language files
- [ ] No feature beyond the spec
- [ ] Docs updated (`docs/`)
- [ ] Short report to the owner: built, tested, still open
