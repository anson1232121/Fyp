#!/usr/bin/env python3
"""
Database Management Script

This script provides utilities for managing the database with Alembic migrations.
"""

import os
import sys
import subprocess
from pathlib import Path

def run_command(command: str) -> int:
    """Run a shell command and return the exit code."""
    print(f"Running: {command}")
    result = subprocess.run(command, shell=True)
    return result.returncode

def init_db():
    """Initialize the database with current schema."""
    print("Initializing database...")
    
    # Remove existing database if it exists
    db_path = Path("test.db")
    if db_path.exists():
        print("Removing existing database...")
        db_path.unlink()
    
    # Run migrations
    return run_command("alembic upgrade head")

def create_migration(message: str):
    """Create a new migration with the given message."""
    print(f"Creating migration: {message}")
    return run_command(f'alembic revision --autogenerate -m "{message}"')

def upgrade_db():
    """Upgrade database to the latest migration."""
    print("Upgrading database...")
    return run_command("alembic upgrade head")

def downgrade_db(revision: str = "-1"):
    """Downgrade database to a specific revision."""
    print(f"Downgrading database to: {revision}")
    return run_command(f"alembic downgrade {revision}")

def show_history():
    """Show migration history."""
    print("Migration history:")
    return run_command("alembic history")

def show_current():
    """Show current migration revision."""
    print("Current revision:")
    return run_command("alembic current")

def reset_db():
    """Reset database by removing it and running all migrations."""
    print("Resetting database...")
    
    # Remove existing database
    db_path = Path("test.db")
    if db_path.exists():
        print("Removing existing database...")
        db_path.unlink()
    
    # Run all migrations
    return run_command("alembic upgrade head")

def main():
    """Main function to handle command line arguments."""
    if len(sys.argv) < 2:
        print("Usage: python db_manager.py <command> [args]")
        print("Commands:")
        print("  init                 - Initialize database")
        print("  migrate <message>    - Create new migration")
        print("  upgrade              - Upgrade to latest migration")
        print("  downgrade [revision] - Downgrade to revision (default: -1)")
        print("  history              - Show migration history")
        print("  current              - Show current revision")
        print("  reset                - Reset database (remove and recreate)")
        return 1
    
    command = sys.argv[1]
    
    if command == "init":
        return init_db()
    elif command == "migrate":
        if len(sys.argv) < 3:
            print("Error: Migration message required")
            return 1
        message = " ".join(sys.argv[2:])
        return create_migration(message)
    elif command == "upgrade":
        return upgrade_db()
    elif command == "downgrade":
        revision = sys.argv[2] if len(sys.argv) > 2 else "-1"
        return downgrade_db(revision)
    elif command == "history":
        return show_history()
    elif command == "current":
        return show_current()
    elif command == "reset":
        return reset_db()
    else:
        print(f"Unknown command: {command}")
        return 1

if __name__ == "__main__":
    sys.exit(main())