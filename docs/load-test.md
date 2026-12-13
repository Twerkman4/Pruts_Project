# Load test

SPEC section 8 and 10: the tool stays fast with at least **50 concurrent users**. This page has the set-up, the
results before and after the fixes, and how to run the test again (for example on the EU hosting, when it is chosen).

**Result (12 December 2026):** passed at 50 users, with no errors, also after PR 31 and 33. Also no errors at 100 users, but slower there,
because the test machine ran out of processor time.

## Target numbers (approved by the owner, 12 December 2026)

| What | Target at 50 users |
|---|---|
| Pages | 95% within 1 second |
| Saves (grid, scope 3 amount, comment, submit) | 95% within 1.5 seconds |
| Calculation run for 25 entities | within 10 seconds |
| Errors | none |

## Set-up

- **Data:** `manage.py load_loadtest_data` makes one fictional group the size of the real one (SPEC 5.1: about 25
  entities in three fields): 25 entities in 3 sub-consolidations, 3 sites each, an approved DMA with E1, E3, E5, S1 and
  G1 material, a started data request with energy answers, and 10 scope 3 amounts per entity. Users: 1 group admin,
  2 group reviewers, 1 auditor, 25 entity managers and 50 entity users (`--entity-users 3` gives 75 for the 100-user
  run). All data is fictional. The command writes the users and their authenticator keys to a file outside git.
- **Server:** gunicorn with 9 workers, `CSRD_DEBUG=false` (secure cookies, so the test uses https with a local
  test certificate), PostgreSQL 16 on the same machine. Machine: 4 processor cores, 15 GB memory. The Locust
  script ran on the same machine and used part of the processor time, so the numbers are on the safe side.
- **Script:** `tests/load/locustfile.py`. Every virtual user logs in with its own account (password and two-step code)
  and then works with a think time of 2 to 6 seconds; real users think longer, so this is stricter than real use.
  Role mix at 50 users: 1 group admin, 2 group reviewers, 1 auditor, 11 entity managers, 35 entity users.
  - Entity users and managers: entity page, open a grid (E1, E3, E5, G1, S1), save the E1 grid with a changed
    value, open scope 3, change a scope 3 amount in the scope 3 grid, results; managers also open the review page and try to submit G1.
  - Reviewers: review pages, add a comment, group overviews, entity results, entity CSV export.
  - Auditor: audit trail, audit trail CSV and group CSV export.
  - Group admin: calculation run for the whole group (about once a minute), group overviews.
- **Start:** 10 new users per second, so all 50 log in within 5 seconds (a morning peak). Each run lasts 5 minutes.

## Results at 50 users

95th percentile in milliseconds (half of the requests are faster than p50, 95% faster than p95).

| Request | Before p50 | Before p95 | After p50 | After p95 |
|---|---:|---:|---:|---:|
| Entity page | 470 | 1,200 | 220 | 560 |
| Grid: open | 260 | 740 | 140 | 350 |
| Grid: save E1 | 390 | 1,100 | 220 | 520 |
| Scope 3: open | 250 | 680 | 150 | 380 |
| Scope 3: add amount | 280 | 1,100 | 210 | 570 |
| Emissions: entity results | 230 | 620 | 150 | 380 |
| Review: entity page | 240 | 790 | 140 | 320 |
| Review: add comment | 460 | 1,300 | 240 | 500 |
| Submit theme G1 | 520 | 2,000 | 260 | 420 |
| Emissions: group overview | 300 | 760 | 270 | 890 |
| Data request: group progress | 1,900 | 2,760 | 790 | 2,200 |
| Export: group CSV | 370 | 876 | 370 | 1,285 |
| Calculation run (25 entities) | 640 | 1,100 | 660 | 1,200 |
| Login: password | 1,900 | 2,800 | 1,900 | 2,700 |
| Login: two-step code | 1,100 | 1,800 | 1,000 | 1,700 |
| **All requests** | **310** | **1,000** | **180** | **570** |

- 4,543 requests in 5 minutes (15 per second), 0 errors. Before: 4,314 requests, 0 errors.
- The group progress page (7 requests) and the group CSV (8 requests) were above 1 second only in the first seconds,
  while 50 users logged in at the same time. The progress page changes with PR 31 (progress matrix); measure it again
  after that merge.
- **Login** takes 2 to 3 seconds only when 50 people log in within the same 5 seconds. The password check uses
  Argon2 on purpose: it is slow, so that stolen password hashes are hard to crack. We do not make it weaker. When the
  same 50 logins are spread over a minute, the password step takes 280 ms (p50) and 560 ms (p95).

## Again after PR 31 and PR 33 (12 December 2026)

PR 31 added the progress matrix, the step bars and the scope 3 grid; PR 33 shows last year's values. The matrix
built the status of each entity twice (once for its cells, once for the entity status); now the second time reuses
the first (`entity_lifecycle(..., statuses)`): 455 → 330 database reads with 25 entities. The script now changes an
amount in the scope 3 grid.

| | 50 users | 100 users |
|---|---:|---:|
| Requests in 5 minutes | 4,718 | 8,614 |
| Errors | 0 | 0 |
| All requests p50 / p95 | 120 / 390 ms | 320 / 1,200 ms |
| Data request: group progress (matrix) p95 | 598 ms | 1,581 ms |
| Grid: save E1 p95 | 330 ms | 1,500 ms |
| Scope 3: save amount p95 | 280 ms | 1,400 ms |
| Calculation run p95 | 1,600 ms | 3,000 ms |
| Export: group CSV p95 | 1,164 ms (7 requests, during the login peak) | |

All targets are met at 50 users. Login is the same as above.

## Results at 100 users (headroom)

7,508 requests in 5 minutes (25 per second), **0 errors**. All requests: p50 820 ms, p95 1,900 ms. The 4 processor
cores were fully used, so every request waited for its turn. Before the fixes the 100-user run gave 8 errors (see
below). More processor cores, or a second server, give more room; the database was not the limit.

## What we fixed

1. **The same data was read hundreds of times per page.** For every question the tool read the group's start
   questions again (`datarequests.conditions`), and for every material sub-topic it read the list of all entities to
   see if the DMA scope covered the entity. The entity page needed 345 database reads, the group progress page 1,416.
   Now a cache that lives for one web request keeps the start questions (`core.request_cache`; a change to a
   disclosure section clears it at once), and the default scope "all entities" needs no read
   (`materiality.services.scope_covers`). The entity page now needs 128 reads, the group progress page 416.
   Outside a web request (tests, commands) there is no cache.
2. **Deadlock between saving and the calculation run** (100 users: 8 errors "500"). Saving an answer locked the answer
   row FOR UPDATE and then waited for the audit lock; the calculation run held the audit lock and, at the end, checked
   its links to the same answers (FOR KEY SHARE). Now the answer lock is FOR NO KEY UPDATE, which does not block that
   check.
3. **An answer was deleted under a running calculation** (1 error "500"). The run read the answers, a user removed one
   value, and the run could not store its result for it. Now the run takes the audit lock before it reads. While it
   runs (about 1 second), other changes wait; they cannot commit anyway until the run has written its log entry.
4. **Two users filled the same empty cell at the same time** (1 error "500"). Both saw no answer and both inserted
   one; the second insert broke the unique rule. Now saving an answer takes the audit lock first (it took it later in
   the same save anyway), so the second save replaces the first, with old and new value in the audit trail.
   `tests/load/race_same_cell.py` shows it: before the fix about 4 in 10 tries failed, after the fix none of 20.

None of the fixes changes what a user sees or may do. The audit trail is unchanged: every change still has its own
entry in one hash chain.

## Tests in the normal suite

`tests/test_load_fixes.py`:
- read limits for the entity page (120) and the E1 and S1 grid (80); without fix 1 the counts were 387 and 209;
- no database read for the default DMA scope; `scope_covers` gives the same answer as `scope_entity_ids`;
- the request cache: none outside a request, empty at the start of each request, cleared by a change to a section;
- the lock order: a calculation and a save take the audit lock before they read answers; the answer lock is
  FOR NO KEY UPDATE.

## Run it again

```bash
pip install -r requirements-dev.txt
createdb csrd_loadtest            # an empty database; set CSRD_DB_NAME=csrd_loadtest
python src/manage.py migrate
python src/manage.py load_loadtest_data --users-file /tmp/loadtest-users.json   # add --entity-users 3 for 100 users

# server, as in production (https because of the secure cookies)
cd src && CSRD_DEBUG=false CSRD_SECRET_KEY=... CSRD_DB_PASSWORD=... CSRD_ALLOWED_HOSTS=127.0.0.1 \
  gunicorn config.wsgi:application -b 127.0.0.1:8443 --workers 9 --certfile cert.pem --keyfile key.pem

# load test
LOADTEST_USERS=/tmp/loadtest-users.json LOADTEST_VERIFY_TLS=false \
  locust -f tests/load/locustfile.py --host https://127.0.0.1:8443 --headless -u 50 -r 10 -t 5m --csv results/run
```

`LOADTEST_VERIFY_TLS=false` is only for a local test certificate. Never point the load test at a database with real
data: it adds answers, amounts, comments and calculation runs.

## Still open

- Run the same test on the EU hosting once it is chosen (SPEC 8, **[OPEN]**).
- Without `DEBUG`, Django writes errors of a page only to the admins by e-mail, which is not set up. The hosting needs
  an error log.
