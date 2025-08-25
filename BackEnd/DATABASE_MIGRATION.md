# Database Migration Guide

This project uses Alembic for database schema migrations. This guide explains how to manage database changes using Alembic.

## Overview

Alembic is a database migration tool for SQLAlchemy. It allows you to:
- Track database schema changes over time
- Apply incremental updates to the database
- Rollback changes if needed
- Maintain consistency across different environments

## Setup

Alembic has already been initialized in this project with the following structure:
```
BackEnd/
├── alembic.ini          # Alembic configuration file
├── alembic/
│   ├── env.py          # Environment configuration
│   ├── script.py.mako  # Migration script template
│   └── versions/       # Migration files
└── init_db.py          # Database initialization script
```

## Common Commands

### Initialize Database
```bash
# Clean initialization (removes existing database)
python init_db.py --clean

# Initialize without removing existing database
python init_db.py
```

### Check Current Migration Status
```bash
# Show current migration version
alembic current

# Show migration history
alembic history --verbose
```

### Create New Migration
```bash
# Auto-generate migration from model changes
alembic revision --autogenerate -m "Description of changes"

# Create empty migration file for manual editing
alembic revision -m "Description of changes"
```

### Apply Migrations
```bash
# Upgrade to latest migration
alembic upgrade head

# Upgrade to specific revision
alembic upgrade <revision_id>

# Upgrade one step
alembic upgrade +1
```

### Rollback Migrations
```bash
# Downgrade one step
alembic downgrade -1

# Downgrade to specific revision
alembic downgrade <revision_id>

# Downgrade to base (empty database)
alembic downgrade base
```

## Workflow for Schema Changes

1. **Modify Models**: Update your SQLAlchemy models in `models.py`

2. **Generate Migration**: Create a new migration file
   ```bash
   alembic revision --autogenerate -m "Add new column to users table"
   ```

3. **Review Migration**: Check the generated migration file in `alembic/versions/`
   - Verify the changes are correct
   - Add any custom logic if needed
   - Test the upgrade and downgrade functions

4. **Apply Migration**: Update the database
   ```bash
   alembic upgrade head
   ```

5. **Test**: Verify that your application works with the new schema

## Best Practices

### Migration Files
- Always review auto-generated migrations before applying
- Add meaningful descriptions to migration messages
- Test both upgrade and downgrade functions
- Keep migrations small and focused

### Data Migrations
- Use separate migrations for schema and data changes
- Always backup data before running migrations in production
- Test data migrations with realistic datasets

### Environment Management
- Use different databases for development, testing, and production
- Keep migration files in version control
- Never edit applied migration files

## Configuration

### Database URL
The database URL is configured in `settings.py`:
```python
DATABASE_URL: str = "sqlite:///./BackEnd/test.db"
```

### Alembic Configuration
Key settings in `alembic.ini`:
- `script_location`: Location of migration scripts
- `sqlalchemy.url`: Database connection URL (overridden by env.py)

### Environment Configuration
The `alembic/env.py` file:
- Imports your models for autogenerate support
- Configures batch mode for SQLite compatibility
- Sets up logging and connection handling

## Troubleshooting

### Common Issues

1. **"Can't locate revision identified by 'head'"**
   - Run `alembic stamp head` to mark current database as up-to-date

2. **"Target database is not up to date"**
   - Run `alembic upgrade head` to apply pending migrations

3. **"Can't drop table, foreign key constraint"**
   - SQLite limitations: Use batch mode (already configured)

4. **"Database is locked"**
   - Close all connections to the database
   - Stop the FastAPI application before running migrations

### Recovery

If migrations fail:
1. Check the error message and fix the issue
2. If needed, rollback to a working state: `alembic downgrade -1`
3. Fix the migration file and try again
4. For severe issues, you can reset: `python init_db.py --clean`

## Production Deployment

1. **Backup**: Always backup the production database before migrations
2. **Test**: Test migrations on a copy of production data
3. **Deploy**: Apply migrations during maintenance windows
4. **Verify**: Check that the application works after migration

```bash
# Production migration workflow
# 1. Backup database
sqlite3 production.db ".backup backup_$(date +%Y%m%d_%H%M%S).db"

# 2. Apply migrations
alembic upgrade head

# 3. Verify application
# Start application and test critical functionality
```

## File Management

### .gitignore
The following files are excluded from version control:
```
# Database files
test.db
*.db

# Cache files
cache/
__pycache__/
```

### Version Control
- **Include**: Migration files, alembic.ini, env.py
- **Exclude**: Database files (*.db), cache files
- **Never edit**: Applied migration files

This ensures that:
- Database schema changes are tracked
- Each environment can have its own database
- Migration history is preserved