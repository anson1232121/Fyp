# Makefile for Database Management
# This file provides convenient commands for managing the database and migrations

.PHONY: help init-db clean-db migrate create-migration upgrade downgrade status history seed dev test

# Default target
help:
	@echo "Available commands:"
	@echo "  init-db        - Initialize database with current schema"
	@echo "  clean-db       - Clean initialize database (removes existing db)"
	@echo "  migrate        - Run all pending migrations"
	@echo "  create-migration - Create new migration (use MSG='description')"
	@echo "  upgrade        - Upgrade database to latest migration"
	@echo "  downgrade      - Downgrade database by one migration"
	@echo "  status         - Show current migration status"
	@echo "  history        - Show migration history"
	@echo "  seed           - Seed database with initial movie data"
	@echo "  dev            - Start development server"
	@echo "  test           - Run tests (when available)"
	@echo ""
	@echo "Examples:"
	@echo "  make init-db"
	@echo "  make create-migration MSG='Add user preferences table'"
	@echo "  make migrate"
	@echo "  make dev"

# Database initialization
init-db:
	@echo "Initializing database..."
	python setup_database.py

clean-db:
	@echo "Clean initializing database..."
	python setup_database.py --clean

# Legacy database initialization (fallback)
init-db-legacy:
	@echo "Initializing database (legacy method)..."
	python init_db.py

clean-db-legacy:
	@echo "Clean initializing database (legacy method)..."
	python init_db.py --clean

# Database testing and verification
test-db:
	@echo "Testing database setup..."
	python test_database.py

test-db-connection:
	@echo "Testing database connection only..."
	python test_database.py --connection-only

check-tables:
	@echo "Checking if all required tables exist..."
	python test_database.py --tables-only

# Incremental migration for existing databases
migrate-existing:
	@echo "Migrating existing database with data..."
	python migrate_existing_db.py

migrate-dry-run:
	@echo "Showing what migration would do (dry run)..."
	python migrate_existing_db.py --dry-run

# Migration commands
migrate: upgrade

create-migration:
	@if [ -z "$(MSG)" ]; then \
		echo "Error: Please provide a message with MSG='description'"; \
		echo "Example: make create-migration MSG='Add user preferences table'"; \
		exit 1; \
	fi
	@echo "Creating new migration: $(MSG)"
	alembic revision --autogenerate -m "$(MSG)"

upgrade:
	@echo "Upgrading database to latest migration..."
	alembic upgrade head

downgrade:
	@echo "Downgrading database by one migration..."
	alembic downgrade -1

status:
	@echo "Current migration status:"
	alembic current

history:
	@echo "Migration history:"
	alembic history --verbose

# Data seeding
seed:
	@echo "Seeding database with movie data..."
	python seed_movies.py

# Development
dev:
	@echo "Starting development server..."
	uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Testing (placeholder for future implementation)
test:
	@echo "Running tests..."
	@echo "Tests not yet implemented. See test_framework task."

# Database reset (for development)
reset-db: clean-db seed
	@echo "Database reset complete"

# Check database tables
check-tables:
	@echo "Checking database tables..."
	python -c "from database import engine; from sqlalchemy import inspect; inspector = inspect(engine); print('Tables:', inspector.get_table_names())"

# Backup database (for SQLite)
backup:
	@echo "Creating database backup..."
	@if [ -f "test.db" ]; then \
		cp test.db "backup_$$(date +%Y%m%d_%H%M%S).db"; \
		echo "Backup created: backup_$$(date +%Y%m%d_%H%M%S).db"; \
	else \
		echo "No database file found to backup"; \
	fi

# Install dependencies
install:
	@echo "Installing Python dependencies..."
	pip install -r requirements.txt

# Lint and format code
lint:
	@echo "Linting code..."
	@if command -v black >/dev/null 2>&1; then \
		black .; \
	else \
		echo "Black not installed. Install with: pip install black"; \
	fi
	@if command -v flake8 >/dev/null 2>&1; then \
		flake8 .; \
	else \
		echo "Flake8 not installed. Install with: pip install flake8"; \
	fi

# Show environment info
info:
	@echo "Environment Information:"
	@echo "Python version: $$(python --version)"
	@echo "Current directory: $$(pwd)"
	@echo "Database URL: $$(python -c 'from settings import settings; print(settings.DATABASE_URL)')"
	@echo "Alembic version: $$(alembic --version 2>/dev/null || echo 'Not installed')"