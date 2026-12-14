PY ?= python
export CSRD_DEBUG ?= true
MANAGE = $(PY) src/manage.py

.PHONY: install db migrate fixture run test

install:
	$(PY) -m pip install -r requirements-dev.txt

db:
	docker compose up -d db

migrate:
	$(MANAGE) migrate

fixture: migrate
	$(MANAGE) load_fixture

run:
	$(MANAGE) runserver

test:
	$(PY) -m pytest
