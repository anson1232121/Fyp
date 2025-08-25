import pytest
from fastapi import status
from sqlalchemy.orm import Session

from models import User
from routers.auth import get_password_hash, verify_password, create_access_token


class TestAuthEndpoints:
    """Test suite for authentication endpoints."""
    
    def test_register_new_user(self, client):
        """Test successful user registration."""
        user_data = {
            "email": "newuser@example.com",
            "nickname": "newuser",
            "password": "newpassword123"
        }
        
        response = client.post("/auth/register", json=user_data)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["email"] == user_data["email"]
        assert data["nickname"] == user_data["nickname"]
        assert "id" in data
        assert "hashed_password" not in data  # Should not expose password
    
    def test_register_duplicate_email(self, client, test_user):
        """Test registration with existing email fails."""
        user_data = {
            "email": test_user.email,
            "nickname": "duplicate",
            "password": "password123"
        }
        
        response = client.post("/auth/register", json=user_data)
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Email already registered" in response.json()["detail"]
    
    def test_login_valid_credentials(self, client, test_user):
        """Test successful login with valid credentials."""
        login_data = {
            "username": test_user.email,
            "password": "testpassword123"
        }
        
        response = client.post("/auth/token", data=login_data)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
    
    def test_login_invalid_email(self, client):
        """Test login with non-existent email fails."""
        login_data = {
            "username": "nonexistent@example.com",
            "password": "password123"
        }
        
        response = client.post("/auth/token", data=login_data)
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Incorrect email or password" in response.json()["detail"]
    
    def test_login_invalid_password(self, client, test_user):
        """Test login with wrong password fails."""
        login_data = {
            "username": test_user.email,
            "password": "wrongpassword"
        }
        
        response = client.post("/auth/token", data=login_data)
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Incorrect email or password" in response.json()["detail"]
    
    def test_get_current_user_valid_token(self, client, auth_headers):
        """Test getting current user with valid token."""
        response = client.get("/auth/users/me", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["email"] == "test@example.com"
        assert data["nickname"] == "testuser"
    
    def test_get_current_user_invalid_token(self, client):
        """Test getting current user with invalid token fails."""
        headers = {"Authorization": "Bearer invalid_token"}
        response = client.get("/auth/users/me", headers=headers)
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Could not validate credentials" in response.json()["detail"]
    
    def test_get_current_user_no_token(self, client):
        """Test getting current user without token fails."""
        response = client.get("/auth/users/me")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestAuthUtilities:
    """Test suite for authentication utility functions."""
    
    def test_password_hashing(self):
        """Test password hashing and verification."""
        password = "testpassword123"
        hashed = get_password_hash(password)
        
        # Hash should be different from original password
        assert hashed != password
        
        # Verification should work
        assert verify_password(password, hashed) is True
        
        # Wrong password should fail
        assert verify_password("wrongpassword", hashed) is False
    
    def test_create_access_token(self):
        """Test JWT token creation."""
        data = {"sub": "test@example.com"}
        token = create_access_token(data)
        
        # Token should be a non-empty string
        assert isinstance(token, str)
        assert len(token) > 0
        
        # Token should contain JWT structure (header.payload.signature)
        assert token.count('.') == 2
    
    def test_create_access_token_with_expiry(self):
        """Test JWT token creation with custom expiry."""
        from datetime import timedelta
        
        data = {"sub": "test@example.com"}
        expires_delta = timedelta(minutes=30)
        token = create_access_token(data, expires_delta)
        
        # Token should be created successfully
        assert isinstance(token, str)
        assert len(token) > 0