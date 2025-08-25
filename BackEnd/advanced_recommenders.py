import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from typing import List, Dict, Tuple
import pickle
from pathlib import Path
from sqlalchemy.orm import Session
import models

class MovieDataset(Dataset):
    def __init__(self, user_ids, movie_ids, ratings):
        self.user_ids = torch.LongTensor(user_ids)
        self.movie_ids = torch.LongTensor(movie_ids)
        self.ratings = torch.FloatTensor(ratings)
    
    def __len__(self):
        return len(self.ratings)
    
    def __getitem__(self, idx):
        return self.user_ids[idx], self.movie_ids[idx], self.ratings[idx]

class NeuralCollaborativeFiltering(nn.Module):
    def __init__(self, num_users, num_movies, embedding_dim=50, layers=[100, 50, 20]):
        super(NeuralCollaborativeFiltering, self).__init__()
        self.user_embedding = nn.Embedding(num_users, embedding_dim)
        self.movie_embedding = nn.Embedding(num_movies, embedding_dim)
        
        # MLP layers
        self.layers = nn.ModuleList()
        input_dim = embedding_dim * 2
        for layer_size in layers:
            self.layers.append(nn.Linear(input_dim, layer_size))
            input_dim = layer_size
        
        self.output_layer = nn.Linear(input_dim, 1)
        self.sigmoid = nn.Sigmoid()
        
    def forward(self, user_ids, movie_ids):
        user_emb = self.user_embedding(user_ids)
        movie_emb = self.movie_embedding(movie_ids)
        
        # Concatenate embeddings
        x = torch.cat([user_emb, movie_emb], dim=1)
        
        # Pass through MLP layers
        for layer in self.layers:
            x = torch.relu(layer(x))
        
        # Output layer
        x = self.output_layer(x)
        return self.sigmoid(x)

class AdvancedRecommender:
    def __init__(self, data_dir, cache_dir):
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        
        # Models
        self.ncf_model = None
        self.user_encoder = LabelEncoder()
        self.movie_encoder = LabelEncoder()
        
        # Data
        self.ratings_df = None
        self.movies_df = None
        self.user_movie_matrix = None
        
    def load_data(self):
        """Load and preprocess data"""
        print("Loading data for advanced recommender...")
        
        # Load ratings
        self.ratings_df = pd.read_csv(
            self.data_dir / "ratings.dat", 
            sep='::', 
            header=None, 
            names=['user_id', 'movie_id', 'rating', 'timestamp'], 
            engine='python'
        )
        
        # Load movies
        self.movies_df = pd.read_csv(
            self.data_dir / "movies.dat", 
            sep='::', 
            header=None, 
            names=['movie_id', 'title', 'genres'], 
            engine='python', 
            encoding='ISO-8859-1'
        )
        
        # Encode user and movie IDs
        self.ratings_df['user_encoded'] = self.user_encoder.fit_transform(self.ratings_df['user_id'])
        self.ratings_df['movie_encoded'] = self.movie_encoder.fit_transform(self.ratings_df['movie_id'])
        
        print(f"Loaded {len(self.ratings_df)} ratings from {self.ratings_df['user_id'].nunique()} users")
    
    def train_neural_cf(self, epochs=50, batch_size=1024, learning_rate=0.001):
        """Train Neural Collaborative Filtering model"""
        print("Training Neural Collaborative Filtering model...")
        
        # Prepare data
        train_data, test_data = train_test_split(self.ratings_df, test_size=0.2, random_state=42)
        
        # Create datasets
        train_dataset = MovieDataset(
            train_data['user_encoded'].values,
            train_data['movie_encoded'].values,
            train_data['rating'].values / 5.0  # Normalize ratings
        )
        
        train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)
        
        # Initialize model
        num_users = len(self.user_encoder.classes_)
        num_movies = len(self.movie_encoder.classes_)
        
        self.ncf_model = NeuralCollaborativeFiltering(num_users, num_movies).to(self.device)
        criterion = nn.BCELoss()
        optimizer = optim.Adam(self.ncf_model.parameters(), lr=learning_rate)
        
        # Training loop
        self.ncf_model.train()
        for epoch in range(epochs):
            total_loss = 0
            for user_ids, movie_ids, ratings in train_loader:
                user_ids = user_ids.to(self.device)
                movie_ids = movie_ids.to(self.device)
                ratings = ratings.to(self.device)
                
                optimizer.zero_grad()
                predictions = self.ncf_model(user_ids, movie_ids).squeeze()
                loss = criterion(predictions, ratings)
                loss.backward()
                optimizer.step()
                
                total_loss += loss.item()
            
            if (epoch + 1) % 10 == 0:
                print(f"Epoch {epoch+1}/{epochs}, Loss: {total_loss/len(train_loader):.4f}")
        
        # Save model
        model_path = self.cache_dir / "ncf_model.pth"
        torch.save(self.ncf_model.state_dict(), model_path)
        print(f"Model saved to {model_path}")
    
    def load_neural_cf(self):
        """Load trained Neural CF model"""
        model_path = self.cache_dir / "ncf_model.pth"
        if model_path.exists():
            num_users = len(self.user_encoder.classes_)
            num_movies = len(self.movie_encoder.classes_)
            self.ncf_model = NeuralCollaborativeFiltering(num_users, num_movies).to(self.device)
            self.ncf_model.load_state_dict(torch.load(model_path, map_location=self.device))
            self.ncf_model.eval()
            print("Neural CF model loaded successfully")
            return True
        return False
    
    def get_neural_recommendations(self, user_id: int, k: int = 10) -> List[int]:
        """Get recommendations using Neural CF"""
        if self.ncf_model is None:
            return []
        
        try:
            # Encode user ID
            if user_id not in self.user_encoder.classes_:
                return []
            
            user_encoded = self.user_encoder.transform([user_id])[0]
            
            # Get predictions for all movies
            self.ncf_model.eval()
            with torch.no_grad():
                user_tensor = torch.LongTensor([user_encoded] * len(self.movie_encoder.classes_)).to(self.device)
                movie_tensor = torch.LongTensor(range(len(self.movie_encoder.classes_))).to(self.device)
                
                predictions = self.ncf_model(user_tensor, movie_tensor).squeeze()
                
                # Get top k movies
                top_indices = torch.argsort(predictions, descending=True)[:k]
                recommended_movie_encoded = top_indices.cpu().numpy()
                
                # Decode movie IDs
                recommended_movie_ids = self.movie_encoder.inverse_transform(recommended_movie_encoded)
                
                return recommended_movie_ids.tolist()
        
        except Exception as e:
            print(f"Error in neural recommendations: {e}")
            return []
    
    def get_ensemble_recommendations(self, user_id: int, movie_id: int = None, k: int = 10) -> List[int]:
        """Get ensemble recommendations combining multiple approaches"""
        recommendations = {}
        
        # Neural CF recommendations
        if self.ncf_model is not None:
            neural_recs = self.get_neural_recommendations(user_id, k)
            recommendations['neural'] = neural_recs
        
        # Content-based recommendations (if movie_id provided)
        if movie_id is not None:
            # This would integrate with your existing content-based recommender
            pass
        
        # Collaborative filtering recommendations
        # This would integrate with your existing CF recommender
        pass
        
        # Ensemble: combine and rank
        all_recommendations = []
        for recs in recommendations.values():
            all_recommendations.extend(recs)
        
        # Remove duplicates and get top k
        unique_recs = list(dict.fromkeys(all_recommendations))
        return unique_recs[:k]

class ContextAwareRecommender:
    """Context-aware recommender considering time, genre preferences, etc."""
    
    def __init__(self, data_dir, cache_dir):
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        self.user_genre_preferences = {}
        self.time_decay_factor = 0.95
        
    def build_user_profiles(self, db: Session):
        """Build user preference profiles"""
        print("Building user preference profiles...")
        
        # Get user interactions
        interactions = db.query(models.Interaction).all()
        
        for interaction in interactions:
            user_id = interaction.user_id
            movie_id = interaction.movie_id
            
            # Get movie genres
            movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
            if movie and movie.genres:
                genres = movie.genres.split('|')
                
                if user_id not in self.user_genre_preferences:
                    self.user_genre_preferences[user_id] = {}
                
                for genre in genres:
                    if genre not in self.user_genre_preferences[user_id]:
                        self.user_genre_preferences[user_id][genre] = 0
                    self.user_genre_preferences[user_id][genre] += 1
        
        # Save profiles
        profiles_path = self.cache_dir / "user_profiles.pkl"
        with open(profiles_path, 'wb') as f:
            pickle.dump(self.user_genre_preferences, f)
        
        print(f"Built profiles for {len(self.user_genre_preferences)} users")
    
    def get_contextual_recommendations(self, user_id: int, db: Session, k: int = 10) -> List[int]:
        """Get context-aware recommendations"""
        if user_id not in self.user_genre_preferences:
            return []
        
        user_preferences = self.user_genre_preferences[user_id]
        preferred_genres = sorted(user_preferences.items(), key=lambda x: x[1], reverse=True)[:3]
        
        # Get movies matching user's preferred genres
        recommended_movies = []
        for genre, _ in preferred_genres:
            movies = db.query(models.Movie).filter(
                models.Movie.genres.contains(genre)
            ).order_by(models.Movie.average_rating.desc()).limit(k//3).all()
            recommended_movies.extend([m.movie_id for m in movies])
        
        return recommended_movies[:k]

# Global instances
advanced_recommender = AdvancedRecommender(
    data_dir=Path(__file__).resolve().parent.parent / "data",
    cache_dir=Path(__file__).resolve().parent / "cache"
)

context_recommender = ContextAwareRecommender(
    data_dir=Path(__file__).resolve().parent.parent / "data",
    cache_dir=Path(__file__).resolve().parent / "cache"
)
