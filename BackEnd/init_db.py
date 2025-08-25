#!/usr/bin/env python3
"""
Database initialization script for the movie recommendation system.
This script handles database creation, migration, and initial setup.
"""

import os
import sys
import subprocess
from pathlib import Path

# Add the current directory to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import engine, Base
from models import User, Movie, Interaction, Comment
from settings import settings


def remove_existing_db():
    """Remove existing database file if it exists."""
    db_path = Path("test.db")
    if db_path.exists():
        try:
            db_path.unlink()
            print(f"✓ Removed existing database: {db_path}")
        except PermissionError:
            print(f"⚠ Warning: Could not remove {db_path} - file may be in use")
            print("Please stop any running applications and try again")
            return False
    return True


def run_alembic_upgrade():
    """Run Alembic migrations to create/update database schema."""
    try:
        print("Running Alembic migrations...")
        result = subprocess.run(
            ["alembic", "upgrade", "head"],
            capture_output=True,
            text=True,
            check=True
        )
        print("✓ Alembic migrations completed successfully")
        if result.stdout:
            print(f"Output: {result.stdout}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Alembic migration failed: {e}")
        if e.stdout:
            print(f"stdout: {e.stdout}")
        if e.stderr:
            print(f"stderr: {e.stderr}")
        return False
    except FileNotFoundError:
        print("✗ Alembic not found. Please install alembic: pip install alembic")
        return False


def create_tables_fallback():
    """Fallback method to create tables using SQLAlchemy if Alembic fails."""
    try:
        print("Creating tables using SQLAlchemy...")
        Base.metadata.create_all(bind=engine)
        print("✓ Tables created successfully")
        return True
    except Exception as e:
        print(f"✗ Failed to create tables: {e}")
        return False
        print("Creating tables using SQLAlchemy...")
        Base.metadata.create_all(bind=engine)
        print("✓ Tables created successfully")
        return True
    except Exception as e:
        print(f"✗ Failed to create tables: {e}")
        return False


def verify_database():
    """Verify that the database and tables were created successfully."""
    try:
        from sqlalchemy import inspect
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        
        expected_tables = ['users', 'movies', 'interactions', 'comments']
        missing_tables = [table for table in expected_tables if table not in tables]
        
        if missing_tables:
            print(f"⚠ Warning: Missing tables: {missing_tables}")
            return False
        else:
            print(f"✓ All expected tables found: {tables}")
            return True
    except Exception as e:
        print(f"✗ Database verification failed: {e}")
        return False


def main():
    """Main initialization function."""
    print("=== Database Initialization ===")
    print(f"Database URL: {settings.DATABASE_URL}")
    
    # Step 1: Remove existing database (optional)
    if "--clean" in sys.argv:
        if not remove_existing_db():
            print("Continuing with existing database...")
    
    # Step 2: Run Alembic migrations
    if not run_alembic_upgrade():
        print("Alembic failed, trying fallback method...")
        if not create_tables_fallback():
            print("✗ Database initialization failed")
            sys.exit(1)
    
    # Step 3: Verify database
    if verify_database():
        print("✓ Database initialization completed successfully")
    else:
        print("⚠ Database initialization completed with warnings")
    
    print("\nNext steps:")
    print("1. Run 'python seed_movies.py' to populate the database with movie data")
    print("2. Start the application with 'uvicorn main:app --reload'")


if __name__ == "__main__":
    main()