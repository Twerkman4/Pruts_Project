# Data model

Plain-language overview. Every table with customer data is linked to a tenant, directly or through its group.

```
Tenant ─┬─ ReportingGroup ─┬─ Entity ──────────── EntitySubmission (per period and theme: in progress / submitted)
        │                  │    ├─ unit (sub-consolidation)          Site ── Answer (per question, site, kind)
        │                  │    └─ EntitySubmission
        │                  ├─ ReportingPeriod                        Attachment (evidence file + hash)
        │                  └─ RoleAssignment ── User
        └─ User ── TOTP device, recovery codes

FactorLibraryVersion ── EmissionFactor        (reference data, shared, read-only after release)
AuditLogEntry                                 (append-only, hash chain)
```

| Table | What it is | Key fields |
| --- | --- | --- |
| Tenant | A customer of the tool | name, active |
| ReportingGroup | The group that reports | tenant, name, code (optional, step 82), country, reporting currency, consolidation approach (default financial control) |
| Entity | A company in the group | group, name, code (optional, step 82), country, local currency, legal identifier, active, ownership share (default 100%), sub-consolidation, own DMA (step 84b: has a DMA of its own) |
| ReportingPeriod | The reporting year for the whole group | group, name, start, end, status (draft / open / closed), ESRS version, started from (the previous period it was filled from, step 41) |
| User | A person who logs in | tenant, email, name, password hash (Argon2), must change password, active, menu and number format preferences, tour done at (step 50) |
| RoleAssignment | User + role + scope | user, role, group, entity (only for entity roles), unit (only for the sub-holding manager; a DMA scope of the same group), valid from, valid until (required for auditor) |
| TOTP device / static device | Authenticator app and recovery codes | from django-otp |
| EntitySubmission | Submit status per entity, period and theme (step 32). A submitted theme locks its answers; the profile is locked while any theme is submitted | entity, period, theme (E1, E3, ...), status, submitted by/at, reopened by/at, reopen reason |
| Attachment | Evidence file | tenant, entity, period, linked object, file name, storage key, SHA-256, size, uploaded by/at |
| FactorLibraryVersion | A versioned set of emission factors | name, source, version, published on, file hash, status (draft / released) |
| EmissionFactor | One factor | library version, code, name, location, year, unit, value (exact decimal), price basis, GWP set |
| AuditLogEntry | One logged action | time, tenant, actor, action, object, old value, new value, reason, previous hash, hash |

## Double materiality (step 03)

| Table | What it is | Key fields |
| --- | --- | --- |
| TopicCatalogue | ESRS 1 Appendix A for one ESRS version (reference data, read-only after release) | name, ESRS version, source, file hash, status |
| Topic / SubTopic | The topics (E1 to G1) and their 37 sub-topics | code, official name, note, order |
| MaterialityAssessment | A DMA for one period: the group's (unit and entity empty), one DMA scope's (unit set; step 85) or one entity's (entity set; step 84b) | group, period, unit or entity (optional, never both; at most one group DMA and one DMA per unit or entity per period), catalogue, impact threshold, financial threshold, status (draft / approved), approved by/at, approval record, reopened by/at, reason |
| SubTopicAssessment | Scores for one sub-topic or entity-specific topic | impact score (1-5), financial score (1-5), justification; "material" is calculated |
| EntitySpecificTopic | A topic not in the ESRS list | name, description |
| IRO | An impact, risk or opportunity that supports a score | description, type, actual/potential and positive/negative (impacts only), value chain location, time horizon |

Group-level evidence (for example workshop minutes) uses `Attachment` with an empty entity.

## Data request (step 04)

| Table | What it is | Key fields |
| --- | --- | --- |
| QuestionCatalogue | The questions of the tool, from `reference/question-catalogue-v1.json` (read-only after release) | name, version, ESRS version, file hash, status |
| Question | One question | key (P1, P2, E1_1 ...; topic questions are <topic>_<number>), order, level (entity / site), answer type (number / text / sites), unit, kinds (for example fuel types, each with a unit; or every combination of axes, such as hazardousness × treatment, key joined with a dot; a kind can need a short text, such as other recovery), text required, evidence required, always required, linked sub-topic codes, ESRS disclosure codes |
| Site | A location of an entity (entity data: entity rules and lock apply) | entity, name, type, country, active |
| DataRequest | The request for one group and period | group, period (one), catalogue, DMA, material sub-topics at start or last update, approval time of the DMA used, deadline, created by |
| RequestedQuestion | A question in the request | request, question, required yes/no, reason codes (material sub-topics or "always"), no longer required at |
| Answer | One answer of an entity | requested question, entity, site (site-level questions), kind, value (exact decimal, 6 places, not negative), unit (fixed by the question), text (supplier or NACE code), label (measured / estimated / not applicable), reason (required unless measured), entered by/at |

Evidence for an answer is an `Attachment` linked to the answer. Question catalogue v2 adds E9 (supplier emission factor). Catalogue v3 (step 21) has the same questions with keys E1_1 to E1_9; data requests moved to v3. Later catalogues add the questions of each topic; v9 (step 28b) adds G1_1 to G1_5 (business conduct).

## Emission calculation (step 05)

| Table | What it is | Key fields |
| --- | --- | --- |
| FactorLibraryVersion (extended) | A released factor source | name, version, source, source URL, file name, file hash, published on |
| EmissionFactor (extended) | One factor | code (for example fuel.natural_gas), location (country, empty = all countries), unit, value, basis (combustion (TTW), production emissions, GWP100, direct CO2 only), GWP set, MJ per unit, biogenic part, value as printed in the source |
| CalculationRun | One calculation for a group and period (append-only) | group, period, data request, libraries used (name, version, hash), submitted entities, started by/at |
| EmissionResult | One line per answer and method (append-only) | run, entity, site, answer, question, kind, scope, category, method (direct / location-based / market-based), quantity, unit, factor, factor value and unit, source, basis, kg CO2e (12 decimals), status (ok / factor missing / unit mismatch / guarantees exceed purchase), data quality, entered by/at |
| EnergyResult | Energy per answer (append-only) | run, entity, site, answer, carrier, quantity, unit, MWh, renewable MWh, status | The step 02 placeholder `EntityNote` was removed.

## Scope 3 (step 06)

| Table | What it is | Key fields |
| --- | --- | --- |
| EeioSector | A sector of a spend-based library (read-only after release) | library version, code, name, description, has factors, blocked (energy and fuel) |
| EeioLocation | A country of a spend-based library (read-only after release) | library version, ISO alpha-3 code, name, has country factors |
| ExchangeRate | Local currency per USD (read-only after release) | library version, currency, year, units per USD |
| EmissionFactor (Cornerstone rows) | 68,850 factors | code `eeio.<sector>`, location ISO alpha-3, unit USD, year 2026, price basis purchaser, GWP IPCC AR6, basis cradle-to-gate |
| Scope3Category | Status of one of the 15 categories in a period (only saved after a change; until then the default applies) | period, number 1-15, status (relevant / not relevant / not calculated yet), reason, updated by/at |
| SpendCategory | One line of the group's short list | group, name, scope 3 number (1, 2, 4-8), Cornerstone sector code, active, created by/at |
| SpendLine | A yearly third-party amount without VAT (entity data, scope 3 lock) | entity, period, spend category, amount (2 decimals), currency, supplier country (ISO alpha-3), description, label (measured / estimated), reason, entered by/at |
| Scope3Submission | Separate submission and lock for scope 3 | entity, period, status, third-party confirmation, submitted by/at, reopened by/at, reopen reason |
| CalculationRun (extended) | | entities whose scope 3 amounts were submitted |
| EmissionResult (extended) | Also scope 3 lines | answer or spend line (exactly one), scope 3 category, exchange rate, amount in USD; methods spend-based and average-data; status exchange rate missing |

## Review and approval (step 07)

| Table | What it is | Key fields |
| --- | --- | --- |
| ReviewComment | A comment on one item of one entity (append-only) | entity, period, target type (entity / answer / spend line / result), target id, target label at the time, text, author, created at |
| CommentReply | A reply (append-only) | comment, text, author, created at |
| CommentStatusChange | Status history of a comment (append-only); the latest row is the status, none = open | comment, status (open / closed), changed by/at |
| EntityReview | Review status per entity and period | entity, period, status (in review / reviewed), changed by/at |
| PeriodApproval | Approval of one run by the group admin; at most one live approval per period | period, run, totals (t CO2e per scope, group and per entity), status (approved / withdrawn), approved by/at, withdrawn by/at, reason |

## E1 reporting (step 08)

The ESRS datapoints are not stored in the database. They are read from `reference/esrs-e1-gdr-2026-1563.json`; each section stores the sha256 of that file.

| Table | What it is | Key fields |
| --- | --- | --- |
| DisclosureSection | The group's disclosures of one topic (E1 to E5, S1) for one period; each topic has its own lock and approval | group, period, topic (E1 to E5, S1), reference sha256, start questions (transition plan, fossil CapEx, scenario analysis; S1: non-employees connected to material IROs, all employees paid an adequate wage; E5: circular principles; E2: makes substances, uses substances, SVHC in articles; E4: biodiversity transition plan, biodiversity offsets), explanations when there are no policies / actions / targets, status (draft / approved), approved by/at, approval record (full content), reopened by/at, reason |
| CountryRegion | ESRS S1-7 paragraph 24 (c): the region the group admin gives a country outside the EEA (step 27f) | S1 section, country (ISO alpha-2), region (text), updated by/at; one per section and country |
| NarrativeAnswer | Answer to one datapoint, or one part of it | section, datapoint id, part (for example coal or short), text, amount (EUR), year, not applicable, reason, updated by/at |
| WaterStressSite | E3 only: the group admin's mark that a site is in an area with water stress, per E3 section | section, site, in area (yes/no), basis, updated by/at |
| KeyMaterial | A key material of the group in the E5 section of a period (E5 paragraph 13 a; UD6). Made by the group admin; locked with the E5 approval | section, name (unique per section), description, critical or strategic raw materials it contains, updated by/at |
| KeyProduct | A key product of the group in the E5 section of a period (E5 paragraph 15; UD6). Made by the group admin; locked with the E5 approval | section, name (unique per section), durability, repairability, product weight and recyclable part, packaging weight and recyclable part (both empty: no packaging), updated by/at |
| Pollutant | A material pollutant of the group for one medium (air, water, soil) in the E2 section of a period (E2 paragraph 15; UD2): a row of IEPR Annex II or the group's own. Made by the group admin; locked with the E2 approval | section, medium, Annex II row (empty: own pollutant), name, CAS number, updated by/at |
| BiodiversityLocation | A site of the group linked to a material E4 IRO in the own operations (E4 paragraph 19), with the biodiversity-sensitive area, its type and the activity when there is one. Made by the group admin; locked with the E4 approval | section, site, IRO, sensitive area, area type, activity, updated by/at |
| BiodiversityMetric | A metric of the group for its material impacts on biodiversity (E4 paragraph 20, GDR-M). Made by the group admin; locked with the E4 approval | section, name, unit, value (exact decimal), method, updated by/at |
| SupplierCategory | A main category of suppliers in the G1 section of a period (G1 paragraph 18 (a); UD8). Made by the group admin; locked with the G1 approval | section, name (unique per section), standard payment terms in days (0–365), SME payment terms in days (empty: same as standard), updated by/at |
| RiskClassification | Physical or transition risk for one material E1 risk | section, IRO, risk type |
| Policy | E1-4 / GDR-P | section, name, key contents, scope, third-party standards, stakeholder interests (GDR-P_04, S1 to S4 only, step 60), linked sub-topics and IROs |
| Action | E1-5 / GDR-A and E1 par. 22 | section, name, kind (mitigation / adaptation), description, timeframe, scope, expected outcomes, decarbonisation lever, achieved and expected reduction (t CO2e, estimate), resources (type, preconditions, amount, line item, future range), linked policies and IROs |
| Target | E1-6 / GDR-T and E1 par. 24 | section, name, relation, absolute / intensity, unit, denominator, scope, methodology, required by law, scenarios, science based, GHG target, scopes 1/2/3, scope 2 method, shares, diverging coverage and gases, three par. 24 c statements, linked policies, actions and IROs |
| TargetValue | Baseline (one), milestones and target values | target, kind, year, value, source (or the approved run it came from) |

## Consolidation tree and "applies to" (step 09)

- `tenancy.ConsolidationUnit`: group, name (unique per group), code (optional, unique per group when filled), `process` (`none` or `dma_scope`, step 82), optional parent unit. A sub-consolidation holds no data; its figures are the sum of the entities under it. `clean()` refuses a parent from another group and any cycle.
- `tenancy.Entity.unit`: optional; empty means directly under the group. The unused `parent_entity` field was removed in step 82.
- Codes (step 82): `code` on group, unit and entity, for example NL10, NL20, NL01. Unique per group within a kind: a unit and an entity may share a code (the holding with its own data).
- Process per node (step 82): only a sub-consolidation stores it (`ConsolidationUnit.process`). The group is always the *Group report*; an entity is always *Detailed information only*. A `dma_scope` unit never sits under or above another one (`ConsolidationUnit.clean`). `Entity.dma_node` is the nearest `dma_scope` unit above the entity; it is derived, not stored, so moving an entity moves its DMA context. `tenancy.structure.entities_without_dma_scope` lists active entities with none (warning on the structure screen, only when at least one DMA scope exists). Nothing reads `process` yet for the DMA or the data request.
- `materiality.SubTopicAssessment`: `applies_to_all` (default true), `applies_to_units` and `applies_to_entities` (many-to-many). Changeable only while the DMA is a draft. The approval record stores `scope` = `{all, units, entities}` per material sub-topic.
- `datarequests.DataRequest.scopes`: the scopes of the approved DMA, copied at start and at update. A unit is resolved at read time, so an entity moved into the unit later also gets the questions.
- An entity gets a requested question when it is always needed or one of its reason sub-topics applies to the entity (`datarequests.services.applies_to_entity`). Saving an answer to a question that does not apply is refused; the screen answers 404.
- Emission results per sub-consolidation are summed with the same summary code as the group total.

## Roles

| Role | Scope | Can |
| --- | --- | --- |
| Group admin | Group | Fill in, approve and reopen the DMA; start and update the data request; run the emission calculation; manage entities, users, roles and periods; change the group settings until a period is approved (step 40); read all entities; reopen a submitted entity (with reason); view the audit log |
| Group reviewer | Group | Read all entities, the DMA and the data request progress; change nothing |
| External auditor | Group, until end date | Read all entities, the DMA and the audit log; change nothing |
| Entity manager | One entity | Read and answer the questions of that entity, add sites; submit when everything is complete |
| Entity user | One entity | Read and answer the questions of that entity, add sites |

Data can only change while the period is open and the entity is not submitted. All rules are in one place: `src/access/policy.py`.

## Year-over-year (steps 40 and 41)

No new tables besides `ReportingPeriod.started_from`.

- **Start from the previous period** (`tenancy/rollover.py`): the previous period is the period of the group that ends last before the new one starts. The service copies the group's DMA, topic sections (texts, yes/no and year answers, policies, actions, targets with values, lists), phase-in column and omitted datapoints, text-only group datapoint answers and scope 3 category statuses into the new, empty period as a draft. Links (IROs, sub-topics, policies, actions) point to the copies. Numbers of the year, evidence, the data request, submissions, reviews, runs and approvals are not copied. `COPIED` and `NOT_COPIED` name every table that holds period data; a test fails when a new table is in neither list.
- **Compare** (`facts/compare.py`): a read model on the fact layer. Numeric facts of both periods are added up per datapoint, user-defined dimensions and unit (the columns of the Excel export); a column that cannot be added up keeps only a single value. Difference and change % are exact decimals; the change is rounded half up to 0.1.
- **Previous values in the entity screens**: `datarequests.grid.add_previous` and `scope3.grid.add_previous` read the previous period's answers and spend lines of the same entity, after a rights check for that period. Nothing is written.
