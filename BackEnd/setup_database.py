#!/usr/bin/env python3
"""
Complete database setup script for the movie recommendation system.
This script ensures data consistency and provides a one-click database initialization.
"""

import os
import sys
import subprocess
import psycopg2
from pathlib import Path
from typing import List, Optional
import time

# Add the current directory to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from settings import settings
from logging_config import get_logger

logger = get_logger(__name__)

def run_sql_file(connection_string: str, sql_file_path: str) -> bool:
    """
    Execute a SQL file against the database.
    
    Args:
        connection_string: Database connection string
        sql_file_path: Path to the SQL file to execute
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        logger.info(f"Executing SQL file: {sql_file_path}")
        
        with open(sql_file_path, 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        # Connect to database
        conn = psycopg2.connect(connection_string)
        conn.autocommit = True
        
        with conn.cursor() as cursor:
            cursor.execute(sql_content)
        
        conn.close()
        logger.info(f"✓ Successfully executed: {sql_file_path}")
        return True
        
    except Exception as e:
        logger.error(f"✗ Failed to execute {sql_file_path}: {str(e)}")
        return False

def get_migration_files() -> List[str]:
    """
    Get the unified database initialization file.
    
    Returns:
        List[str]: List containing the single initialization file path
    """
    base_path = Path(__file__).parent.parent / "supabase" / "migrations"
    migration_files = []
    
    # Use the unified initialization script
    init_file = base_path / "00_init_database.sql"
    if init_file.exists():
        migration_files.append(str(init_file))
        logger.info(f"Found unified initialization script: {init_file}")
    else:
        logger.error(f"Unified initialization script not found: {init_file}")
    
    return migration_files

def check_database_connection(connection_string: str) -> bool:
    """
    Check if database connection is working.
    
    Args:
        connection_string: Database connection string
        
    Returns:
        bool: True if connection successful, False otherwise
    """
    try:
        conn = psycopg2.connect(connection_string)
        conn.close()
        logger.info("✓ Database connection successful")
        return True
    except Exception as e:
        logger.error(f"✗ Database connection failed: {str(e)}")
        return False

def verify_tables_exist(connection_string: str) -> bool:
    """
    Verify that all required tables exist in the database.
    
    Args:
        connection_string: Database connection string
        
    Returns:
        bool: True if all tables exist, False otherwise
    """
    required_tables = [
        'users', 'movies', 'interactions', 'comments', 'comment_likes',
        'movie_stats', 'comment_stats', 'views'
    ]
    
    try:
        conn = psycopg2.connect(connection_string)
        
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            """)
            existing_tables = [row[0] for row in cursor.fetchall()]
        
        conn.close()
        
        missing_tables = [table for table in required_tables if table not in existing_tables]
        
        if missing_tables:
            logger.warning(f"Missing tables: {missing_tables}")
            return False
        
        logger.info("✓ All required tables exist")
        return True
        
    except Exception as e:
        logger.error(f"✗ Failed to verify tables: {str(e)}")
        return False

def clean_database() -> bool:
    """
    Drop all existing tables to clean the database.
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        logger.info("Dropping all existing tables...")
        
        conn = psycopg2.connect(settings.DATABASE_URL)
        conn.autocommit = True
        
        with conn.cursor() as cursor:
            # Get all tables
            cursor.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            """)
            tables = [row[0] for row in cursor.fetchall()]
            
            # Drop all tables
            for table in tables:
                cursor.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
                logger.info(f"Dropped table: {table}")
        
        conn.close()
        logger.info("✓ Database cleaned successfully")
        return True
        
    except Exception as e:
        logger.error(f"✗ Failed to clean database: {str(e)}")
        return False

def setup_database(clean: bool = False) -> bool:
    """
    Complete database setup with all migrations.
    
    Args:
        clean: Whether to drop and recreate the database
        
    Returns:
        bool: True if setup successful, False otherwise
    """
    logger.info("=== Starting Database Setup ===")
    logger.info(f"Database URL: {settings.DATABASE_URL}")
    
    # Check database connection
    if not check_database_connection(settings.DATABASE_URL):
        logger.error("Cannot connect to database. Please check your connection settings.")
        return False
    
    # Clean database if requested
    if clean:
        logger.info("🧹 Cleaning database (dropping all tables)...")
        if not clean_database():
            logger.error("Failed to clean database")
            return False
    
    # Get migration files
    migration_files = get_migration_files()
    
    if not migration_files:
        logger.warning("No migration files found")
        return False
    
    logger.info(f"Found {len(migration_files)} migration files")
    
    # Execute migration files in order
    success_count = 0
    for sql_file in migration_files:
        if run_sql_file(settings.DATABASE_URL, sql_file):
            success_count += 1
        else:
            logger.error(f"Migration failed at: {sql_file}")
            logger.error("Database setup incomplete. Please fix the error and retry.")
            return False
        
        # Small delay between migrations
        time.sleep(0.5)
    
    logger.info(f"✓ Successfully executed {success_count}/{len(migration_files)} migrations")
    
    # Verify database state
    if verify_tables_exist(settings.DATABASE_URL):
        logger.info("✓ Database setup completed successfully")
        logger.info("\nNext steps:")
        logger.info("1. Run 'python seed_movies.py' to populate with movie data")
        logger.info("2. Start the application with 'uvicorn main:app --reload'")
        return True
    else:
        logger.error("✗ Database verification failed")
        return False

def main():
    """
    Main function to handle command line arguments and run setup.
    """
    clean = "--clean" in sys.argv
    
    if clean:
        logger.warning("Clean setup requested - this will recreate all tables")
        response = input("Are you sure you want to proceed? (y/N): ")
        if response.lower() != 'y':
            logger.info("Setup cancelled")
            return
    
    success = setup_database(clean=clean)
    
    if success:
        logger.info("🎉 Database setup completed successfully!")
        sys.exit(0)
    else:
        logger.error("❌ Database setup failed")
        sys.exit(1)

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Setup database for movie recommendation system')
    parser.add_argument('--clean', action='store_true', 
                       help='Clean rebuild database (drop all tables first)')
    args = parser.parse_args()
    
    setup_database(clean=args.clean)