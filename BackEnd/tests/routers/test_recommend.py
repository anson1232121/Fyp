import pytest
from fastapi import status
from unittest.mock import patch, MagicMock

from models import Movie, Interaction


class TestRecommendEndpoints:
    """Test suite for recommendation endpoints."""
    
    @patch('routers.recommend.recommender')
    def test_content_based_recommendations_with_interactions(self, mock_recommender, client, auth_headers, test_movies, test_interactions, db_session):
        """Test content-based recommendations for user with interactions."""
        # Mock the recommender
        mock_recommender.load_data_and_build_models.return_value = None
        mock_recommender.get_recommendations.return_value = [test_movies[1].movie_id, test_movies[2].movie_id]
        
        response = client.get("/recommend/content-based", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        
        # Verify recommender methods were called
        mock_recommender.load_data_and_build_models.assert_called_once()
        mock_recommender.get_recommendations.assert_called_once()
        
        # Check that recommender_type is set
        if data:
            assert data[0]["recommender_type"] == "content-based"
    
    def test_content_based_recommendations_no_interactions(self, client, auth_headers, test_movies, db_session):
        """Test content-based recommendations for user without interactions."""
        # Remove all interactions for the test user
        db_session.query(Interaction).filter(Interaction.user_id == 1).delete()
        db_session.commit()
        
        response = client.get("/recommend/content-based", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        # Should return popular movies when no interactions
    
    def test_content_based_recommendations_unauthenticated(self, client):
        """Test content-based recommendations without authentication fails."""
        response = client.get("/recommend/content-based")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    @patch('routers.recommend.recommender')
    def test_content_based_recommendations_error(self, mock_recommender, client, auth_headers):
        """Test content-based recommendations with recommender error."""
        # Mock the recommender to raise an exception
        mock_recommender.load_data_and_build_models.side_effect = Exception("Recommender error")
        
        response = client.get("/recommend/content-based", headers=auth_headers)
        
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Content-based recommendation failed" in response.json()["detail"]
    
    @patch('routers.recommend.recommender')
    def test_collaborative_recommendations_with_interactions(self, mock_recommender, client, auth_headers, test_movies, test_interactions):
        """Test collaborative filtering recommendations for user with interactions."""
        # Mock the recommender
        mock_recommender.load_data_and_build_models.return_value = None
        mock_recommender.get_recommendations.return_value = [test_movies[1].movie_id, test_movies[2].movie_id]
        
        response = client.get("/recommend/collaborative", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        
        # Verify recommender methods were called
        mock_recommender.load_data_and_build_models.assert_called_once()
        mock_recommender.get_recommendations.assert_called_once()
        
        # Check that recommender_type is set
        if data:
            assert data[0]["recommender_type"] == "collaborative"
    
    def test_collaborative_recommendations_no_interactions(self, client, auth_headers, test_movies, db_session):
        """Test collaborative filtering recommendations for user without interactions."""
        # Remove all interactions for the test user
        db_session.query(Interaction).filter(Interaction.user_id == 1).delete()
        db_session.commit()
        
        response = client.get("/recommend/collaborative", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        # Should return popular movies when no interactions
    
    def test_collaborative_recommendations_unauthenticated(self, client):
        """Test collaborative filtering recommendations without authentication fails."""
        response = client.get("/recommend/collaborative")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    @patch('routers.recommend.recommender')
    def test_collaborative_recommendations_error(self, mock_recommender, client, auth_headers):
        """Test collaborative filtering recommendations with recommender error."""
        # Mock the recommender to raise an exception
        mock_recommender.load_data_and_build_models.side_effect = Exception("Recommender error")
        
        response = client.get("/recommend/collaborative", headers=auth_headers)
        
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Collaborative recommendation failed" in response.json()["detail"]
    
    @patch('routers.recommend.recommender')
    def test_hybrid_recommendations_with_interactions(self, mock_recommender, client, auth_headers, test_movies, test_interactions):
        """Test hybrid recommendations for user with interactions."""
        # Mock the recommender
        mock_recommender.load_data_and_build_models.return_value = None
        mock_recommender.get_recommendations.return_value = [test_movies[1].movie_id, test_movies[2].movie_id]
        
        response = client.get("/recommend/hybrid", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        
        # Verify recommender methods were called
        mock_recommender.load_data_and_build_models.assert_called_once()
        mock_recommender.get_recommendations.assert_called_once()
        
        # Check that recommender_type is set
        if data:
            assert data[0]["recommender_type"] == "hybrid"
    
    def test_hybrid_recommendations_no_interactions(self, client, auth_headers, test_movies, db_session):
        """Test hybrid recommendations for user without interactions."""
        # Remove all interactions for the test user
        db_session.query(Interaction).filter(Interaction.user_id == 1).delete()
        db_session.commit()
        
        response = client.get("/recommend/hybrid", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        # Should return popular movies when no interactions
    
    def test_hybrid_recommendations_unauthenticated(self, client):
        """Test hybrid recommendations without authentication fails."""
        response = client.get("/recommend/hybrid")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    @patch('routers.recommend.recommender')
    def test_hybrid_recommendations_error(self, mock_recommender, client, auth_headers):
        """Test hybrid recommendations with recommender error."""
        # Mock the recommender to raise an exception
        mock_recommender.load_data_and_build_models.side_effect = Exception("Recommender error")
        
        response = client.get("/recommend/hybrid", headers=auth_headers)
        
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Hybrid recommendation failed" in response.json()["detail"]
    
    @patch('routers.recommend.recommender_factory')
    def test_get_movie_recommendations_default_params(self, mock_factory, client, test_movies):
        """Test getting recommendations for a specific movie with default parameters."""
        # Mock the recommender factory
        mock_factory.initialize_recommender.return_value = None
        mock_factory.get_recommendations.return_value = [test_movies[1].movie_id, test_movies[2].movie_id]
        
        movie_id = test_movies[0].movie_id
        response = client.get(f"/recommend/by-movie/{movie_id}")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        
        # Verify factory methods were called with default parameters
        mock_factory.initialize_recommender.assert_called_once_with("hybrid", mock_factory.initialize_recommender.call_args[0][1])
        mock_factory.get_recommendations.assert_called_once()
        
        # Check that recommender_type is set
        if data:
            assert data[0]["recommender_type"] == "hybrid"
    
    @patch('routers.recommend.recommender_factory')
    def test_get_movie_recommendations_custom_params(self, mock_factory, client, test_movies):
        """Test getting recommendations for a specific movie with custom parameters."""
        # Mock the recommender factory
        mock_factory.initialize_recommender.return_value = None
        mock_factory.get_recommendations.return_value = [test_movies[1].movie_id]
        
        movie_id = test_movies[0].movie_id
        response = client.get(f"/recommend/by-movie/{movie_id}?type=content&k=5")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        
        # Verify factory methods were called with custom parameters
        mock_factory.initialize_recommender.assert_called_once_with("content", mock_factory.initialize_recommender.call_args[0][1])
        
        # Check that recommender_type is set
        if data:
            assert data[0]["recommender_type"] == "content"
    
    @patch('routers.recommend.recommender_factory')
    def test_get_movie_recommendations_invalid_type(self, mock_factory, client, test_movies):
        """Test getting recommendations with invalid recommender type."""
        movie_id = test_movies[0].movie_id
        response = client.get(f"/recommend/by-movie/{movie_id}?type=invalid")
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    @patch('routers.recommend.recommender_factory')
    def test_get_movie_recommendations_error(self, mock_factory, client, test_movies):
        """Test getting recommendations with factory error."""
        # Mock the factory to raise an exception
        mock_factory.initialize_recommender.side_effect = Exception("Factory error")
        
        movie_id = test_movies[0].movie_id
        response = client.get(f"/recommend/by-movie/{movie_id}")
        
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Recommendation failed" in response.json()["detail"]
    
    @patch('routers.recommend.recommender_factory')
    def test_get_recommender_info_success(self, mock_factory, client):
        """Test getting recommender information successfully."""
        # Mock the factory
        mock_factory.get_available_types.return_value = ["content", "cf", "hybrid"]
        mock_factory.get_recommender_info.side_effect = lambda x: {
            "content": {"name": "Content-Based", "description": "Content-based filtering"},
            "cf": {"name": "Collaborative Filtering", "description": "Collaborative filtering"},
            "hybrid": {"name": "Hybrid", "description": "Hybrid approach"}
        }[x]
        
        response = client.get("/recommend/recommenders/info")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, dict)
        assert "content" in data
        assert "cf" in data
        assert "hybrid" in data
        
        # Verify factory methods were called
        mock_factory.get_available_types.assert_called_once()
        assert mock_factory.get_recommender_info.call_count == 3
    
    @patch('routers.recommend.recommender_factory')
    def test_get_recommender_info_error(self, mock_factory, client):
        """Test getting recommender information with error."""
        # Mock the factory to raise an exception
        mock_factory.get_available_types.side_effect = Exception("Factory error")
        
        response = client.get("/recommend/recommenders/info")
        
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Failed to get recommender info" in response.json()["detail"]


class TestRecommendUtilities:
    """Test suite for recommendation utility functions and enums."""
    
    def test_rec_type_enum_values(self):
        """Test that RecType enum has correct values."""
        from routers.recommend import RecType
        
        assert RecType.content == "content"
        assert RecType.cf == "cf"
        assert RecType.hybrid == "hybrid"
        
        # Test that all enum values are strings
        for rec_type in RecType:
            assert isinstance(rec_type.value, str)
    
    def test_rec_type_enum_membership(self):
        """Test RecType enum membership."""
        from routers.recommend import RecType
        
        valid_types = ["content", "cf", "hybrid"]
        enum_values = [rec_type.value for rec_type in RecType]
        
        assert set(valid_types) == set(enum_values)