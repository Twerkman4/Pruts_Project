# Decisions

Each decision has a date, the choice, and the reason. The owner approved all decisions below on 9 December 2026.

## 2026-12-09 · Technology stack: Django and PostgreSQL

- **Choice:** Python 3.13, Django 5.2 (LTS), PostgreSQL 16, server-rendered pages. Tests with pytest. CI with GitHub Actions.
- **Alternatives:** TypeScript with Next.js and Prisma.
- **Reason:** login, permissions, exact decimals (`Decimal`) and testing are built in. Python is also the best fit for reading ledger exports and the Cornerstone Excel file in later steps.

## 2026-12-09 · Language files: JSON with keys

- **Choice:** all user-facing text is in `src/locale/en.json`, with dotted keys (for example `login.title`). Templates use `{% t "key" %}`, Python uses `t("key")`.
- **Reason:** no compile step, easy to review, and a test checks that every key exists and that templates contain no loose English text. Another language is a second JSON file.
- **Deviation from the plan:** the plan mentioned Django's gettext `.po` files. JSON is simpler and meets the same rule.

## 2026-12-09 · Login: temporary password and required two-step login

- The group admin creates a user. The tool shows a temporary password once.
- At the first login, the user must choose a new password (minimum 12 characters) and set up an authenticator app (TOTP).
- The user gets 10 one-time recovery codes. The group admin can reset the password or the two-step login. Both are logged.
- After a wrong code, django-otp slows down the next attempts (throttling).
- Passwords are stored as Argon2 hashes. "Forgot password" by email is not built yet (email is out of scope in step 02).

## 2026-12-09 · Structure and consolidation

- Flat structure: group and entities. `Entity.parent_entity` exists but is not used yet.
- Consolidation: financial control. Every entity is 100% under financial control (`ReportingGroup.consolidation_approach`, `Entity.ownership_share`). The fields allow other set-ups for later customers.
- One reporting period for the whole group. Only one period can be open at a time.
- The external auditor can read the whole group and the audit log, and always has an end date.

## 2026-12-09 · Tenants

- Every customer is a tenant. Groups and users belong to one tenant. The access policy refuses everything across tenants.
- Today there is one tenant (our own company). This prepares the later market roll-out without a rebuild.

## 2026-12-09 · Audit trail: append-only with a hash chain

- Every create, update, delete, login, failed login, logout, role change, submit, reopen, password and two-step action, and every refused access, is logged with who, what, when, old value, new value and reason.
- A PostgreSQL trigger refuses UPDATE, DELETE and TRUNCATE on the log table.
- Each entry stores the SHA-256 hash of the previous entry. The audit log screen checks the whole chain.
- **For hosting:** the table owner can switch triggers off. Therefore the application must connect with a separate database role that only has `INSERT` and `SELECT` on `audit_auditlogentry` and does not own the tables. Migrations run with the owner role. To do before the first hosted environment.

## 2026-12-09 · Evidence files and factor versions

- Evidence files (`Attachment`) store a SHA-256 hash. After an entity is submitted, its files cannot be deleted or added.
- Emission factors belong to a `FactorLibraryVersion`. After release, the database refuses any change to the version and its factors.
- Loading the Cornerstone file comes in a later step.

## 2026-12-09 · Double materiality assessment (step 03)

- **Topic list:** ESRS 1 Appendix A of Delegated Regulation (EU) 2026/1563, copied verbatim into `reference/esrs1-appendix-a-2026-1563.json` and loaded by a data migration. 10 topics, 37 sub-topics. The shared S1/S2 row is split into two topics, so own workforce and workers in the value chain are assessed separately. A released catalogue is read-only in the database.
- **Scores:** impact and financial materiality, each 1 to 5, per sub-topic. IROs support the scores and have no score of their own. A sub-topic is material when at least one score reaches its threshold (default 3 for both). The tool calculates this; nobody types it.
- **Scale descriptions** are in the language file (`dma.scale.*`), based on the ESRS 1 criteria (scale, scope, irremediable character and likelihood for impacts; size and likelihood for financial effects). They are a tool convention, not regulatory text. At approval they are stored with the result.
- **Who:** only the group admin edits, approves and reopens. Group reviewer and auditor read. Entity roles have no access.
- **Approval:** needs two scores and a justification for every item. Approval stores thresholds, scale, catalogue hash and all results, and locks the assessment. Reopen needs a reason.
- **Group-level evidence:** `Attachment.entity` is now optional; an attachment belongs to a group or an entity. DMA evidence can only change while the DMA can be edited.

## 2026-12-09 · Data request linked to the DMA (step 04)

- **Questions are data, not code:** `reference/question-catalogue-v1.json` holds the 10 questions with level, unit, kinds, evidence rule, linked sub-topics and ESRS codes. A data migration loads and releases it; the database refuses changes after release. Question texts are in the language file (`q.<key>.*`). The link between questions and sub-topics is a tool choice, not ESRS text.
- **Which questions:** a question is asked when it is always required (P1 sites, P2 NACE code) or when at least one linked sub-topic is material in the approved DMA. The codes come from the stored approval record, so later edits to a reopened DMA change nothing until it is approved again.
- **Start:** only the group admin, only with an approved DMA, once per period, with a deadline.
- **Update:** after the DMA is approved again, the group admin updates the request. New questions are added. Questions that are no longer needed stay, with their answers, and are marked; they can no longer be changed.
- **Answers:** values are parsed from text into `Decimal` (floats are refused, at most 6 decimals, not negative). The unit is fixed by the question or kind; users do not choose it. Labels: measured, estimated (reason), not applicable (reason, no values, no evidence). Saving the same item again replaces the answer, with old and new value in the audit log.
- **Energy per site, fleet and refrigerant per entity.** Sites are entity data and follow the entity lock. A site that is not active gets no questions.
- **Submit:** blocked while a required question is open or required evidence is missing. Without a data request, submit works as before.
- **Removed:** the step 02 placeholder `EntityNote`. Isolation and lock tests now use sites and answers.

## 2026-12-09 · Emission calculation scope 1 and 2 (step 05)

- **Sources:** CO2emissiefactoren.nl list 2026 (Excel export, downloaded 9 December 2026) and AIB European Residual Mixes 2025 (version 1.0, 26 May 2026). Files are in `reference/factors/` unchanged. A `.map.json` per source names the rows and columns the tool uses (a tool choice). `src/factors/extract.py` writes a `.extract.json`; the migration loads that extract, and a test reads the original file again and compares.
- **Columns:** scope 1 uses combustion only (TTW); scope 2 uses production emissions only. Well-to-tank parts belong to scope 3 and are not used.
- **Choices from the source files (owner informed 9 December 2026, can change in the map file):**
  - The Netherlands has no AIB residual mix (all consumption tracked with guarantees of origin). Market-based without guarantees or supplier factor uses "Grijze stroom" from CO2emissiefactoren.nl (0.401 kg CO2e/kWh).
  - AIB gives direct CO2 only. Those lines show "kg CO2/kWh" and the basis "direct CO2 only".
  - Diesel and petrol use pump fuel B7 and E10. Natural gas: invoices in m3 are treated as Nm3, as in the source.
  - Heating oil, other fuel and other refrigerant have no factor: TODO, status "factor missing".
  - Refrigerant GWP100 (IPCC AR6) from CO2emissiefactoren.nl applies in every country; fuel, electricity and heat factors apply to the Netherlands only.
- **Other countries (China, Turkey, US, European grid factors):** TODO. A source is proposed to the owner first.
- **Market-based per site:** kWh with guarantees of origin × 0; the rest × supplier factor (E9), else residual mix. Guarantees above the purchase: status "goo_exceeds", no market-based result.
- **Rounding:** results are stored with 12 decimals, rounded half up; rounding to 3 decimals only on screen.
- **Runs:** only the group admin starts a run. A run stores the library versions and hashes, and which entities were submitted. Runs and results are append-only (database trigger).
- **Question catalogue v2:** adds E9. `update_request` moves a running request to the newest catalogue by question key; answers stay.
- **Data quality labels:** measured answer → "calculated from quantity"; estimated answer → "estimated quantity" (new label, SPEC 6.1).

## Open · Hosting

- EU only. Not needed for step 02 (everything runs locally and in CI). Proposal: Scaleway (Amsterdam or Paris), with managed PostgreSQL and S3-compatible object storage for evidence files. Decide before the first test environment.
