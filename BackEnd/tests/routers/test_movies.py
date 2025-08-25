import pytest
from fastapi import status
from unittest.mock import patch, MagicMock

from models import Movie, Interaction


class TestMoviesEndpoints:
    """Test suite for movies endpoints."""
    
    def test_get_movies_empty_database(self, client):
        """Test getting movies from empty database."""
        response = client.get("/movies/")
        
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []
    
    def test_get_movies_with_data(self, client, test_movies):
        """Test getting movies with data in database."""
        response = client.get("/movies/")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data) == 3
        assert data[0]["title"] == "Test Movie 1"
        assert data[1]["title"] == "Test Movie 2"
        assert data[2]["title"] == "Test Movie 3"
    
    def test_get_movies_pagination(self, client, test_movies):
        """Test movies pagination with skip and limit."""
        response = client.get("/movies/?skip=1&limit=2")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data) == 2
        assert data[0]["title"] == "Test Movie 2"
        assert data[1]["title"] == "Test Movie 3"
    
    def test_get_movie_by_id_exists(self, client, test_movies):
        """Test getting a specific movie by ID."""
        movie_id = test_movies[0].movie_id
        response = client.get(f"/movies/{movie_id}")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["title"] == "Test Movie 1"
        assert data["genre"] == "Action"
        assert data["year"] == 2023
    
    def test_get_movie_by_id_not_found(self, client):
        """Test getting a non-existent movie returns 404."""
        response = client.get("/movies/99999")
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "Movie not found" in response.json()["detail"]
    
    def test_get_popular_movies_no_interactions(self, client, test_movies):
        """Test getting popular movies with no interactions."""
        response = client.get("/movies/popular")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        # Should return empty list if no movies meet minimum support threshold
        assert isinstance(data, list)
    
    def test_get_popular_movies_with_interactions(self, client, test_movies, test_interactions, db_session):
        """Test getting popular movies with sufficient interactions."""
        # Add more interactions to meet minimum support threshold
        for i in range(5):
            interaction = Interaction(
                user_id=test_interactions[0].user_id,
                movie_id=test_movies[0].movie_id,
                action_type="rate",
                value=5
            )
            db_session.add(interaction)
        db_session.commit()
        
        response = client.get("/movies/popular")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        # Should have movies with recommender_type set
        if data:
            assert "recommender_type" in data[0]
            assert data[0]["recommender_type"] == "popular"
    
    def test_is_liked_authenticated_user(self, client, auth_headers, test_movies, test_interactions):
        """Test checking if movie is liked by authenticated user."""
        movie_id = test_movies[0].movie_id
        response = client.get(f"/movies/{movie_id}/liked", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "is_liked" in data
        assert isinstance(data["is_liked"], bool)
    
    def test_is_liked_unauthenticated_user(self, client, test_movies):
        """Test checking if movie is liked without authentication fails."""
        movie_id = test_movies[0].movie_id
        response = client.get(f"/movies/{movie_id}/liked")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_is_favorited_authenticated_user(self, client, auth_headers, test_movies):
        """Test checking if movie is favorited by authenticated user."""
        movie_id = test_movies[0].movie_id
        response = client.get(f"/movies/{movie_id}/favorited", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "is_favorited" in data
        assert isinstance(data["is_favorited"], bool)
    
    def test_unlike_movie(self, client, auth_headers, test_movies, test_interactions):
        """Test unliking a movie."""
        movie_id = test_movies[0].movie_id
        response = client.post(f"/movies/{movie_id}/unlike", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "deleted" in data
        assert isinstance(data["deleted"], int)
    
    def test_like_movie_success(self, client, auth_headers, test_movies):
        """Test successfully liking a movie."""
        movie_id = test_movies[0].movie_id
        response = client.post(f"/movies/{movie_id}/like", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["message"] == "Movie liked successfully"
        assert data["created"] is True
    
    def test_like_movie_already_liked(self, client, auth_headers, test_movies, db_session, test_user):
        """Test liking a movie that is already liked."""
        movie_id = test_movies[0].movie_id
        
        # Create existing like interaction
        existing_like = Interaction(
            user_id=test_user.id,
            movie_id=movie_id,
            action_type="like",
            value=None
        )
        db_session.add(existing_like)
        db_session.commit()
        
        response = client.post(f"/movies/{movie_id}/like", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["message"] == "Movie already liked"
        assert data["created"] is False
    
    def test_like_movie_not_found(self, client, auth_headers):
        """Test liking a non-existent movie."""
        response = client.post("/movies/99999/like", headers=auth_headers)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "Movie not found" in response.json()["detail"]
    
    def test_like_movie_unauthenticated(self, client, test_movies):
        """Test liking a movie without authentication fails."""
        movie_id = test_movies[0].movie_id
        response = client.post(f"/movies/{movie_id}/like")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_favorite_movie_success(self, client, auth_headers, test_movies):
        """Test successfully favoriting a movie."""
        movie_id = test_movies[0].movie_id
        response = client.post(f"/movies/{movie_id}/favorite", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["message"] == "Movie favorited successfully"
        assert data["created"] is True
    
    def test_favorite_movie_already_favorited(self, client, auth_headers, test_movies, db_session, test_user):
        """Test favoriting a movie that is already favorited."""
        movie_id = test_movies[0].movie_id
        
        # Create existing favorite interaction
        existing_favorite = Interaction(
            user_id=test_user.id,
            movie_id=movie_id,
            action_type="favorite",
            value=None
        )
        db_session.add(existing_favorite)
        db_session.commit()
        
        response = client.post(f"/movies/{movie_id}/favorite", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["message"] == "Movie already favorited"
        assert data["created"] is False
    
    def test_favorite_movie_not_found(self, client, auth_headers):
        """Test favoriting a non-existent movie."""
        response = client.post("/movies/99999/favorite", headers=auth_headers)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "Movie not found" in response.json()["detail"]
    
    def test_favorite_movie_unauthenticated(self, client, test_movies):
        """Test favoriting a movie without authentication fails."""
        movie_id = test_movies[0].movie_id
        response = client.post(f"/movies/{movie_id}/favorite")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_unfavorite_movie(self, client, auth_headers, test_movies):
        """Test unfavoriting a movie."""
        movie_id = test_movies[0].movie_id
        response = client.post(f"/movies/{movie_id}/unfavorite", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "deleted" in data
        assert isinstance(data["deleted"], int)
    
    @patch('routers.movies.recommender')
    def test_search_movies_success(self, mock_recommender, client, test_movies):
        """Test successful movie search."""
        # Mock the recommender
        mock_recommender.load_data_and_build_models.return_value = None
        mock_recommender.search_movies.return_value = [test_movies[0].movie_id, test_movies[1].movie_id]
        
        response = client.get("/movies/search/?query=action&k=5")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        
        # Verify recommender methods were called
        mock_recommender.load_data_and_build_models.assert_called_once()
        mock_recommender.search_movies.assert_called_once_with("action", 5)
    
    @patch('routers.movies.recommender')
    def test_search_movies_no_results(self, mock_recommender, client):
        """Test movie search with no results."""
        # Mock the recommender to return empty list
        mock_recommender.load_data_and_build_models.return_value = None
        mock_recommender.search_movies.return_value = []
        
        response = client.get("/movies/search/?query=nonexistent")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data == []
    
    @patch('routers.movies.recommender')
    def test_search_movies_error(self, mock_recommender, client):
        """Test movie search with recommender error."""
        # Mock the recommender to raise an exception
        mock_recommender.load_data_and_build_models.side_effect = Exception("Recommender error")
        
        response = client.get("/movies/search/?query=test")
        
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Search failed" in response.json()["detail"]


class TestMovieUtilities:
    """Test suite for movie utility functions."""
    
    def test_update_movie_counters(self, db_session, test_movies, test_user):
        """Test updating movie counters based on interactions."""
        from routers.movies import _update_movie_counters
        
        movie = test_movies[0]
        
        # Add some interactions
        interactions = [
            Interaction(user_id=test_user.id, movie_id=movie.movie_id, action_type="like"),
            Interaction(user_id=test_user.id, movie_id=movie.movie_id, action_type="view"),
            Interaction(user_id=test_user.id, movie_id=movie.movie_id, action_type="rate", value=4),
        ]
        
        for interaction in interactions:
            db_session.add(interaction)
        db_session.commit()
        
        # Update counters
        _update_movie_counters(db_session, movie.movie_id)
        db_session.commit()
        
        # Refresh movie from database
        db_session.refresh(movie)
        
        # Check that counters were updated
        assert movie.like_count == 1
        assert movie.view_count == 1
        assert movie.average_rating == 4.0