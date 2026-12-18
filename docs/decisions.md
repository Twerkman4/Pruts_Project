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

## 2026-12-09 · Scope 3 by manual entry of amounts (step 06)

- **No ledger upload:** entities enter yearly amounts per spend category (owner decision). There is no AI mapping in this step.
- **Source:** Cornerstone EEIO v1-2026 (CC BY 4.0), file unchanged in `reference/factors/`. The map file names sheet 2026PUR, column Total GHGs, and the 2026 exchange rate column. The extract holds sectors, locations, all 2026PUR factors and the rates; a test reads the original file again and compares. Exchange rates must be the same for every country with the same currency, or the extract fails.
- **Purchaser price** (owner approved): an invoice amount is the price the buyer pays.
- **Formula:** kg = amount x factor / rate, USD = amount / rate, both in `Decimal` and rounded half up to 12 decimals once. Rate and factor are those of the period's year; with no rate for that year the line gets "exchange rate missing".
- **Country without own factors:** "factor missing", no region fallback (owner decision). Cornerstone has region rows (for example WEUR, GLOB); the tool never uses them.
- **Blocked sectors:** 211000, 212100, 221100, 221200, 324110, 324190, 424700 (tool choice, owner approved), stored in the map file. Sector 4200ID (customs duties) has no factors and cannot be chosen either.
- **Category 3:** quantity x well-to-tank factor of CO2emissiefactoren.nl 2026 for E1, E3, E4, E5 and E7 (NL only, like scope 1 and 2). Electricity uses all purchased kWh with the grid-mix chain factor, also when there are guarantees of origin. Not calculated when the status of category 3 is not "relevant".
- **Category 13** (downstream leased assets) was not named in the plan. Like 9 to 12 it has no spend, so it gets a status only.
- **Statuses:** categories 1 to 8 start as relevant, 9 to 15 as "not calculated yet"; 9 to 15 cannot be relevant. A category cannot become "not relevant" while active spend categories point to it.
- **Spend categories:** names of the proposed list come from the language file at the moment they are added; after that they are group data. Scope 3 number and sector cannot change, so old results keep their meaning.
- **Lock:** scope 3 has its own submission (`Scope3Submission`) and actions (`EDIT_SCOPE3`, `SUBMIT_SCOPE3`, `REOPEN_SCOPE3`, `MANAGE_SCOPE3`) in the central policy. The energy lock and the scope 3 lock are independent.
- **Run:** scope 3 is part of the same run as scope 1 and 2. Only factors for the codes and countries in use are read, so a run does not load all 68,850 Cornerstone rows.

## 2026-12-09 · Review and approval (step 07)

- **Who does what (owner decision):** the group reviewer comments and closes comments; the group admin also marks entities as reviewed and approves the period. There is one group admin, so there is no second approval. Reopening stays with the group admin only.
- **Comment targets as type, id and label:** a comment does not hold a foreign key to the answer or amount, because those can be deleted after a reopen and the comment table is append-only. The label is written when the comment is made, so the comment stays readable.
- **Status as history:** comment status is a row per change (append-only), not a field, so the database can refuse every update on comments.
- **Lock while approved:** reopening, the review status and scope 3 category statuses are locked while the period is approved; withdrawing (with a reason) opens them again.
- **Readiness check:** all active entities submitted (energy and scope 3) and reviewed, no open comments, and the latest run started after the last submission.

## 2026-12-10 · E1 reporting (step 08)

- **Numbering:** the tool follows Delegated Regulation (EU) 2026/1563 (E1-4 policies, E1-5 actions, E1-6 targets), not the 2023 numbering.
- **Two sources:** the official PDF is leading for the paragraph texts. The EFRAG draft datapoint list is non-authoritative; it is used only for datapoint IDs, data types and phase-ins. Both files are uploaded by the owner; the tool does not download them. Their sha256 values are in the reference file.
- **Datapoints from a file, not tables:** the reference file is part of the repository and cannot change at run time. Each section stores its sha256, and approval is refused if the file has changed since the start.
- **Which datapoint applies:** decided by three start questions and stored in `disclosures/structure.py`. This mapping is a choice of the tool, not ESRS text.
- **Progress:** only for absolute GHG targets, from the approved run's group totals. Reduction and progress percentages are rounded half up to one decimal; current emissions to 0.001 t.
- **Baseline:** there is no baseline yet. The group admin can take it from the approved figures of the period. The value is copied by the tool and marked with the run id.
- **No reviewer comments and no entity questions** in this step (owner decision).

## 2026-12-10 · Consolidation tree and "applies to" (step 09)

- **Owner decisions after comparing the full CSRD workflow:** consolidation tree with sub-consolidations; "applies to" per material sub-topic; scoring stays per sub-topic; status per entity, not per figure; value chain, plausibility checks and an audit dossier export later; ESRS 2 and the other topics in later steps.
- **Units as their own table:** a sub-consolidation is not an entity, because it has no users, no answers and no submission. This keeps entity isolation unchanged.
- **Resolve units at read time:** the data request stores the unit ids, not the entity ids, so an entity added to a unit later gets the questions. Entity ids chosen directly stay fixed.
- **Old answers stay:** when a question stops applying to an entity, its earlier answers are kept and still used in a calculation run. Nothing is deleted.
- **Intercompany:** only in the instruction for scope 3 amounts (no purchases from group entities). Excluding deliveries to group entities belongs to later metrics such as revenue and waste (SPEC open question 9).

## 2026-12-10 · Input grid per topic and Calculate preview (step 10)

- **One grid per topic:** an entity fills in all questions of a topic on one screen, profile first, as in a consolidation tool. The topic comes from the first ESRS reference of a question (`E1-7` → E1, `ESRS 2 SBM-1` → profile), so a new topic needs no code change, only texts.
- **Same rules as per question:** the grid writes through `save_answer` and `delete_answer`, so validation, rights, locking and the audit trail are shared. Only changed cells are written, so the audit trail shows one entry per real change.
- **All or nothing:** one wrong cell rolls back the whole save. The screen keeps what the user typed and marks each wrong row.
- **Emptying a row removes the answer** (refused while evidence is attached). Evidence stays on the screen per question, linked from each row.
- **Calculate is a preview:** the same engine and the newest released factors, for one entity, scope 1 and 2. Nothing is stored and it is not a calculation run; the official run stays with the group admin. Anyone who may see the entity may calculate.

## 2026-12-10 · Menu in ESRS order (step 11)

- **One order everywhere:** menu, step bar, breadcrumbs and page titles follow the simplified ESRS: ESRS 2 first, then each topic in the order of its disclosure requirements, then approval. New topics add a menu section of their own.
- **Entities on request:** a menu preference on the user (`show_entities`), not a right. Rights stay in the access policy; the preference only hides links. Changes are logged like other changes.

## 2026-12-10 · ESRS datapoints and phase-in (step 12)

- **One catalogue file for all topics,** built by `reference/tools/build_esrs_catalogue.py`. Paragraphs are found by number in the official text; page footnotes, application requirements and headings are left out. The build stops when a datapoint has no text. The result equals the hand-checked E1 file of step 08 for every shared paragraph (test).
- **The step 08 E1 file stays** as it is, because approved E1 sections store its hash.
- **Phase-in choice per period and datapoint** in its own table (`esrs.PhaseInChoice`), never deleted; the audit trail keeps every change. It only switches off completeness checks; rights are unchanged.
- **"In the tool" is an explicit list,** not a search: E1 disclosures asks, the GDR items, and the seven E1-7/E1-8 datapoints that the calculation fills.

## 2026-12-10 · Other E1 disclosures (step 13)

- **Generic group answers** (`esrs.DatapointAnswer`) for datapoints without a screen of their own. The way a datapoint is asked follows its EFRAG data type (text, or an exact number in a fixed unit); "Time horizon*" gives one answer per horizon. New topics reuse this page.
- **Same lock as E1:** editing uses the E1 disclosure rights, so the answers lock with the E1 approval and are part of its record.

## 2026-12-10 · Energy mix E1-7 (step 14)

- **Calculated on display, not stored.** `calculations/energy_mix.py` splits the stored energy lines of a run with the residual mix shares, so a run stays unchanged. Exact decimals, rounded with the engine's `q`.
- **Shares from the official file.** Table 2 of the AIB 2025 PDF is read by `factors.extract.extract_aib_composition` (map file in `reference/factors/`); the stored extract must equal a fresh read (test). Each row must add up to 100 % within 0.01.
- **Open, not guessed:** lines without a source for the split stay in the total and are listed with a reason.

## 2026-12-10 · Number format per user and paste from Excel (step 15)

- **One place for notation:** `core/numbers.py`. A middleware sets the notation of the logged-in user for the request; outside a request (services, tests, audit values) the plain notation (`1234.56`) is used, so stored and logged values never depend on a user.
- **Strict reading:** a number must fit the notation of the user exactly (grouping in threes, one decimal mark). `12.5` is refused for a user with `1.234,56`; the tool does not guess.
- **Django decimal fields** become text boxes with the user's notation (`core.forms.NotationDecimalField`), because a browser number box only knows the point.
- **Paste in the browser only fills the fields** (`core/static/core/grid.js`); the server checks and saves as before. The script is checked in a real browser during the step; the server side is in the test suite.

## 2026-12-10 · Fact layer and export (step 16, refactor step 1)

- **Read model, no new tables.** `facts.services.facts()` builds fact rows from the existing tables each time. The source tables stay the single truth; the fact layer only maps. When the number of rows grows, the same rows can be stored per approved run without changing callers.
- **One mapping place:** `facts/mapping.py` links questions, emission methods and the energy mix to EFRAG IDs. A test checks every ID against the catalogue and that every number question has one.
- **Fixed line numbers:** each fact carries the type and ID of its source row (`ANS-12`, `EMR-40`, `MIX-run-entity-key`), so a row can be traced back and stays the same in each export.
- **Run choice:** the approved run of the period, else the latest run.

## 2026-12-10 · Consolidation service (step 17, refactor step 2)

- **Totals in one service:** `calculations/consolidation.py`. Screens only format. The same `totals()` makes entity, sub-consolidation and group totals.
- **100% per subsidiary** (owner decision): the ownership share is stored but not applied; no eliminations.
- **Energy has one source:** the total and the renewable part come from the E1-7 mix. Before, the summary showed renewable = guarantees of origin + own generation only, which differed from E1-7_04.

## 2026-12-10 · One period context (step 18, refactor step 3)

- **Chosen once, used everywhere:** the top bar posts the period per group to the session; a middleware puts it in a context variable that `access.policy.current_period()` reads. The 36 callers did not change.
- **Read only in closed periods:** the existing rules already refuse changes when a period is not open; choosing a closed period only changes what is shown.
- **Scenario** is shown as *Actual*; a second scenario needs a spec change first.

## 2026-12-10 · One status model, empty is not 0 (step 19, refactor step 4)

- **One lifecycle:** `core/status.py` derives *Draft, Validated, Submitted, Reviewed, Approved* per entity from the existing submission and approval data; no new table. One include (`status_badge.html`) and one filter (`badge_class`) give every screen the same badge.
- **Empty is not 0** (owner decision): a question with kinds counts as answered only when every kind has an answer or the question is *not applicable*. Totals count delivered lines; a total without delivered lines shows a dash.
- **Locks stay in `access.policy.decide`:** the audit counted lock checks per view, but they already go through the one policy function; no change needed.

## 2026-12-10 · History in the side panel (step 20, refactor step 5)

- **History reads the audit log:** `audit.services.history()` selects entries by object type and id within the tenant. No second history table.
- **Same rights as the audit log:** only group admin and auditor see the panel (`Action.VIEW_AUDIT_LOG`). Entity users already see who entered each value and when.
- **Deleted lines** are not on the page any more, so they are not in its panel; they stay in the full audit log and its CSV.
- **Evidence and comments** were already on the question page per line; the panel adds only what was missing.
- **No inline styles:** a test fails when a template holds `style="`.

## 2026-12-10 · Question keys follow the simplified ESRS (step 21)

- **Owner decision:** topic question keys are `<topic>_<number>`, so a key never looks like a topic. E1 to E9 became E1_1 to E1_9. P1 and P2 (profile) stay.
- **New catalogue, not an edit:** released catalogues are read-only in the database. Catalogue v3 has the same questions with new keys and a `previous_key`; a migration moves every data request to v3. Answers keep their values and history.
- **Old runs keep old keys:** calculation lines and approval records cannot change. `datarequests/keys.py` reads an old key as its new key where a title is shown.
- **No audit entry for the move:** the migration changes no value that a user entered, only the link to the catalogue question; it runs before any user acts.

## 2026-12-10 · Group disclosures per topic and combined kinds (step 22)

- **One model, a topic column:** `DisclosureSection` already had `topic_code`; sections, locks and approvals are now per topic. The access policy takes a `topic` argument for disclosure actions (default E1), so existing callers did not change.
- **Codes from the catalogue:** the disclosure requirement of policies, actions and targets per topic, and its paragraph, are read from the datapoint `ESRS26_<topic>.GDR-P/A/T` of the official catalogue; nothing is typed in by hand.
- **Climate fields stay E1:** an action of E2 to E5 has no kind (mitigation or adaptation); `kind` became optional in the database for that reason.
- **URLs:** pages with the topic in the path under the same names; the old E1 paths stay so no link breaks. The app moved from `/e1/` to `/disclosures/`.
- **Combined kinds without a new table:** the catalogue loader expands axes into ordinary kinds; the key joins the parts with a dot. Answers, grid, locking and "every kind must be filled" work unchanged.

## 2026-12-11 · Water (step 23)

- **Calculated, not stored:** water metrics are calculated from the answers each time (like Calculate on the grid). No calculation run is needed: there are no factors. The approval of E3 stores the marks; the figures follow the locked answers.
- **Consumption is always withdrawal minus discharge** (owner, proposal 3). A negative result is a data error: the site is listed and left out, never set to 0.
- **Water stress belongs to the group:** the mark is on the E3 section, not on the site, so it does not touch entity data or its lock, and it is per period.
- **Catalogue v4 without moving requests:** keys of v3 did not change, so a request moves to v4 through the normal update by the group admin, which also adds the water questions when E3.1 is material.

## 2026-12-11 · Waste (step 24)

- **One grid row per cell:** waste is one question (E5_1) with combined kinds hazardousness x treatment (2 x 7), so every cell is explicit and 0 is not the same as empty.
- **Text per kind:** a combined kind can need a short text ("other recovery"). The catalogue names `text_parts`; the kind then carries `text_required`. No model change.
- **Shares are calculated, never stored,** and rounded half up to 0.1 each on its own. They may add up to 99.9 or 100.1; the tool does not force them to 100.
- **No share of an empty part:** when no cell of a part is delivered (for example no "unknown" cell yet), its share is empty, not 0.
- **Facts:** the cells are facts on E5-5_06 with UD2 and UD7, so the total is their sum and is not repeated. The shares are per entity, because percentages do not add up across entities.
- **Key materials wait:** E5-4 and the key products of E5-5 need a list of key materials (UD6). Who makes that list is asked to the owner first.

## 2026-12-11 · Key materials (step 24b)

- **The group admin makes the list** (owner, 11 December 2026). It lives on the E5 section, so it follows the E5 lock and approval and is per period.
- **Kinds from the group's list:** E5_3 has no kinds in the catalogue; `datarequests.kinds.keys_of` builds them from the list (`km<id>.total`, `km<id>.secondary`). Grid, progress, form and the answer service all use it, so validation stays in one place.
- **Ids, not names, in the kind:** renaming a key material keeps the entity answers. Removing one with answers is refused.
- **Waiting for the group:** while the list is empty the question is open and not complete, with a short explanation in the grid.
- **UD6 is open:** its members are the group's list, so the facts test allows any member for UD6 only.

## 2026-12-11 · Key products (step 24c)

- **Group data, not entity data:** key products and their weights are filled in by the group admin on the E5 section, like the key materials list, so they follow the E5 lock and approval.
- **Rate from two weights:** the designed recyclability rate is the recyclable weight divided by the weight, per product and per packaging (plan E5, approved 10 December 2026). The application requirement text is not in `reference/`; the rule is the tool's choice and is shown on the screen.
- **No packaging is not 0 %:** both packaging weights empty means the product has no packaging; then there is no packaging rate.

## 2026-12-11 · Own workforce, part 1 (step 27)

- **Counts only:** the S1 questions ask numbers of people per entity, never data of a person (SPEC 8). Units in `WHOLE_NUMBER_UNITS` ("persons") take only whole numbers.
- **Add first, divide last:** every S1 percentage of a sub-consolidation or the group is the sum of numerators over the sum of denominators. A ratio only uses entities that gave both; an impossible count (a part above its whole) is listed and left out.
- **Country from the entity:** each entity is one country (owner, 10 December 2026), so there is no country dimension and no input per site.
- **Turnover:** average permanent headcount = (start + end) / 2; the entity gives the start (owner decision 4).
- **Questions switched on by the group:** `datarequests/conditions.py` lists questions that depend on a start question of the group. S1_5 (non-employees) only appears when the S1 section says yes (S1 AR 12). The check sits in `entity_status`, `save_answer` and the question page, so it cannot be skipped from the browser.
- **EEA split waits:** S1-7 paragraphs 24 (b), 24 (c) and 25 (a) need the official EEA list and a region list. The owner adds these files; until then the page says so and shows every country.

## 2026-12-11 · Own workforce, part 2 (step 27b)

- **Kinds switched on by the group:** `datarequests/conditions.py` now also lists kind parts (`KIND_CONDITIONS`). The kind `non_employee` of the health and safety questions only appears when non-employees are switched on. `kinds.keys_of` filters them, so the grid, the answer service and the question page follow. S1_8 depends on the adequate wage start question being "no".
- **Group asks per sub-topic and per country:** an `Ask` can name sub-topics (only asked when one is material) and can take one part per country of the group's active entities (`per_country`, S1-10). New ask kind `count` (whole number of people, stored in the amount) for top management.
- **Local currency:** S1_20 and S1_23 store the unit `local_currency`; the calculation uses the entity's currency and converts to EUR with the Cornerstone rates of the period year, as scope 3 does. No rate gives no EUR value and the entity is listed.
- **Gender pay gap weighted by hours:** the group figure is (sum of men's pay / sum of men's hours − same for women) / men's hourly pay, not the average of the entities' gaps.
- **Remuneration ratio:** only the ratio is a fact. The two amounts stay on the group's S1 page (group roles and auditor).

## 2026-12-11 · Group-only social topics (steps 27c to 27e)

- **Asks from the catalogue:** `disclosures.structure.from_catalogue(topic, kinds, parts)` builds the narrative requirements of S2, S3 and S4 from the official datapoint list. Every datapoint except GDR is a text ask; the tool names the yes/no datapoints. A datapoint marked conditional is optional. So adding a group-only topic is mostly catalogue data, texts and tests.
- **Leave out a whole topic:** `esrs.services.set_topic_omitted` sets the existing per-datapoint phase-in choice for every datapoint with a phase-in, with one reason and one log entry each. Only for S2, S3 and S4 (ESRS 1 paragraph 127 (a), as in the plan). Approval skips the policies, actions and targets checks when their GDR datapoint is left out.

## 2026-12-11 · G1 Business conduct, group part (step 28a)

- **No phase-in for G1:** the catalogue gives the G1 datapoints a phase-in only in the column *wave_one_other* ("prior to FY 2027"). ESRS 1 paragraph 127 (other undertakings, our group) does not name G1, so G1 is not in `WHOLE_TOPIC_PHASE_IN`.
- **Group page from the catalogue:** `from_catalogue` takes two new arguments: `sub_topics` (an ask counts only when one of its sub-topics is material, as `Ask.sub_topics` in S1) and `exclude` (datapoints that the tool asks elsewhere). Yes/no: G1-1_01, G1-1_02, G1-2_03.
- **Supplier categories (owner decision, 11 December 2026):** the group admin lists the main supplier categories with standard payment terms in whole days (0 to 365) and the SME terms only when different. Model `SupplierCategory` in the G1 section, logged, locked with the G1 approval. It is the new free dimension UD8 *Supplier category*, filled by the group like UD6.

## 2026-12-11 · G1 Business conduct, entity part (step 28b)

- **Entity questions (owner decision, 11 December 2026):** convictions, fines and political contributions come from the entities (additive, SPEC 5.6), not from the group. One number for convictions and sanctions together (paragraph 12). No start question for political contributions: every entity enters 0 explicitly.
- **Percentage within standard terms:** on the number of supplier invoices paid in the period (owner decision), not on their amount. Added first, divided last.
- **Type of recipient in UD2:** political party, elected representative or candidate, intermediary organisation. UD2 already holds members that never meet on one fact.
- **Two invoice counts on one datapoint:** both counts of G1_4 feed G1-6_04; the answer facts are told apart by their method (`G1_4:all_invoices`, `G1_4:within_terms`), the calculated percentage is its own fact.

## 2026-12-11 · Phase-in column of the group (step 29)

- **One column per period (owner decision, 11 December 2026):** model `esrs.PhaseInColumn`, set by the group admin on the BP-2 page, logged. It replaces `DisclosureSection.phase_in_category` (per topic, information only), which is removed.
- **Leave out only in that column:** `set_omitted` and `set_topic_omitted` refuse a datapoint without a phase-in in the group's column, and refuse everything while no column is chosen. Reporting again is always possible.
- **Old choices are kept:** a choice outside the column stays, is shown with a warning (`mismatched_omissions`) and blocks the approval of its topic. Nothing is deleted by the tool.
- **No year check yet:** whether the period still falls within "first two FY of reporting" is not checked.

## 2026-12-11 · Pollution (step 30a)

- **Owner's files, no external links:** the Annex II list and the SVHC hazard classes come from the owner's Excel files. They are kept unchanged in `reference/`, and `reference/tools/build_e2_lists.py` turns them into JSON. Both files say they are not yet checked; the JSON keeps the status `draft_unverified`, and the screens show a warning until a verified file replaces it.
- **Only names and media are used,** not the thresholds, so a misread threshold cannot change a figure.
- **Pollutants are a group list, like key materials:** E2_1 gets its kinds from the list (`pl<id>`). The same `keys_of` code serves both lists.
- **UD2 is open for pollutants:** its fixed members stay for the other topics; the facts test allows the group's pollutant names.

## 2026-12-12 · Administration area (step 40)

- **One area, own menu:** `administration.structure.BLOCKS` holds the four blocks (dimensions, security, application settings, metadata) and the action that shows each link. The start page and the left menu both read it. On the pages of the area (its own pages, the screens under `groups/<id>/` and the audit log) the left menu shows only the area; the reporting menu has one link to it.
- **No moves:** existing screens keep their URLs and rights. Phase-in, DMA thresholds and the lists of the group stay on their pages; the area links there, so there is one place to change each thing.
- **Group settings:** new action `MANAGE_GROUP_SETTINGS`, group admin only, refused once any period of the group has an approved `PeriodApproval` (the approved figures depend on currency and approach). Country and currency are checked against ISO codes (pycountry). The change is logged with old and new values.
- **Read only by design:** dimensions (`facts.dimensions`), roles (SPEC section 4), question catalogue and ESRS datapoints come from code and reference files. Editing them on screen would break "texts from the official source" (SPEC 3) and the frozen catalogue.

## 2026-12-12 · Substances of concern and SVHC (step 30b)

- **Start questions decide who answers:** three yes/no questions of the group (E2-5 paragraphs 18, 19 and 20), only when E2.4 is material. Paragraph 18 switches E2_3 and E2_4 on for the entities, paragraph 19 switches E2_5 on (`datarequests.conditions`); paragraph 20 asks the names of the SVHC as group text. Answers given before a "no" stay stored but do not count.
- **Hazard classes from the owner's file:** `reference/e2-svhc-hazard-classes.json` (draft) gives the nine classes; the tool uses the ids in lower case (`svhc01` to `svhc09`) as kind parts and as UD2 members, and their names as labels. A test checks the labels against the file.
- **One main hazard class per substance:** a substance with more than one hazard class is counted once, under its main class, so the SVHC total is the sum of the classes with no double counting. The question text says so.
- **SoC and SVHC are separate questions:** SVHC are also substances of concern, but ESRS asks both totals; the tool does not subtract or add them.
## 2026-12-12 · Step bars in ESRS order (step 39)

- **Group bar:** four steps for the whole report: Double materiality, Data request, Group disclosures and results, Review and approval. The data request step shows how many active entities submitted every theme ("12 of 25 entities submitted") and is done when all have. Step 3 is current on the ESRS overview, the group disclosures, the calculated metrics and the scope 3 overview; it is done when every disclosure section of the period is approved.
- **Entity bar:** the profile, then each theme of the entity, then Reviewed. A theme shows "x open", "Complete, not submitted" or "Submitted". E1 is only done when the scope 3 amounts are submitted too; until then it shows "Scope 3 amounts open". Without a data request the entity has no bar.
- **ESRS order:** themes sort with `datarequests.grid.topic_order` (ESRS 2, E1 to E5, S1 to S4, G1) everywhere: grids, start page, progress matrix, data quality and the Excel export. Before this they sorted alphabetically.
- **Menu unchanged:** the menu keeps its own list of links (`_menu_steps`); the bar is built separately (`_group_bar`), so the bar can follow the report without moving menu items.

## 2026-12-12 · Excel export (step 38)

- **Built from the facts layer:** the same facts as the CSV (rights included), so Excel and CSV never differ. Wide sheets pivot by datapoint, user-defined dimensions and unit; amounts in one cell are the sum over sites.
- **Only summable rows are added up** in group and sub-consolidation rows: answers and spend lines, emissions, energy, energy mix, water consumption, key material weights; never units percent, ratio, rate, days or emission factor. Shares and averages stay empty there and are on the group pages. An answer of the group itself sits on the group row.
- **Excel numbers are floats:** the sums are exact decimals in the tool; Excel shows 15 digits. The CSV keeps the full decimals.

## 2026-12-12 · Data quality overview (step 37)

- **Counts answers, not slots:** every stored answer counts once by its label (a kind is its own answer). Empty cells are not answers and are not counted; the progress matrix shows those.
- **Spend-based share from the latest run:** scope 3 results with a spend line, divided by all scope 3 results with a value. Without a run the page says so. Shares half up to 0.1 %, exact decimals (`review.quality`).

## 2026-12-12 · Progress matrix (step 36)

- **One table, replaces the old progress table:** the cells use `submissions.services.progress`, the same counts as the entity start page. A dash means the theme has no questions for that entity.
- **One filter:** a sub-consolidation and everything under it (`entity_ids_in_units`). No sorting or other filters ("keep it simple", owner).

## 2026-12-12 · Responsible name and question list (step 35)

- **A name, not a user:** one user per entity (owner decision), so `QuestionResponsible` holds free text per entity and requested question. Same rights and theme lock as the answers; every change in the audit trail.
- **Excel list in grid order:** the export builds each theme with `grid.build`, so rows and their order are the grid's. The last four columns are value, text, label, reason: the grid's paste order. Cells are text in the user's notation, so a paste back reads the same.
- **openpyxl** moves from the development to the runtime requirements (owner approval, 12 December 2026).

## 2026-12-12 · Scope 3 amounts in a grid (step 34)

- **Fixed rows:** every active spend category of the group is a row group with its lines and one empty line. The entity does not pick a category. An inactive category is only shown while it still has lines.
- **Same service, same checks:** the grid calls `save_line` and `delete_line` for every changed row inside one transaction; one error and nothing is stored. The old form endpoints stay for compatibility, the screen no longer uses them.
- **Paste:** the grid script reads its columns from `data-columns` (amount, currency, country, description, label, reason), so the scope 3 grid and the input grid share one script.
- **Rest category:** `SpendCategory.requires_description`, set by the group admin and logged. The share per entity is per currency only (no conversion), half up to 0.1 %.

## 2026-12-12 · Entity start page and help in the grid (step 33)

- **One block per theme on the start page:** the profile first, then each theme, then the scope 3 amounts when E1 is asked. Progress counts questions (not sites or kinds); a question is done when `QuestionStatus.complete` is true. The page reads the statuses once (`submissions.services.progress`).
- **Next step is a fixed order:** profile, first open theme, first complete theme not yet submitted, scope 3 amounts, done. The deadline shows calendar days left or late (`timezone.localdate()`).
- **Help panel is a hidden table row:** it sits under its row, so the grid stays one table. Paste and the arrow keys only use input rows that are visible (`tr[data-row]`), so they skip help rows and rows hidden by the filter (owner decision).
- **Upload from the grid uses the existing evidence endpoint:** a separate form per row outside the grid form (HTML does not allow nested forms), with a `next` link back to the help panel. The link is only followed on the same host. Rights and lock are the same as on the screen per question.
- **Upload waits for Save:** adding a file opens the page again, so the upload buttons are disabled while the grid has unsaved changes.
- **Not built:** folding per question (the filter covers it) and hiding the reason column (the reason also explains a 0); owner decision 12 December 2026.

## 2026-12-12 · Submission per theme (step 32)

- **Theme = topic of the question:** the same rule as the input grid (`grid.topic_of`). `EntitySubmission` gets a `theme`; one record per entity, period and theme.
- **The lock is decided on the server per theme:** `decide(..., theme=...)` for entity data. Without a theme, a change counts as a profile change, which is locked while any theme is submitted. Each answer, evidence file and grid save checks its own theme.
- **Profile locks with the first theme** (owner decision 1): every theme uses the sites, so changing them after a submission would change submitted answers.
- **Entity "Submitted" means every theme** (owner decision 2). `is_locked(entity, period)` without a theme now means this; review, the progress page and the step bar use it.
- **Calculation run and approval look at E1:** only E1 feeds the emission run, so the run records the entities with E1 submitted, and approval needs a run after the last E1 or scope 3 submission.
- **Existing submissions are kept:** the migration gives a submitted entity a submitted record for every theme of its period's data request.

## 2026-12-12 · Biodiversity (step 31)

- **Group only:** E4 has no entity grid. The group answers start questions, texts and two lists in the E4 section.
- **Offsets behind a start question:** E4-3_01 and E4-4_01 are only asked when the group says it uses biodiversity offsets. Without it, the group would have to mark five parts as not applicable.
- **One ask, mixed parts:** E4-3_01 is "narrative, monetary". The ask has text parts, and the part `financing` is an amount in EUR (`Ask.amount_parts`, `structure.part_kind`). This avoids two asks for one datapoint.
- **Locations link a site to an IRO:** the sites come from the entities' profiles and the IROs from the approved DMA. Only IROs in the own operations count (paragraph 19 (a)). A sensitive area needs its type and the activity, so (b) and (c) are always complete.
- **Metrics are the group's own:** name, unit, value and method as given; the tool stores the value exactly and does not calculate.

## 2026-12-11 · EEA split of S1-7 (step 27f)

- **Owner's list, no external link:** the EEA countries come from the owner's Excel file in `reference/lists/` (unchanged), with an extract built by `reference/tools/build_eea_list.py`; a test checks that the extract equals the file. Key: ISO alpha-2, as in the entity details.
- **Regions outside the EEA:** the group admin gives each non-EEA country of its entities a region (free text) in the S1 section (owner decision, 11 December 2026). Stored in `CountryRegion` per S1 section, so it is logged, locked with the approval and part of the approval record.

## 2026-12-12 · Load test and web server

- **Tools (approved by the owner, 12 December 2026):** Locust (development only) for the load test, gunicorn as the
  web server. The test runs with `CSRD_DEBUG=false`, so with secure cookies and https, as in production. Set-up,
  results and how to run it: `docs/load-test.md`.
- **Request cache:** `core.request_cache` keeps a read for one web request only; a change to a cached model clears it.
  Used for the group's start questions (`datarequests.conditions`). Outside a request there is no cache. Not used for
  roles and rights: those are read for every decision.
- **Lock order with the audit trail:** every audited change takes the audit lock (one hash chain), so audited changes
  already commit one at a time. A save of an answer and the calculation run take that lock before they read the rows
  they change or use; the answer lock is FOR NO KEY UPDATE. This prevents deadlocks, an error when two users fill the
  same empty cell, and an error when an answer is removed during a run.
- **Login stays slow on purpose:** Argon2 with Django's settings. 50 logins within 5 seconds take 2 to 3 seconds each;
  we accept that rather than weaken the password hashing.

## 2026-12-13 · ESRS 2 basis and the draft sustainability statement (steps 43 and 44)

- **ESRS 2 is a section like the topics:** `structure.GENERAL = "ESRS2"` is in `SECTION_TOPICS`, not in `TOPICS`, so menus, grids and themes of E1 to G1 do not change. `topic_status` treats ESRS 2 as material once the DMA is approved. No policies, actions or targets: the item pages give 404 for ESRS 2.
- **Derived, not stored as answers:** `disclosures/esrs2.py` computes BP-1_01, BP-1_04, BP-1_05, IRO-1_06, IRO-2_01, IRO-2_02 and IRO-2_05 on every view. The approval record keeps the values of that moment (`derived`).
- **New ask kind `percent`:** 0 to 100 with 2 decimals, stored in the answer amount (GOV-1_01, GOV-1_03, GOV-2_04). `Ask.unless_material` asks IRO-2_03 only when E1 is not material.
- **Word with python-docx:** the statement (`facts/statement.py`) reads the fact layer and the answers; it stores nothing. Numbers are the sums of the comparison (`compare._totals`) without the group's own answers, which are shown as answers. Members of the user-defined dimensions are shown by their key, as on the comparison page. Button on the BP-2 overview; group roles only (`VIEW_GROUP`); each download is an `EXPORT` in the audit trail.

## 2026-12-13 · Entity tree like OneStream (step 45)

- **Display only:** `ReportingGroup.cons_name` and `ConsolidationUnit.cons_name` give "<name> (cons)" from the language file. Stored names, facts and the `parent` column of the export do not change.
- **Holding with its own figures:** a sub-consolidation and an entity with the same name. `tenancy.structure.tree` lists that entity first under its sub-consolidation (`holding: True`).
- **Excel wide sheets:** a tree row is now (label, depth, members, own name). The own name links the facts that sit on the row itself, so a sub-consolidation "Holding A (cons)" never takes the own figures of the entity "Holding A".
- **Expand and collapse:** `core/static/core/tree.js` hides and shows rows on the screen only.

## 2026-12-13 · GHG accounts like OneStream (step 46)

- **Read model on the run:** `calculations/accounts.py` builds the account tree from the stored `EmissionResult` rows of one run. Nothing is stored. Leaves: scope 1 and 2 by question and kind; scope 3 by category and then spend category (category 3 by question and kind).
- **Two totals, one tree:** scope 2 has two methods, so the tree has two scope 2 parents and two totals on top (location-based and market-based) instead of one root.
- **Same code on screen and in Excel:** the emissions page (node chosen with `?scope=`) and the sheet "GHG accounts" (a column per node of the entity tree) both call `accounts.build`.

## 2026-12-13 · Account and dimension trees (step 47)

- **Read model on the fact layer:** `facts/hierarchy.py` builds, per topic and node of the entity tree, the accounts (datapoints under their disclosure requirement) and per account the UD trees. Nothing is stored.
- **Parents:** `ACCOUNT_CHILDREN` lists where the ESRS builds an account from others (E1-7, S1-5_01) and the tool's own GHG totals. A parent with summable facts of its own shows them (E1-7_01 also holds energy that is not split yet), else the sum of its children.
- **UD trees:** `UD_TREES` with totals per UD. Pollutants and supplier categories have no total. Only summable facts (`xlsx.summable`) add up; a share or rate shows only where there is one value.
- **Row keys** carry the parent path, because one account can sit under two parents (E1-8_01 under both GHG totals).

## 2026-12-13 · Consolidation logic per account (step 48)

- **Account catalogue** (`facts/account_catalogue.py`, version 1): per datapoint the account type (flow, stock, ratio, text, from the official data type with fixed exceptions for stocks and averages), is consolidated (no for text, dates and years), is intercompany (always no, SPEC 6.3) and FX rate (average for money over the period, closing for balances; one Cornerstone rate per year, so no CTA). In code, not in the database: nobody edits it on screen, and a change is a new version with tests.
- **Dimension constraints:** one branch per UD and account (topic defaults plus account overrides). `violations(facts)` lists every fact outside its branch; tests check the fixtures and every UD that a question puts on its datapoint. The tree shows only the allowed UDs, each under a Top member that adds up its branch (the Top of a ratio is the ratio of the account).
- **Columns** Local, Translated, Share, Elimination, Consolidated on the Accounts and dimensions page. Rows of money are in EUR (`working_conditions.to_eur`); Local is empty when the node mixes currencies, and "No rate" shows a missing Cornerstone rate. Share is 100% and Elimination 0 by rule (SPEC 5.1, 6.3), shown so the logic is visible.
- **Ratios at a node** (`facts/consolidation.node_ratios`): the existing calculation modules over the entities of the node (workforce, working conditions, business conduct, waste), so numerators and denominators add up first. The value lists of the fact layer are shared functions (`conditions_values`, `conduct_values`, `waste_shares`), so a node and an entity use the same metrics. The inputs of a ratio account show per kind and never add up together (this fixes the sum of S1_3 + S1_4 and of all invoices + invoices within terms in step 47).
- **Flow** for permanent employees (S1-5_03): opening (S1_3), other movements (calculated), leavers (negative, S1_4), closing. Only when every entity under the node gave opening and leavers.
- Read model only: facts, exports and calculation rules do not change.

## 2026-12-13 · Consolidation columns in Excel (step 49)

- **Excel sheet *Accounts and dimensions*** in the group export (`facts/xlsx._hierarchy_sheet`): one long table (node, topic, account, unit, Local, Local unit, Translated (EUR), Share, Elimination, Consolidated) instead of a wide sheet, because each node has its own tree and the table can be filtered in Excel. The rows come from `facts/views._node_rows`, the same call as the page, so screen and file cannot differ. Values stay numbers; an empty cell is no value.
- **Flow stays for permanent employees only** (owner decision): temporary employees and non-employees have no opening or leavers in the data request, and the owner chose not to ask new counts.

## 2026-12-13 · Tour for new entity users (step 50)

- **Five fixed cards** (`accounts/tour.py`, texts `tour.*` in `en.json`) on one page with Next, Back and Skip. Plain server pages, no script and no overlay, so the tour works with the keyboard and does not break when a screen changes.
- **When:** the start page sends a user with an active entity role to the tour while `User.tour_done_at` is empty. The security middleware runs first, so the tour only comes after the own password and two-factor. Group roles open it only with *Tour* in the top bar.
- **Stored and logged once:** finishing or skipping sets `tour_done_at` and writes one audit entry (outcome finished or skipped). Opening the tour again later changes nothing.
- The cards show no data and change no rights. The last card differs for an entity manager (submits) and an entity user (tells the manager).

## 2026-12-14 · Calm top bar, Save and close, approval on click (step 51)

- **One save helper** (`core/saving.py`): every edit form posts `_after=stay` or `_after=close`; the view redirects to its own page or to the list. The buttons come from `patterns/save_buttons.html` (parameter `form_id` for buttons outside the form).
- **No browser validation:** every form has `novalidate`, so the browser never shows a message in its own language. The server message comes from `en.json`.
- **Open points on click:** approve and submit buttons are always active. A refused click redirects with `?check=1` and the page then lists what is missing, grouped per page with a *Go to* link. The check is the same server check as before.
- **Country and currency** are dropdowns from `core/choices.py` (pycountry for countries; the codes with an exchange rate plus EUR for currencies).

## 2026-12-14 · The DMA first and a path per topic (step 52)

- **Rule on the server:** `esrs.services.set_group_column` and `set_omitted` refuse before the DMA is approved, and leaving out refuses for a topic that is not material. The lock in the menu and the block panels only explain this.
- **Path per topic is computed, not stored** (`core/flow.py`): each step reads existing data (DMA status, phase-in column, disclosure section, submissions per theme, calculation runs). `period_facts` reads what all topics share once, so the BP-2 matrix stays fast with many topics.
- **Compact DMA scores without script:** radio buttons styled as segments; the meaning of the chosen score is shown with CSS `:has()`. Without `:has()` the full scale below still explains every score.

## 2026-12-14 · Admin input, Explanation, drilldown, moving in the tree (step 53)

- **Admin input in the policy, not in the views:** `access.policy.decide` allows `EDIT_ENTITY_DATA` and `EDIT_SCOPE3` for the group admin after the same lock checks; `SUBMIT_*` still needs the entity manager. Every service that changes entity data adds the audit reason from `entered_for_entity_note`.
- **Explanation reuses `Answer.reason` and `SpendLine.reason`:** same meaning, no migration. The export puts it in Text after any text answer.
- **Drilldown is links and a filter:** the group table links to the entity page with `?scope=`; each line links to `#row-<key>` in the grid or `#line-<id>` in the scope 3 grid. No new queries on stored results.
- **Moving nodes is one service** (`tenancy.services.move_in_structure`) behind both drag and drop (a small script that posts a hidden form) and *Move to* (a plain form). The model `clean` methods keep refusing cycles and other groups.

## Open · Hosting

- EU only. Not needed for step 02 (everything runs locally and in CI). Proposal: Scaleway (Amsterdam or Paris), with managed PostgreSQL and S3-compatible object storage for evidence files. Decide before the first test environment.

## 2026-12-14 · Security fixes after the audit of 13 December (F1, F2, F7, S1)

- **Login on every page:** Django's `LoginRequiredMiddleware`; only the login page is marked `@login_not_required`. Every export view also calls `require(...)` as its first step, before it looks up the period.
- **Session limit (SPEC 8, v0.60):** 8 hours after login, also when the user is active. At login the session stores `login_at` and gets a fixed end date (`set_expiry(datetime)`), which later saves do not move. `accounts.middleware.SessionLifetimeMiddleware` ends older sessions and sessions without `login_at`, and sends the user to the login page with an explanation. After the deploy every user logs in once more.
- **User management per group:** a group admin resets the password or two-step login only of users whose roles are all in the own group, and gives roles only to users with no role or a role in the own group (`accounts.services.can_reset_login_of`, `can_manage_roles_of`). A user with roles in more groups (for example the consultant) is reset by support. Other users give 404 on the user screens.
- **Refused access to another tenant:** the audit entry, which goes to the user's own tenant, stores only the type and id of the other tenant's object, not its name.
- **Still open from the audit:** see `docs/security-audit-2026-12-13.md` (database roles and RLS, F3, F4, F5, F8, S2, S3).


## 2026-12-14 · Security fixes, second round (F3, F4, F5, F8, S2, S3, L4)

- **F3:** `core.views.permission_denied` answers 404 (the normal not-found page) when the reason is `access.other_tenant`. An existing id of another customer now looks the same as a free id. The refused attempt is still logged.
- **F4:** one audit hash chain per tenant. `record()` links to the previous entry of the same tenant; `verify_chain(tenant)` checks one chain, `verify_chain()` checks all. The audit page counts only the own chain. Existing development databases have the old single chain: reload the fixture (no production data exists).
- **F8:** `AuditLogEntry.group` (nullable, filled from the object: group, entity or period). The audit page and CSV show entries of the own group, plus account events (login, password, role) of users who have a role in the group (`audit.services.entries_for_group`). The group is not part of the hash, so the hash format is unchanged.
- **F5:** `Tenant.is_active=False` blocks the customer: `decide()` refuses, the login form refuses, and `SessionLifetimeMiddleware` ends open sessions at once.
- **S2, S3:** `accounts.services.end_sessions(user)` deletes the server sessions of a user (the session store has no user column, so it matches on the user id; fine for tens of users). Used after a password reset and a two-step reset. New: *Log out everywhere* in My settings, and for the group admin on the user page (same rule as the other resets, F7). A list of sessions per user was not built.
- **L4:** `CSRD_DEBUG` defaults to `false`. Start-up fails when debug is on and `CSRD_ALLOWED_HOSTS` has a non-local host. `make`, CI and pytest (`pytest-env`) set `CSRD_DEBUG=true` for local work.
- **Not done on purpose:** D1 to D5 (database roles, `tenant_id` everywhere, RLS: own task later), B1 (hosting), B2 and B3 (restore and delete one customer: need hosting and a reviewed procedure; F4 is the first step).
- **SPEC:** *Log out everywhere* and the customer block are not in `SPEC.md` yet. Proposal for the owner: add both to section 8.

## 2026-12-14 · Sidebar as a four-phase stage plan (step 54)

- The group menu is built by `core.context_processors._stage_plan`: four phases, one accordion per topic. The menu only shows; the server still decides (SPEC 4).
- Phase-in stays after the DMA (SPEC 5.6, step 52). The owner did not approve phase-in as a draft before the DMA.
- The group step bar shows only inside a topic. "Accounts and dimensions" stays in the menu without a number until the owner decides where master data lives.
- Not in this step: "N open" counts, entity menu profile, Company profile, Completeness page.
- **SPEC:** section 8 should describe the four phases. Proposal for the owner; `SPEC.md` is not changed.

## 2026-12-15 · Scoping status and phase-in until a year (step 60, review cluster A)

- The scoping status of a datapoint is derived, not stored (`esrs.scoping`): entity level when the facts layer gets it from entity answers, group level when only the group fills it in, excluded when a phase-in choice leaves it out. A stored status would be a second truth next to `PhaseInChoice` and the question catalogue.
- `catalogue.where_in_tool` also reads `facts.mapping.all_datapoints()`, so the overview cannot drift from what the tool really reports.
- An excluded datapoint switches its entity questions off in `datarequests.conditions.condition_met`, the same hook as the start questions of step 27b. So the grid, completeness, submission, facts and exports all follow without new code paths. The left-out datapoints are read once per web request (request cache, cleared on a change of `PhaseInChoice`).
- `PhaseInColumn.first_reporting_year`: the relative phase-ins ("first two FY of reporting") need it. The tool reads only "prior to FY yyyy" and "first N FY of reporting". It does not judge a phase-in that covers part of a datapoint.
- Not done: central entry at group level of entity data (owner decision 15 December 2026), GDR-M.

## 2026-12-15 · Texts, status, read view and Approve check (step 62, review cluster C)

- The official text is laid out by a small parser (`core.legal_text`), not by hand-made HTML in `reference/`. A point starts only after ":" or ";" (or after "." when it is the next expected letter), so a reference such as "paragraph 3 (b)" stays in the sentence. A test checks on every ESRS 2 and E1 paragraph that no word is lost.
- The status per disclosure requirement is derived from `services.problems()` and the saved answers. A stored status would be a second truth.
- The bug "Approve with an empty incentive scheme description" came from the catalogue: GOV-2 datapoints are *conditional*, so they were optional (step 43 rule). The fix is a start question (paragraph 14) instead of making every conditional datapoint required.
- The step 51 rule "no list before the click" now applies only to the DMA, the period and entity submission. On a topic page the list shows before the click and Approve is off; the server still refuses an incomplete approval.

## 2026-12-15 · Spotlight tour, sites page and grid header (step 63, review cluster D)

- The tour is a small script without a library. The server stores the five steps (texts and URLs of the user's own pages) in the session when the tour starts; a page opened with `?tour=<n>` gets them through a context processor. The steps point at `data-tour` attributes, so a changed screen does not break the tour: a missing element shows the text in the middle.
- The cards page stays as a fallback without JavaScript, and for users without an entity or a data request.
- The country list uses pycountry, the same as the entity and group forms (step 51). The service also checks the code, so the rule holds outside the form.
- The bottom save bar of the grid was removed: the top command bar is sticky, so one set of buttons is always in view.

## 2026-12-15 · Sheet-like grid, evidence per row, own generation (step 64, review cluster E)

- Own generation is split with a new question E1_13 (fed into the grid) instead of two kinds on E1_6. A new key leaves every E1_6 answer valid: without E1_13 all of it is own use, as before.
- When E1_13 is more than E1_6 the engine flags both lines (`exported_exceeds`) and counts neither, the same pattern as `goo_exceeds`. It never caps a value.
- The source reference is a field on the answer, not an attachment: it is part of the answer and its audit trail. It does not satisfy "evidence required" (SPEC 5.3): an auditor still needs the file.
- Opening an evidence file is logged as an export. The file is served only through the view, which checks the read right on the entity and the period.
- The supplier factor keeps its source and version in the answer text; the calculation line points to that answer (`factor_basis`).

## 2026-12-15 · Entity stage plan and compact grid (step 65)

- Accordion groups follow the disclosure requirement of the question (code and official title from `reference/esrs-datapoints-2026-1563.json`), so no ESRS wording is written by hand. Only E1 has groups chosen by the tool (`datarequests/groups.py`); they show the DR codes next to the name. A new question is never hidden: it lands in its own DR group.
- Tabs per location live in one table with one `tbody` per tab. Paste and arrow keys work inside the active tab; a tab or group that is hidden is skipped. Without JavaScript every row is visible.
- The profile section is no longer part of a theme grid. `grid.build` returns the section of the requested theme only; the profile has its own screen (step 1).
- The entity step bar was removed instead of the sidebar numbering, because the sidebar now shows the same status ("n open", tick). `_entity_steps` stays for the tests and the tour.


## 2026-12-15 · Two open periods (step 66)

- A group may have at most two open periods (`tenancy.services.MAX_OPEN_PERIODS`). The owner chose this instead of a comparative column to fill in: comparatives are only changed in the previous period itself.
- No change to the access rules was needed: every edit check already takes the period (from the call or the top bar), so locks, submissions and rights stay per period.
- When two periods are open, the top bar period choice is marked and the grids name the period, so nobody types in the wrong year.

## 2026-12-15 · One table style (step 67)

- Every table uses the base rules on `table`, `th` and `td` in `app.css`. Shared row classes: `tr.section` (grey section row), `tr.part` (indented component), `tr.total` (bold total). `table.figures` right-aligns every column but the first. Existing names (`group-head`, `group-row`, `subtotal`, `kind-row`, `requirement`, `node`) map to the same look, so no template had to be rewritten only to rename a class.
- Removed: tables without vertical lines (`plain`, `report-table` borders), zebra rows, the shade per question block (step 64) and the thick borders above groups and subtotals. Colours are tokens (`--cell-line`, `--cell-head`, `--cell-section`, `--cell-input`, `--cell-calc`).
- `border-collapse: separate` with borders on the right and bottom of each cell, so the table can have rounded corners and sticky headers keep working.

## 2026-12-15 · Input grid in the style of the Excel formats (step 68)

- The Data ID comes from `facts.mapping.question_datapoint`, the same mapping as the facts layer, so no datapoint ID is typed by hand.
- A source reference now counts as evidence (owner, 15 December 2026: "a bit of trust does no harm"). The rule lives in one place for completeness (`services.entity_status`) and in the grid row; this replaces the step 64 decision.
- The explanation input moved into the help row. It stays in the same form, so Save and paste still reach it; the keyboard skips it while the row is closed.
- Data quality starts empty; Save stores `measured` for a value without a label, as the default was before.
- Instruction lines are optional texts per group (`grid.intro.<topic>.<group>`); a group without one shows none.

## 2026-12-15 · Matrix for questions with two axes (step 69)

- A matrix is a view on the same rows (`grid.Matrix`); no model change. A question is a matrix when every kind has two parts from the catalogue axes (`kinds.is_matrix_question`). Kinds from a group list (key materials, pollutants) stay a list.
- Block fields `bl-`, `bs-` and `br-` set data quality, source and explanation of every cell of the block in `grid.save`, before the normal checks. Not applicable is left out of the block choice, because it belongs to a whole slot.
- Evidence per block: a file or source on any cell covers the block, in the grid and in `services.entity_status`. A new file is linked to the first answered cell.
- Totals are shown, never stored, and only from saved values (owner: no live values; Save calculates).

## 2026-12-15 · Save also calculates (step 70)

- The E1 grid always runs `calculations.services.preview_entity` on the saved answers (as the old *Calculate* did) and shows MWh and t CO2e per row. S1 and E5 show the summary table of the result page (`_workforce_summary.html`, `_waste_summary.html`), built by the same context functions, so the numbers cannot differ.
- No live values: the owner wants a clear split between typing and Save. A posted `action=calculate` from an old page is treated as Save.
- The preview is never stored and starts no calculation run; the official run stays with the group admin.

## 2026-12-15 · Source and evidence once per group (step 71)

- The owner found that evidence was asked too often. Source, explanation and evidence now sit once at the bottom of each accordion group of the grid (`grid.Group`, fields `gs-<key>` and `gr-<key>`, key = location and group name). No model change: `grid._apply_group_fields` writes the group values to every answered row of the group in `grid.save`, so the checks, locks and audit trail are the same as before.
- A row keeps its own source or explanation (typed under `?`) when it differs from the group's old value; the group value then does not overwrite it.
- Evidence per group: a file or source on any answer of the group covers the group, in the grid (`_evidence_per_block`) and in `services.entity_status` (`_evidence_per_group`, key = topic, group and location). This replaces the per-block rule of step 69. A new file is linked to the first answered row of the group.
- Missing evidence counts as one open item on the group, not on every row. Data quality stays per row; the matrix keeps one data quality per block (`bl-`).

## 2026-12-15 · Calmer E1 grid (step 72)

- Layout only. A text that belongs to a number is a `tr.detail-line` under its row; `grid.js` treats the help row and the text line as parts of the row (`partsOf`, `ownerRow`), so paste, arrow keys and the filter work as before.
- Lines without inputs in a column (text line, subtotal, question heading) get one empty cell per column (`tail_cells` from the view) instead of a colspan, so every column line runs through. The group fields are three rows; the field spans Value up to Data quality (`foot_span`) and the check sits in the Check column.
- *MWh* and *t CO2e* in the grid use two decimals (`views.GRID_PLACES`), display only; the formula tooltip and the results page keep three. Values are never rounded when stored.

## 2026-12-15 · Navy column headers and table titles (step 73)

- The owner chose option 5 of five colour suggestions. The token `--cell-head` is now navy (#34495f) with `--cell-head-ink` white. The base rule applies to every `thead th` and to every row that has only `th` cells, so no template changed. Group and section rows keep the light grey (`--cell-section`); a `th` that labels a row keeps it too.
- Titles: an `h2` that has a table after it in the same block, and the matrix title in the grid, are navy bars. This uses `:has()` (supported by current desktop browsers; an older browser just shows the plain title).

## 2026-12-15 · Scope 3 categories 9 to 15: spec, factors and status (step 74)

- The owner decided that every scope 3 category 9 to 15 gets its own input and method in the tool (SPEC 6.7). Step 74 only records the spec, loads the factors and lets every category be *relevant*; the grids and calculations follow in steps 75 to 80.
- New factor library *CO2emissiefactoren.nl (freight and waste)*, from the same 2026 file as scope 1 and 2. Several row names appear in more than one section (for example *Vrachtwagen LZV* for bulk and containers), so `extract_co2emissiefactoren_by_section` finds each row by section and name, and checks the column header in the map against the file.
- Freight: column *Totaal (WTW)*, unit tonne-km, no country (the factor belongs to the vehicle). WTW instead of TTW, so electric rail is not 0; the GHG Protocol minimum (scope 1 and 2 of the carrier) is inside WTW.
- Waste: column *GHG protocol (inzameling en verwerking)*, unit tonne, location NL. It counts only collection and transport for recycling and for incineration with energy recovery, and the combustion for incineration without energy recovery (Technical Guidance, category 5). Avoided emissions are never loaded; a test checks that no waste factor is negative.
- Factor codes have at most 50 characters (`EmissionFactor.code`), so incineration with energy recovery is `waste.wte.*` and without it `waste.incineration.*`.
- Method keys per category are in `scope3.models.DOWNSTREAM_METHODS`; the overview shows their texts from the language file.

## 2026-12-16 · Entity codes and the process per sub-consolidation (step 82)

- Three levels in the tool, stored with as little as possible: the group is the *Group report*, a sub-consolidation is *DMA scope* or *adds up only* (`ConsolidationUnit.process`), an entity is *Detailed information only*. No separate workflow tree: with about 25 entities a field on the node is enough, and an entity never belongs to two profiles.
- The DMA context of an entity is derived (`Entity.dma_node`), never stored.
- Codes are optional and unique per group within a kind. They are display only in this step.
- `Entity.parent_entity` was unused and is removed, so the tree has one definition.

## 2026-12-16 · Node in view and the menu per level (step 83)

- The node in view (POV) is the group, a sub-consolidation or an entity. A page with a node in its address (an entity page, a sub-consolidation overview) wins; otherwise the choice of the user, kept in the session like the period; otherwise the group. An entity chosen in the selector opens its own page, so on a group page the menu stays that of the group.
- The choice only changes what is shown. `core.views.select_pov` refuses nodes of other groups (404) and, for entity roles, everything except their own entities (403). The sub-consolidation overview needs the right to view the group.
- Menu per level: group = the four phases plus a *Sub-holdings* block (only when a DMA scope exists); DMA scope = overview, DMA, data request and its entities; adds-up-only = overview and its entities; entity = only that entity (stage plan). A context card shows the path, the level and the way up.
- Until the DMA is split per sub-holding (step B), the DMA and data request links of a DMA scope open the pages of the whole group; the overview page says so.
- The choice is kept in the session, not on the user: no migration and nothing to audit, the same as the period.

## 2026-12-16 · The sub-holding manager role (step 84)

- A new role *Sub-holding manager* is bound to one sub-consolidation with process *DMA scope* (`RoleAssignment.unit`). One check constraint makes the scope exact: group roles have no entity and no unit, entity roles have an entity, the manager has a unit.
- The manager reads all data of the entities under their unit (`entities_visible_to`), may write review comments there like a reviewer, and may not enter or submit data (read-only, the same as the reviewer). Group pages, other units and the group (top) DMA stay closed.
- For the DMA of their own unit the manager may view, edit and approve. Reopening an approved DMA stays with the group admin, with a reason in the log. The data request is started by the group admin only.
- `MaterialityAssessment.period` is now a foreign key with an optional `unit`, so a period can hold the group DMA plus one DMA per DMA scope (step 85 fills these). Code that means the group DMA uses `period.materiality_assessment`, which looks up the row without a unit.
- A unit cannot leave *DMA scope* while it still has managers, so no role points to a unit without a DMA.

## 2026-12-16 · The DMA per sub-holding (step 85)

- With at least one DMA scope in the group, each DMA scope has its own `MaterialityAssessment` (`unit` set). The DMA of the group (`unit` empty) is then not filled in or approved by hand: it only holds the shared thresholds until step 86 derives it. Without DMA scopes nothing changes.
- One pair of thresholds for all sub-holdings, stored on the group row and copied to every sub-holding row. They cannot change while a sub-holding DMA is approved. Each DMA keeps reading its own row, so scoring code is unchanged.
- `ConsolidationUnit.dma_from`: a sub-consolidation that is not a DMA scope can follow a DMA scope elsewhere in the tree. `Entity.dma_node` is the nearest DMA scope above, else the `dma_from` of the nearest unit above. A followed scope keeps its process.
- Rights are asked about the DMA's own target (`services.target_of`): the sub-consolidation for a sub-holding DMA, else the group. "Applies to" of a sub-holding DMA only reaches its own entities and those of the sub-consolidations that follow it.
- Readers that mean the group DMA use `group_assessment(period)` or filter on `unit` empty; a test searches the code for direct reads. Rollover copies every DMA of the period.
- Not yet: the derived group DMA and the group readers in unit mode (step 86), the data request per sub-holding (step 87). Until then a group with DMA scopes shows "DMA not approved" in the group flow.

## 2026-12-17 · A DMA on any node, and the sub-holding manager fills in (step 84b)

- Owner decision of 17 December 2026: any node can have its own DMA, also a bottom entity. Such an entity fills in all data questions, as every entity does; policies, actions, targets and disclosures stay at the top.
- `Entity.own_dma` and `MaterialityAssessment.entity` (never together with `unit`). The DMA of an entity is filled in and approved by its entity manager and the group admin; only the group admin reopens. Group roles and a sub-holding manager above the entity read it; the entity user does not.
- The sub-holding manager fills in the data of the entities under the own sub-consolidation, under the same locks as the group admin (step 53), and never submits. The audit reason is *Entered by the sub-holding manager for the entity.*
- The group DMA is the row without unit and without entity. A group with an entity that has its own DMA counts as a group whose DMA follows from its parts, as with DMA scopes.
- The screens for an entity DMA, nested DMAs and the rule which DMA applies to an entity follow in step 85b.

## 2026-12-17 · A DMA on any node, nested scopes, which DMA applies (step 85b)

- DMA scopes may now sit inside each other. The rule of step 82 (no scope under a scope) is removed. The nearest DMA applies to an entity: `Entity.dma_owner` is the entity itself when it has its own DMA, else the nearest DMA scope above it, else the *DMA from* of the nearest sub-consolidation above it, else none (the top).
- `structure.dma_coverage(unit)` gives what a DMA scope covers: everything under it and under the units that follow it, except DMA scopes inside it and entities with their own DMA. "Applies to" of a sub-holding DMA is limited to this set; the DMA of an entity only covers that entity.
- A default "applies to" of a sub-holding or entity DMA is written out in the approval record as the nodes covered on the day of approval, so the data request and the derived top DMA never read "all" for a part of the group. The group DMA keeps "all".
- Rights: the manager of an outer DMA scope reads the DMA of an inner one but only its own manager fills it in and approves it.
- `Entity.own_dma` is set on the entity screen by the group admin; it cannot be removed while the entity has a DMA. The group page lists sub-holdings and entities with their DMA state.
- Not yet: the menu link to an entity DMA (step 88), the derived top DMA (step 86), the data request per DMA (step 87).

## 2026-12-17 · The derived DMA of the top (step 86)

- In a group with at least one DMA scope or an entity with its own DMA, the DMA of the top (the row without unit and entity) is not filled in by hand. The group admin approves it once every needed DMA is approved: each DMA scope that covers an active entity, and each active entity with its own DMA. A DMA without active entities does not block.
- On approval the tool stores the derived DMA: per sub-topic the highest impact score and the highest financial score of the approved DMAs, judged with the one pair of thresholds of the group. The justification is a fixed line from the language file that lists the scores per DMA. Entity-specific topics of a part come over as their own rows, named with the part.
- "Applies to" of a derived sub-topic is, per entity, the DMA that applies to it (taken from the stored scope of each approved DMA), plus the entities without a DMA of their own, which follow the top. When it is not all entities, the row is kept as a list of entities.
- The IROs stay with the part. A derived item has no IROs of its own but a link `derived_from` to the material items it comes from; `materiality.services.iros_of` is the one way to read the IROs of any item, used by ESRS 2, the disclosures per topic, the report and the Word statement.
- Reopening a DMA of a part sets the approved top back to draft, with the part named in the reason and in the audit trail. Approving again rebuilds the derived rows. Rollover copies only the thresholds of the derived top; it is derived again in the new period.
- The report shows `Covers the entities of: ...` with the names of the DMAs behind a sub-topic that is not for all entities, in the DMA table, Excel, Word and the statement. The text comes from the stored data.
- Not yet: the data request per DMA (step 87) and the menu (step 88).

## Step 87: dates per sub-consolidation (17 Dec 2026)
One data request per period. A `UnitSchedule` row gives a sub-consolidation its own open-on date and deadline; the nearest one above an entity applies, else the request deadline. The open-on date does not lock entry (owner choice), so no rights change. The request can only start after the top DMA is approved, and that needs all part-DMAs approved (step 86).

## Step 88: menu and start page (17 Dec 2026)
No new rights. The entity menu shows the DMA link only when `decide(VIEW_DMA)` allows it; the start page of a DMA scope shows DMA status and dates read only.

## 2026-12-15 · Consistent layout of every input screen (step 75)

- Unit in its own column everywhere (`grid.col.unit`, `td.unit-cell`); the value cell holds only the input. Subtotals put the number under *Value* and the unit under *Unit* (`tail_cells_after_unit`).
- A matrix names its row axis (`grid.matrix.rows.<question>`, for example *Contract*) and shows the unit per line. `Matrix.mixed_units` is true when lines have different units; then there is no total row and no total column, because euros and hours cannot be added (found in S1-15). Display only; stored values do not change.
- The `?` help opens a fixed side panel on the right (owner chose suggestion 4 with the style of suggestion 3): two headings, *What are we asking?* and *Example* under a dashed line, then evidence and own source. One panel at a time; Escape or × closes it. The question detail screen keeps the four headings.
- Column headers are centred by one CSS rule set; row labels (`th[scope=row]`) stay left.
- One Save per page instead of a Save per table row: scope 3 of the group (`scope3:group_save`), water stress (`in_area-<site>`), reporting periods (`tenancy:period_status_all`), topic questions such as E1-4 (`value-<switch>`). Each bulk save runs in one transaction and saves only changed rows through the existing services, so rights, locks and the audit trail (one entry per change) are the same. The old single-row endpoints stay for older forms and tests. Periods that close are saved before periods that open, so one Save can close one period and open another within the two-open-periods rule.
- Every edit form uses `patterns/save_buttons.html` (*Save* and *Save and close*, `core.saving.after_save`).
- Group tables (narrative requirements, key materials, supplier categories, key products, pollutants, biodiversity, water stress) use the `input-sheet` style with yellow input cells; the add row is the last row of the table, with its form outside the table (`form=` attribute).
- Policy, action and target forms are split in titled blocks (`blocks` on the form); the ESRS datapoint code is a small tag next to the label (`field.datapoint_id`) instead of text in the help line.
- Older question catalogue versions (v1, v2) used question keys that later versions renamed; the version page now shows a fixed note instead of failing on the missing text.
- Scope 3 categories 9 to 15 move to steps 76 to 81.
- Owner feedback 16 December 2026: in the grid the column header row repeats right above the first rows after a matrix (`head_before` on the row, `_grid_head_cells.html`); a topic that starts with a matrix has no header at the top. Policies, actions and targets are added from a last table row (name, then *Add*), like key materials; the name opens the full form (`?name=`). The collapsible ESRS text is called *Show the text of the ESRS regulation* and names the standards and the regulation of the period.
- Owner feedback 16 December 2026: the matrix header had its own lighter navy (#4a6078), the same colour as the lines between header cells, so its grid lines vanished. Removed: every column header is `--cell-head` with `--cell-head-line` between cells. Checked every screen with a script (colour and alignment of every `th`): the only other fills are the light grey group rows and the white row labels of the group fields, both intended. `td.unit-cell` is centred everywhere.
- Owner feedback 16 December 2026: the data quality of a matrix block is a yellow cell in its own row of the matrix (`tr.block-quality`), like every other input, not a form line under the table.
- Owner choice 16 December 2026 (option 2a): source, evidence and explanation of a group are one row of the sheet (`tr.group-foot.first`): label *Source and evidence* (tooltip: applies to every answer in the group), *Source* under Value and Unit, evidence under Data quality, the check, and *Explanation* under the last columns. A grid without MWh columns (S1, E5) keeps one row too: Source under Value, evidence under Unit, Explanation under Data quality, then the check (16 December 2026). More than one file per group is possible (each upload is one `evidence_add` call); the cell shows *Upload file*, or *N files* with a list (open, *Replace*, *Upload another file*).
