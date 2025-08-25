#!/usr/bin/env python3
"""
Incremental Database Migration Script

This script safely migrates an existing database with data to the new schema.
It only adds missing columns and tables without affecting existing data.
"""

import sys
import os
from pathlib import Path

# Add the current directory to Python path
sys.path.append(str(Path(__file__).parent))

from logging_config import setup_logging_from_env, get_logger
from settings import settings
import psycopg2
from psycopg2.extras import RealDictCursor

# Setup logging
setup_logging_from_env()
logger = get_logger(__name__)

def check_database_connection() -> bool:
    """
    Check if database connection is working
    
    Returns:
        bool: True if connection successful, False otherwise
    """
    try:
        conn = psycopg2.connect(settings.DATABASE_URL)
        conn.close()
        logger.info("✅ Database connection successful")
        return True
    except Exception as e:
        logger.error(f"❌ Database connection failed: {e}")
        return False

def check_table_exists(table_name: str) -> bool:
    """
    Check if a table exists in the database
    
    Args:
        table_name (str): Name of the table to check
        
    Returns:
        bool: True if table exists, False otherwise
    """
    try:
        conn = psycopg2.connect(settings.DATABASE_URL)
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = %s
                )
            """, (table_name,))
            exists = cursor.fetchone()[0]
        conn.close()
        return exists
    except Exception as e:
        logger.error(f"Error checking table {table_name}: {e}")
        return False

def check_column_exists(table_name: str, column_name: str) -> bool:
    """
    Check if a column exists in a table
    
    Args:
        table_name (str): Name of the table
        column_name (str): Name of the column to check
        
    Returns:
        bool: True if column exists, False otherwise
    """
    try:
        conn = psycopg2.connect(settings.DATABASE_URL)
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.columns 
                    WHERE table_schema = 'public' 
                    AND table_name = %s 
                    AND column_name = %s
                )
            """, (table_name, column_name))
            exists = cursor.fetchone()[0]
        conn.close()
        return exists
    except Exception as e:
        logger.error(f"Error checking column {table_name}.{column_name}: {e}")
        return False

def execute_sql_safe(sql: str, description: str) -> bool:
    """
    Execute SQL safely with error handling
    
    Args:
        sql (str): SQL statement to execute
        description (str): Description of what the SQL does
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        conn = psycopg2.connect(settings.DATABASE_URL)
        conn.autocommit = True
        
        with conn.cursor() as cursor:
            cursor.execute(sql)
            
        conn.close()
        logger.info(f"✅ {description}")
        return True
        
    except psycopg2.Error as e:
        if "already exists" in str(e) or "duplicate" in str(e).lower():
            logger.info(f"⚠️ {description} (already exists, skipping)")
            return True
        else:
            logger.error(f"❌ Failed to {description}: {e}")
            return False
    except Exception as e:
        logger.error(f"❌ Unexpected error in {description}: {e}")
        return False

def add_client_id_columns() -> bool:
    """
    Add client_id columns to existing tables if they don't exist
    
    Returns:
        bool: True if successful, False otherwise
    """
    logger.info("🔧 Adding client_id columns to existing tables...")
    
    # Tables that need client_id column
    tables_needing_client_id = [
        ('comments', 'Add client_id to comments table'),
        ('interactions', 'Add client_id to interactions table'),
        ('comment_likes', 'Add client_id to comment_likes table')
    ]
    
    success = True
    
    for table_name, description in tables_needing_client_id:
        if not check_table_exists(table_name):
            logger.warning(f"⚠️ Table {table_name} does not exist, skipping client_id addition")
            continue
            
        if check_column_exists(table_name, 'client_id'):
            logger.info(f"✅ Column client_id already exists in {table_name}")
            continue
        
        # Add client_id column
        sql = f"""
            ALTER TABLE {table_name} 
            ADD COLUMN client_id VARCHAR(255);
        """
        
        if not execute_sql_safe(sql, f"Add client_id column to {table_name}"):
            success = False
            continue
        
        # Add index for client_id
        index_sql = f"""
            CREATE INDEX IF NOT EXISTS idx_{table_name}_client_id 
            ON {table_name}(client_id);
        """
        
        execute_sql_safe(index_sql, f"Add client_id index to {table_name}")
        
        # Add comment
        comment_sql = f"""
            COMMENT ON COLUMN {table_name}.client_id IS 'Client-side generated ID for optimistic UI updates';
        """
        
        execute_sql_safe(comment_sql, f"Add comment to {table_name}.client_id")
    
    return success

def create_stats_tables() -> bool:
    """
    Create statistics tables if they don't exist
    
    Returns:
        bool: True if successful, False otherwise
    """
    logger.info("📊 Creating statistics tables...")
    
    # Create movie_stats table
    if not check_table_exists('movie_stats'):
        movie_stats_sql = """
            CREATE TABLE movie_stats (
                movie_id INTEGER PRIMARY KEY,
                like_count INTEGER DEFAULT 0,
                view_count INTEGER DEFAULT 0,
                rating_count INTEGER DEFAULT 0,
                average_rating DECIMAL(3,2) DEFAULT 0.00,
                comment_count INTEGER DEFAULT 0,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE
            );
        """
        
        if not execute_sql_safe(movie_stats_sql, "Create movie_stats table"):
            return False
        
        # Add indexes
        movie_stats_indexes = [
            "CREATE INDEX IF NOT EXISTS idx_movie_stats_like_count ON movie_stats(like_count DESC);",
            "CREATE INDEX IF NOT EXISTS idx_movie_stats_view_count ON movie_stats(view_count DESC);",
            "CREATE INDEX IF NOT EXISTS idx_movie_stats_rating ON movie_stats(average_rating DESC);"
        ]
        
        for index_sql in movie_stats_indexes:
            execute_sql_safe(index_sql, "Add movie_stats index")
    
    # Create comment_stats table
    if not check_table_exists('comment_stats'):
        comment_stats_sql = """
            CREATE TABLE comment_stats (
                comment_id INTEGER PRIMARY KEY,
                like_count INTEGER DEFAULT 0,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (comment_id) REFERENCES comments(id) ON DELETE CASCADE
            );
        """
        
        if not execute_sql_safe(comment_stats_sql, "Create comment_stats table"):
            return False
        
        # Add index
        comment_stats_index = "CREATE INDEX IF NOT EXISTS idx_comment_stats_like_count ON comment_stats(like_count DESC);"
        execute_sql_safe(comment_stats_index, "Add comment_stats index")
    
    return True

def create_views_table() -> bool:
    """
    Create views table for deduplication if it doesn't exist
    
    Returns:
        bool: True if successful, False otherwise
    """
    logger.info("👁️ Creating views deduplication table...")
    
    if check_table_exists('views'):
        logger.info("✅ Views table already exists")
        return True
    
    views_sql = """
        CREATE TABLE views (
            view_id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL,
            movie_id INTEGER NOT NULL,
            client_id VARCHAR(255),
            view_date DATE NOT NULL DEFAULT CURRENT_DATE,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE,
            UNIQUE(user_id, movie_id, view_date)
        );
    """
    
    if not execute_sql_safe(views_sql, "Create views table"):
        return False
    
    # Add indexes
    views_indexes = [
        "CREATE INDEX IF NOT EXISTS idx_views_user_id ON views(user_id);",
        "CREATE INDEX IF NOT EXISTS idx_views_movie_id ON views(movie_id);",
        "CREATE INDEX IF NOT EXISTS idx_views_client_id ON views(client_id);",
        "CREATE INDEX IF NOT EXISTS idx_views_date ON views(view_date);"
    ]
    
    for index_sql in views_indexes:
        execute_sql_safe(index_sql, "Add views index")
    
    return True

def populate_stats_tables() -> bool:
    """
    Populate statistics tables with existing data
    
    Returns:
        bool: True if successful, False otherwise
    """
    logger.info("📈 Populating statistics tables with existing data...")
    
    try:
        conn = psycopg2.connect(settings.DATABASE_URL)
        conn.autocommit = True
        
        with conn.cursor() as cursor:
            # Populate movie_stats
            if check_table_exists('movie_stats'):
                logger.info("Populating movie_stats...")
                cursor.execute("""
                    INSERT INTO movie_stats (movie_id, like_count, view_count, rating_count, average_rating, comment_count)
                    SELECT 
                        m.movie_id,
                        COALESCE(likes.like_count, 0) as like_count,
                        COALESCE(views.view_count, 0) as view_count,
                        COALESCE(ratings.rating_count, 0) as rating_count,
                        COALESCE(ratings.avg_rating, 0.00) as average_rating,
                        COALESCE(comments.comment_count, 0) as comment_count
                    FROM movies m
                    LEFT JOIN (
                        SELECT movie_id, COUNT(*) as like_count
                        FROM interactions 
                        WHERE action_type = 'like'
                        GROUP BY movie_id
                    ) likes ON m.movie_id = likes.movie_id
                    LEFT JOIN (
                        SELECT movie_id, COUNT(*) as view_count
                        FROM interactions 
                        WHERE action_type = 'view'
                        GROUP BY movie_id
                    ) views ON m.movie_id = views.movie_id
                    LEFT JOIN (
                        SELECT movie_id, COUNT(*) as rating_count, AVG(value::DECIMAL) as avg_rating
                        FROM interactions 
                        WHERE action_type = 'rate' AND value IS NOT NULL
                        GROUP BY movie_id
                    ) ratings ON m.movie_id = ratings.movie_id
                    LEFT JOIN (
                        SELECT movie_id, COUNT(*) as comment_count
                        FROM comments
                        GROUP BY movie_id
                    ) comments ON m.movie_id = comments.movie_id
                    ON CONFLICT (movie_id) DO UPDATE SET
                        like_count = EXCLUDED.like_count,
                        view_count = EXCLUDED.view_count,
                        rating_count = EXCLUDED.rating_count,
                        average_rating = EXCLUDED.average_rating,
                        comment_count = EXCLUDED.comment_count,
                        last_updated = CURRENT_TIMESTAMP;
                """)
                
                logger.info("✅ movie_stats populated")
            
            # Populate comment_stats
            if check_table_exists('comment_stats') and check_table_exists('comment_likes'):
                logger.info("Populating comment_stats...")
                cursor.execute("""
                    INSERT INTO comment_stats (comment_id, like_count)
                    SELECT 
                        c.id,
                        COALESCE(likes.like_count, 0) as like_count
                    FROM comments c
                    LEFT JOIN (
                        SELECT comment_id, COUNT(*) as like_count
                        FROM comment_likes
                        GROUP BY comment_id
                    ) likes ON c.id = likes.comment_id
                    ON CONFLICT (comment_id) DO UPDATE SET
                        like_count = EXCLUDED.like_count,
                        last_updated = CURRENT_TIMESTAMP;
                """)
                
                logger.info("✅ comment_stats populated")
        
        conn.close()
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to populate stats tables: {e}")
        return False

def migrate_existing_database() -> bool:
    """
    Main function to migrate existing database
    
    Returns:
        bool: True if successful, False otherwise
    """
    logger.info("🚀 Starting incremental database migration...")
    logger.info("This will safely add new features without affecting existing data.")
    
    try:
        # Check database connection
        if not check_database_connection():
            logger.error("Database connection failed. Please check your DATABASE_URL.")
            return False
        
        # Step 1: Add client_id columns
        logger.info("\n📋 Step 1: Adding client_id columns...")
        if not add_client_id_columns():
            logger.error("Failed to add client_id columns")
            return False
        
        # Step 2: Create statistics tables
        logger.info("\n📋 Step 2: Creating statistics tables...")
        if not create_stats_tables():
            logger.error("Failed to create statistics tables")
            return False
        
        # Step 3: Create views table
        logger.info("\n📋 Step 3: Creating views deduplication table...")
        if not create_views_table():
            logger.error("Failed to create views table")
            return False
        
        # Step 4: Populate statistics tables
        logger.info("\n📋 Step 4: Populating statistics tables...")
        if not populate_stats_tables():
            logger.error("Failed to populate statistics tables")
            return False
        
        logger.info("\n🎉 Database migration completed successfully!")
        logger.info("Your existing data has been preserved and new features have been added.")
        logger.info("You can now use the enhanced API features with optimistic UI updates.")
        
        return True
        
    except Exception as e:
        logger.error(f"Migration failed with error: {e}")
        return False

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Migrate existing database to new schema')
    parser.add_argument('--dry-run', action='store_true',
                       help='Show what would be done without making changes')
    args = parser.parse_args()
    
    if args.dry_run:
        logger.info("🔍 DRY RUN MODE - No changes will be made")
        logger.info("This would add:")
        logger.info("- client_id columns to comments, interactions, comment_likes tables")
        logger.info("- movie_stats and comment_stats tables for performance")
        logger.info("- views table for deduplication")
        logger.info("- Populate stats tables with existing data")
        sys.exit(0)
    
    success = migrate_existing_database()
    sys.exit(0 if success else 1)