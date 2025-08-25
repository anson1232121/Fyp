-- ============================================================================
-- Movie Recommendation System Database Initialization Script
-- ============================================================================
-- This script creates a clean, organized database schema for the movie recommendation system
-- Author: Movie Recommendation System Team
-- Created: 2024
-- Database: PostgreSQL (Supabase)

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- ============================================================================
-- CORE TABLES
-- ============================================================================

-- Users table - stores user account information
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Movies table - stores movie metadata
CREATE TABLE IF NOT EXISTS movies (
    movie_id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    genres VARCHAR(255),
    release_year INTEGER,
    director VARCHAR(255),
    cast_members TEXT,
    plot_summary TEXT,
    poster_url VARCHAR(500),
    imdb_id VARCHAR(20),
    tmdb_id INTEGER,
    vote_average FLOAT DEFAULT 0.0,
    vote_count INTEGER DEFAULT 0,
    popularity FLOAT DEFAULT 0.0,
    runtime INTEGER,
    language VARCHAR(10) DEFAULT 'en',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- User interactions with movies (ratings, likes, etc.)
CREATE TABLE IF NOT EXISTS interactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    movie_id INTEGER REFERENCES movies(movie_id) ON DELETE CASCADE,
    interaction_type VARCHAR(20) NOT NULL, -- 'like', 'rating', 'bookmark'
    rating FLOAT CHECK (rating >= 0 AND rating <= 10),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Comments and reviews
CREATE TABLE IF NOT EXISTS comments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    movie_id INTEGER REFERENCES movies(movie_id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    rating FLOAT CHECK (rating >= 0 AND rating <= 10),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Comment likes system
CREATE TABLE IF NOT EXISTS comment_likes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    comment_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, comment_id)
);

-- View tracking with deduplication
CREATE TABLE IF NOT EXISTS views (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    movie_id INTEGER REFERENCES movies(movie_id) ON DELETE CASCADE,
    view_date DATE NOT NULL DEFAULT CURRENT_DATE,
    client_id UUID DEFAULT uuid_generate_v4(),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    -- Prevent duplicate views per user per movie per day
    UNIQUE(user_id, movie_id, view_date)
);

-- ============================================================================
-- STATISTICS TABLES (Denormalized for Performance)
-- ============================================================================

-- Movie statistics for fast retrieval
CREATE TABLE IF NOT EXISTS movie_stats (
    movie_id INTEGER PRIMARY KEY REFERENCES movies(movie_id) ON DELETE CASCADE,
    total_views INTEGER DEFAULT 0,
    total_likes INTEGER DEFAULT 0,
    total_ratings INTEGER DEFAULT 0,
    average_rating FLOAT DEFAULT 0.0,
    total_comments INTEGER DEFAULT 0,
    popularity_score FLOAT DEFAULT 0.0,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Comment statistics
CREATE TABLE IF NOT EXISTS comment_stats (
    comment_id INTEGER PRIMARY KEY REFERENCES comments(id) ON DELETE CASCADE,
    total_likes INTEGER DEFAULT 0,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES FOR PERFORMANCE
-- ============================================================================

-- User indexes
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- Movie indexes
CREATE INDEX IF NOT EXISTS idx_movies_title ON movies USING gin(title gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_movies_genres ON movies USING gin(genres gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_movies_release_year ON movies(release_year);
CREATE INDEX IF NOT EXISTS idx_movies_vote_average ON movies(vote_average DESC);
CREATE INDEX IF NOT EXISTS idx_movies_popularity ON movies(popularity DESC);
CREATE INDEX IF NOT EXISTS idx_movies_imdb_id ON movies(imdb_id);
CREATE INDEX IF NOT EXISTS idx_movies_tmdb_id ON movies(tmdb_id);

-- Interaction indexes
CREATE INDEX IF NOT EXISTS idx_interactions_user_id ON interactions(user_id);
CREATE INDEX IF NOT EXISTS idx_interactions_movie_id ON interactions(movie_id);
CREATE INDEX IF NOT EXISTS idx_interactions_type ON interactions(interaction_type);
CREATE INDEX IF NOT EXISTS idx_interactions_user_movie ON interactions(user_id, movie_id);

-- Comment indexes
CREATE INDEX IF NOT EXISTS idx_comments_movie_id ON comments(movie_id);
CREATE INDEX IF NOT EXISTS idx_comments_user_id ON comments(user_id);
CREATE INDEX IF NOT EXISTS idx_comments_created_at ON comments(created_at DESC);

-- View indexes
CREATE INDEX IF NOT EXISTS idx_views_user_id ON views(user_id);
CREATE INDEX IF NOT EXISTS idx_views_movie_id ON views(movie_id);
CREATE INDEX IF NOT EXISTS idx_views_date ON views(view_date);
CREATE INDEX IF NOT EXISTS idx_views_client_id ON views(client_id) WHERE client_id IS NOT NULL;

-- Statistics indexes
CREATE INDEX IF NOT EXISTS idx_movie_stats_views ON movie_stats(total_views DESC);
CREATE INDEX IF NOT EXISTS idx_movie_stats_likes ON movie_stats(total_likes DESC);
CREATE INDEX IF NOT EXISTS idx_movie_stats_rating ON movie_stats(average_rating DESC);
CREATE INDEX IF NOT EXISTS idx_movie_stats_popularity ON movie_stats(popularity_score DESC);

-- ============================================================================
-- INITIALIZATION COMPLETE
-- ============================================================================

-- Log successful initialization
DO $$
BEGIN
    RAISE NOTICE 'Movie Recommendation System database schema initialized successfully!';
END $$;