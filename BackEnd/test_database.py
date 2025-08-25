#!/usr/bin/env python3
"""
Database Test Script

This script tests the database connection and verifies that all required tables exist.
Use this to quickly check if your database setup is working correctly.
"""

import sys
import os
from pathlib import Path

# Add the current directory to Python path
sys.path.append(str(Path(__file__).parent))

from logging_config import setup_logging_from_env, get_logger
from database import get_db_connection
from config import settings
import psycopg2

# Setup logging
setup_logging_from_env()
logger = get_logger(__name__)

def test_database_connection():
    """
    Test basic database connection
    
    Returns:
        bool: True if connection successful, False otherwise
    """
    try:
        logger.info("Testing database connection...")
        conn = psycopg2.connect(settings.DATABASE_URL)
        conn.close()
        logger.info("✅ Database connection successful")
        return True
    except Exception as e:
        logger.error(f"❌ Database connection failed: {e}")
        return False

def test_required_tables():
    """
    Test that all required tables exist
    
    Returns:
        bool: True if all tables exist, False otherwise
    """
    required_tables = [
        'users', 'movies', 'interactions', 'comments', 'comment_likes',
        'movie_stats', 'comment_stats', 'views'
    ]
    
    try:
        logger.info("Checking required tables...")
        conn = psycopg2.connect(settings.DATABASE_URL)
        
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            """)
            existing_tables = [row[0] for row in cursor.fetchall()]
        
        conn.close()
        
        missing_tables = []
        for table in required_tables:
            if table in existing_tables:
                logger.info(f"✅ Table '{table}' exists")
            else:
                logger.error(f"❌ Table '{table}' missing")
                missing_tables.append(table)
        
        if missing_tables:
            logger.error(f"Missing tables: {', '.join(missing_tables)}")
            return False
        else:
            logger.info("✅ All required tables exist")
            return True
            
    except Exception as e:
        logger.error(f"❌ Failed to check tables: {e}")
        return False

def test_table_structure():
    """
    Test that tables have the expected structure (key columns)
    
    Returns:
        bool: True if structure is correct, False otherwise
    """
    try:
        logger.info("Checking table structure...")
        conn = psycopg2.connect(settings.DATABASE_URL)
        
        # Test key columns exist
        test_queries = [
            ("interactions", "SELECT client_id FROM interactions LIMIT 0"),
            ("comments", "SELECT client_id FROM comments LIMIT 0"),
            ("comment_likes", "SELECT client_id FROM comment_likes LIMIT 0"),
            ("movie_stats", "SELECT like_count, view_count FROM movie_stats LIMIT 0"),
            ("comment_stats", "SELECT like_count FROM comment_stats LIMIT 0"),
            ("views", "SELECT client_id, view_date FROM views LIMIT 0")
        ]
        
        with conn.cursor() as cursor:
            for table_name, query in test_queries:
                try:
                    cursor.execute(query)
                    logger.info(f"✅ Table '{table_name}' has correct structure")
                except psycopg2.Error as e:
                    logger.error(f"❌ Table '{table_name}' structure issue: {e}")
                    conn.close()
                    return False
        
        conn.close()
        logger.info("✅ All table structures are correct")
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to check table structure: {e}")
        return False

def test_indexes():
    """
    Test that key indexes exist for performance
    
    Returns:
        bool: True if indexes exist, False otherwise
    """
    try:
        logger.info("Checking database indexes...")
        conn = psycopg2.connect(settings.DATABASE_URL)
        
        with conn.cursor() as cursor:
            # Check for some key indexes
            cursor.execute("""
                SELECT indexname 
                FROM pg_indexes 
                WHERE schemaname = 'public'
            """)
            indexes = [row[0] for row in cursor.fetchall()]
        
        conn.close()
        
        # Check for some expected indexes
        expected_patterns = ['client_id', 'movie_id', 'user_id']
        found_indexes = 0
        
        for pattern in expected_patterns:
            matching = [idx for idx in indexes if pattern in idx]
            if matching:
                logger.info(f"✅ Found indexes for '{pattern}': {len(matching)} indexes")
                found_indexes += len(matching)
            else:
                logger.warning(f"⚠️ No indexes found for pattern '{pattern}'")
        
        if found_indexes > 0:
            logger.info(f"✅ Found {found_indexes} relevant indexes")
            return True
        else:
            logger.warning("⚠️ No relevant indexes found - performance may be affected")
            return False
            
    except Exception as e:
        logger.error(f"❌ Failed to check indexes: {e}")
        return False

def test_sample_data():
    """
    Test if there's any sample data in the database
    
    Returns:
        bool: True if sample data exists, False otherwise
    """
    try:
        logger.info("Checking for sample data...")
        conn = psycopg2.connect(settings.DATABASE_URL)
        
        with conn.cursor() as cursor:
            # Check movies table
            cursor.execute("SELECT COUNT(*) FROM movies")
            movie_count = cursor.fetchone()[0]
            
            # Check users table
            cursor.execute("SELECT COUNT(*) FROM users")
            user_count = cursor.fetchone()[0]
        
        conn.close()
        
        logger.info(f"📊 Found {movie_count} movies and {user_count} users")
        
        if movie_count > 0:
            logger.info("✅ Sample movie data exists")
            return True
        else:
            logger.warning("⚠️ No movie data found - you may need to run seed_movies.py")
            return False
            
    except Exception as e:
        logger.error(f"❌ Failed to check sample data: {e}")
        return False

def run_all_tests():
    """
    Run all database tests
    
    Returns:
        bool: True if all tests pass, False otherwise
    """
    logger.info("🧪 Starting database tests...")
    logger.info("=" * 50)
    
    tests = [
        ("Database Connection", test_database_connection),
        ("Required Tables", test_required_tables),
        ("Table Structure", test_table_structure),
        ("Database Indexes", test_indexes),
        ("Sample Data", test_sample_data)
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        logger.info(f"\n🔍 Running test: {test_name}")
        if test_func():
            passed += 1
        logger.info("-" * 30)
    
    logger.info(f"\n📋 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        logger.info("🎉 All tests passed! Your database is ready to use.")
        logger.info("You can now start the application with: uvicorn main:app --reload")
        return True
    else:
        logger.error(f"❌ {total - passed} tests failed. Please check the setup.")
        if passed < 3:  # Critical tests failed
            logger.error("💡 Try running: python setup_database.py --clean")
        return False

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Test database setup')
    parser.add_argument('--connection-only', action='store_true',
                       help='Test only database connection')
    parser.add_argument('--tables-only', action='store_true',
                       help='Test only table existence')
    args = parser.parse_args()
    
    if args.connection_only:
        success = test_database_connection()
    elif args.tables_only:
        success = test_required_tables()
    else:
        success = run_all_tests()
    
    sys.exit(0 if success else 1)