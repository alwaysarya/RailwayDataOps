# Makefile for Railway Data Quality System

.PHONY: help install test lint docker clean run

## Help
help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "} {printf "\033[36m%-25s\033[0m %s\n", $$1, $$2}'

## Install
install: ## Install dependencies
	pip install -r requirements.txt

install-dev: ## Install development dependencies
	pip install -r requirements-dev.txt

## Test
test: ## Run all tests
	pytest --cov=backend

unit: ## Run unit tests only
	pytest tests/unit -v

integration: ## Run integration tests only
	pytest tests/integration -v

## Lint
lint: ## Run linters
	black --check .
	isort --check-only .
	pylint backend/

## Docker
docker: ## Build Docker image
	docker build -t railway-dq .

docker-up: ## Start Docker Compose
	docker-compose up -d

docker-down: ## Stop Docker Compose
	docker-compose down

## Run
run: ## Run the application
	flask run

## Clean
clean: ## Remove build artifacts
	rm -rf __pycache__/
	rm -rf .pytest_cache/
	rm -rf dist/
	rm -rf build/
	rm -rf *.egg-info/

## All
all: install test lint ## Install, test, and lint