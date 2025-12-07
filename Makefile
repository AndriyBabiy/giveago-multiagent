# =============================================================================
# Multi-Agent Website Cloning System - Makefile
# =============================================================================
# One-command setup and execution for the website cloning system
# Uses UV for fast, reliable Python package management
#
# Usage:
#   make setup    - Create virtual environment and install dependencies
#   make run      - Run the website cloner
#   make test     - Run all tests
#   make clean    - Remove virtual environment and cache files
#   make help     - Show all available commands
# =============================================================================

.PHONY: setup run test clean help lint check-uv check-python install-browser

# Configuration
VENV := .venv
MIN_PYTHON_VERSION := 3.11

# Colors for pretty output
GREEN := \033[0;32m
YELLOW := \033[0;33m
RED := \033[0;31m
NC := \033[0m # No Color

# Default target
.DEFAULT_GOAL := help

# =============================================================================
# Main Targets
# =============================================================================

help: ## Show this help message
	@echo "$(GREEN)Multi-Agent Website Cloning System$(NC)"
	@echo ""
	@echo "Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(YELLOW)Quick Start:$(NC)"
	@echo "  1. make setup"
	@echo "  2. Edit .env with your API keys"
	@echo "  3. make run URL=https://example.com"

setup: check-uv check-python install-deps install-browser setup-ssl env-file ## Complete setup: venv, deps, browser, ssl, env
	@echo ""
	@echo "$(GREEN)=============================================$(NC)"
	@echo "$(GREEN)Setup complete!$(NC)"
	@echo "$(GREEN)=============================================$(NC)"
	@echo ""
	@echo "$(YELLOW)Next steps:$(NC)"
	@echo "  1. Edit .env file and add your API keys"
	@echo "  2. Run: make run URL=https://example.com"
	@echo ""

setup-ssl: ## Configure SSL certificates (fixes macOS issues)
	@echo "$(YELLOW)Configuring SSL certificates...$(NC)"
	@uv run python -c "from src.utils.ssl_fix import setup_ssl_certificates, diagnose_ssl; setup_ssl_certificates(); print(diagnose_ssl())"
	@echo "$(GREEN)SSL certificates configured$(NC)"

check-uv: ## Check if uv is installed, install if missing
	@command -v uv >/dev/null 2>&1 || { \
		echo "$(YELLOW)Installing uv...$(NC)"; \
		curl -LsSf https://astral.sh/uv/install.sh | sh; \
		echo "$(GREEN)uv installed successfully!$(NC)"; \
		echo "$(YELLOW)Please restart your terminal or run: source ~/.bashrc$(NC)"; \
	}
	@echo "$(GREEN)uv is available$(NC)"

check-python: ## Verify Python version meets requirements
	@python3 -c "import sys; exit(0 if sys.version_info >= (3, 11) else 1)" || \
		(echo "$(RED)Error: Python 3.11+ is required$(NC)" && \
		 echo "Current version: $$(python3 --version)" && \
		 echo "Please install Python 3.11 or higher" && exit 1)
	@echo "$(GREEN)Python version check passed$(NC)"

install-deps: ## Install Python dependencies using uv
	@echo "$(YELLOW)Creating virtual environment and installing dependencies...$(NC)"
	uv venv --python 3.11 --clear
	uv pip install -r requirements.txt
	@echo "$(GREEN)Dependencies installed successfully!$(NC)"

install-browser: ## Install Chromium browser for automation
	@echo "$(YELLOW)Installing Chromium browser...$(NC)"
	uv run playwright install chromium
	@echo "$(GREEN)Browser installed successfully!$(NC)"

env-file: ## Create .env file from template if it doesn't exist
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "$(YELLOW)Created .env file from template$(NC)"; \
		echo "$(RED)WARNING: Please add your API keys to .env before running!$(NC)"; \
	else \
		echo "$(GREEN).env file already exists$(NC)"; \
	fi

run: ## Run the website cloner (use URL=https://... to specify target)
	@if [ -z "$(URL)" ]; then \
		echo "$(RED)Error: Please specify a URL$(NC)"; \
		echo "Usage: make run URL=https://example.com"; \
		echo "       make run URL=https://example.com SERVE=true"; \
		echo "       make run URL=https://example.com SERVE=true PORT=3000"; \
		exit 1; \
	fi
	uv run python -m src.main --url "$(URL)" \
		$(if $(SERVE),--serve) \
		$(if $(PORT),--port $(PORT)) \
		$(if $(OUTPUT_DIR),--output-dir $(OUTPUT_DIR)) \
		$(if $(NO_BROWSER),--no-browser)

run-serve: ## Clone website and serve locally (use URL=https://... PORT=8000)
	@if [ -z "$(URL)" ]; then \
		echo "$(RED)Error: Please specify a URL$(NC)"; \
		echo "Usage: make run-serve URL=https://example.com"; \
		echo "       make run-serve URL=https://example.com PORT=3000"; \
		exit 1; \
	fi
	uv run python -m src.main --url "$(URL)" --serve \
		$(if $(PORT),--port $(PORT)) \
		$(if $(OUTPUT_DIR),--output-dir $(OUTPUT_DIR)) \
		$(if $(NO_BROWSER),--no-browser)

run-example: ## Run the PostHog example
	uv run python examples/clone_posthog.py

test: ## Run all tests
	uv run pytest tests/ -v

lint: ## Run code linting
	uv run ruff check src/ tests/

clean: ## Remove virtual environment and cache files
	@echo "$(YELLOW)Cleaning up...$(NC)"
	rm -rf $(VENV)
	rm -rf __pycache__ .pytest_cache .mypy_cache .ruff_cache
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@echo "$(GREEN)Cleanup complete!$(NC)"

# =============================================================================
# Development Targets
# =============================================================================

dev-setup: setup ## Setup for development (includes dev dependencies)
	uv pip install -e ".[dev]"

format: ## Format code with ruff
	uv run ruff format src/ tests/

typecheck: ## Run type checking with mypy
	uv run mypy src/

# =============================================================================
# Utility Targets
# =============================================================================

shell: ## Start Python shell with project context
	uv run python

repl: ## Start interactive REPL with dependencies loaded
	uv run python -c "from src.config import *; from src.agents import *; print('Ready!')"

show-env: ## Display current environment configuration
	@echo "$(YELLOW)Current .env configuration:$(NC)"
	@cat .env 2>/dev/null | grep -v "^#" | grep -v "^$$" | sed 's/=.*/=***/' || echo "No .env file found"

sync: ## Sync dependencies (update to latest compatible versions)
	uv pip sync requirements.txt

lock: ## Generate uv.lock file from requirements
	uv pip compile requirements.txt -o uv.lock
