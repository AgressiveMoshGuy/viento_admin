PYTHON ?= python3
VENV ?= .venv
PIP := $(VENV)/bin/pip
PY := $(VENV)/bin/python
export DJANGO_DEBUG ?= 1

.PHONY: venv install install-dev migrate superuser run test check contract

venv:
	@test -d $(VENV) || $(PYTHON) -m venv $(VENV)

install: venv
	$(PIP) install -r requirements.txt

migrate: install
	$(PY) manage.py migrate

superuser: install
	$(PY) manage.py createsuperuser

run: migrate
	GO_API_BASE_URL=$${GO_API_BASE_URL:-http://localhost:8080/api} $(PY) manage.py runserver 0.0.0.0:8001

install-dev: venv
	$(PIP) install -q -r requirements-dev.txt

test: install-dev
	$(PY) manage.py test

check: test
	$(PY) manage.py check
	$(PY) manage.py makemigrations --check --dry-run
	$(VENV)/bin/ruff check .

OPENAPI ?= ../viento/openapi.yaml
contract: install-dev
	$(PY) tools/update_contract.py $(OPENAPI)
