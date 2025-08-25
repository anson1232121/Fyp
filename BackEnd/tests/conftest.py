import pytest
import asyncio
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app
from database import get_db, Base
from models import User, Movie, Interaction, Comment
from routers.auth import get_password_hash, create_access_token
# Create test database
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_test.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        "check_same_thread": False,
    },
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
def db_session():
    """Create a fresh database session for each test."""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    """Create a test client with database dependency override."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    
    app.dependency_overrides[get_db] = override_get_db
    
    test_client = TestClient(app)
    yield test_client
    
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(db_session):
    """Create a test user in the database."""
    # Align with new schema: username + password_hash
    user = User(
        username="testuser",
        email="test@example.com",
        password_hash=get_password_hash("testpassword123")
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def test_movies(db_session):
    """Create test movies in the database."""
    # Align fields with new schema: genres, release_year, plot_summary, vote_average
    movies = [
        Movie(
            title="Test Movie 1",
            genres="Action",
            release_year=2023,
            plot_summary="A test action movie",
            vote_average=8.5
        ),
        Movie(
            title="Test Movie 2",
            genres="Comedy",
            release_year=2022,
            plot_summary="A test comedy movie",
            vote_average=7.2
        ),
        Movie(
            title="Test Movie 3",
            genres="Drama",
            release_year=2021,
            plot_summary="A test drama movie",
            vote_average=9.1
        )
    ]
    
    for movie in movies:
        db_session.add(movie)
    db_session.commit()
    
    for movie in movies:
        db_session.refresh(movie)
    
    return movies


@pytest.fixture
def auth_headers(client, test_user):
    """Get authentication headers for test user."""
    response = client.post(
        "/auth/token",
        data={"username": test_user.email, "password": "testpassword123"}
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_interactions(db_session, test_user, test_movies):
    """Create test interactions in the database."""
    interactions = [
        Interaction(
            user_id=test_user.id,
            movie_id=test_movies[0].movie_id,
            action_type="like",
            value=None
        ),
        Interaction(
            user_id=test_user.id,
            movie_id=test_movies[1].movie_id,
            action_type="view",
            value=None
        )
    ]
    
    for interaction in interactions:
        db_session.add(interaction)
    db_session.commit()
    
    for interaction in interactions:
        db_session.refresh(interaction)
    
    return interactions