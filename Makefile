.PHONY: help install hooks check test lint format typecheck build live samples run clean

help:  ## Show this help
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## Install the project and development tools
	uv sync

hooks:  ## Install the Git pre-commit hooks
	uv run pre-commit install

check: lint typecheck test  ## Everything CI runs: lint, types, tests with coverage

test:  ## Offline tests with coverage (fails under 90%)
	uv run pytest --cov

lint:  ## Lint and check formatting
	uv run ruff check .
	uv run ruff format --check .

format:  ## Auto-format and apply safe lint fixes
	uv run ruff format .
	uv run ruff check --fix .

typecheck:  ## Strict static type check
	uv run mypy

build:  ## Build the wheel and source distribution into dist/
	uv build

live:  ## Behaviour tests against the real API (needs ANTHROPIC_API_KEY; costs money)
	uv run pytest -m live -v

samples:  ## Regenerate the sample invoice PDFs
	uv run python tools/make_sample_invoices.py

run:  ## Run all three demos on the sample data (needs ANTHROPIC_API_KEY)
	uv run invoice-extractor
	uv run inbox-triage
	uv run kb-assistant

clean:  ## Remove generated output and caches
	rm -rf output dist badges junit.xml coverage.json .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov
