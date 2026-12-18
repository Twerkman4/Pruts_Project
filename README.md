# CSRD Reporting Tool

A web tool for CSRD sustainability reporting by a group and its entities.

- Requirements: [`SPEC.md`](SPEC.md) (Dutch, single source of truth)
- Working rules: [`CLAUDE.md`](CLAUDE.md)
- Decisions: [`docs/decisions.md`](docs/decisions.md) · Data model: [`docs/data-model.md`](docs/data-model.md)

## Run locally

Needs Python 3.13 and Docker (for PostgreSQL 16).

```bash
python -m venv .venv && source .venv/bin/activate
make install
make db          # starts PostgreSQL in Docker
make fixture     # creates tables and loads fictional test data
make run         # http://localhost:8000
make test        # runs all tests
```

`make fixture` prints the fictional users and their authenticator keys. Add a key to an authenticator app to log in locally.
All fixture data is fictional.

## Demo data (to try the tool by hand)

`make demo` fills an empty database with one fictional group of 3 entities (instead of `make fixture`; use a fresh database).
Everything is material in the double materiality assessment, every question of every entity has an answer, the scope 3
amounts are filled and a calculation run is done, so all screens show data from the start. Nothing is submitted: you can
submit, reopen and review yourself. Fuels without a factor in the official files (heating oil, coal, other fuels and
cooling) show *factor missing*: the tool never invents a factor.

```bash
make db && make demo && make run     # http://localhost:8000
```

`make demo` prints the users (admin, reviewer, auditor, 3 entity managers, 3 entity users), the password and the
authenticator keys. To start again: `docker compose down -v` and run the commands above.
The demo data is in `src/core/demo_data.py`. All values are fictional and invented by hand.

## Load test

See [`docs/load-test.md`](docs/load-test.md): fictional data for 25 entities (`manage.py load_loadtest_data`) and a Locust script in `tests/load/`.

## Configuration

All settings come from environment variables: `CSRD_DEBUG`, `CSRD_SECRET_KEY`, `CSRD_ALLOWED_HOSTS`,
`CSRD_DB_NAME`, `CSRD_DB_USER`, `CSRD_DB_PASSWORD`, `CSRD_DB_HOST`, `CSRD_DB_PORT`, `CSRD_MEDIA_ROOT`.
`CSRD_DEBUG` is `false` unless you set it to `true` (`make` does this for local work). With debug off, a secret key and a database password are required. Debug on is refused when `CSRD_ALLOWED_HOSTS` has a host that is not local.
