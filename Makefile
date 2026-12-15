PY ?= python
export CSRD_DEBUG ?= true
MANAGE = $(PY) src/manage.py

.PHONY: install db migrate fixture demo run test

install:
	$(PY) -m pip install -r requirements-dev.txt

db:
	docker compose up -d db

migrate:
	$(MANAGE) migrate

fixture: migrate
	$(MANAGE) load_fixture

demo: migrate
	$(MANAGE) load_demo

run:
	$(MANAGE) runserver

test:
	$(PY) -m pytest
