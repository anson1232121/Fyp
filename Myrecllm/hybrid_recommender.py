import os
import pickle
from pathlib import Path
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
import faiss
from sklearn.metrics.pairwise import cosine_similarity
from scipy.sparse import csr_matrix

class HybridRecommender:
    def __init__(self, data_dir, cache_dir):
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        
        # Data & Models
        self.movies = None
        self.ratings = None
        self.embeddings = None
        
        # Indices and Mappings
        self.faiss_index = None
        self.item_sim_matrix = None
        self.movie_id_to_idx = None
        self.movie_idx_to_id = None

        # Load all necessary data and pre-compute models
        self._load_data()
        self._build_content_model()
        self._build_cf_model()

    def _load_data(self):
        print("Loading data...")
        movies_path = self.data_dir / "movies.dat"
        ratings_path = self.data_dir / "ratings.dat"
        meta_cache_path = self.cache_dir / "movie_meta_cache_ext.pkl"

        self.movies = pd.read_csv(movies_path, sep="::", engine="python", names=["MovieID", "Title", "Genres"], encoding="ISO-8859-1")
        self.ratings = pd.read_csv(ratings_path, sep="::", engine="python", names=["UserID", "MovieID", "Rating", "Timestamp"])

        if meta_cache_path.exists():
            with open(meta_cache_path, "rb") as f:
                meta_cache = pickle.load(f)
            plot_series = self.movies["MovieID"].map(lambda m: meta_cache.get(m, {}).get("Plot", ""))
            self.movies["Text"] = self.movies["Title"] + " " + self.movies["Genres"] + " " + plot_series
        else:
            print(f"Warning: Metadata cache not found at {meta_cache_path}. Content-based features will be limited.")
            self.movies["Text"] = self.movies["Title"] + " " + self.movies["Genres"]
        
        self.movie_id_to_idx = {mid: i for i, mid in enumerate(self.movies['MovieID'])}
        self.movie_idx_to_id = {i: mid for mid, i in self.movie_id_to_idx.items()}
        print("Data loaded.")

    def _build_content_model(self):
        print("Building content-based model...")
        embeddings_path = self.cache_dir / "movie_embeddings.pkl"
        if embeddings_path.exists():
            with open(embeddings_path, "rb") as f:
                self.embeddings = pickle.load(f)
        else:
            model = SentenceTransformer("all-MiniLM-L6-v2")
            self.embeddings = model.encode(self.movies["Text"].tolist(), batch_size=32, show_progress_bar=True, convert_to_numpy=True)
            with open(embeddings_path, "wb") as f:
                pickle.dump(self.embeddings, f)
        
        self.faiss_index = faiss.IndexFlatL2(self.embeddings.shape[1])
        self.faiss_index.add(self.embeddings.astype(np.float32))
        print("Content-based model built.")

    def _build_cf_model(self):
        print("Building collaborative filtering model...")
        # Create user-item matrix
        # Map movie IDs to our consistent internal indices
        ratings_df = self.ratings[self.ratings['MovieID'].isin(self.movie_id_to_idx)].copy()
        ratings_df['user_idx'] = ratings_df['UserID'].astype('category').cat.codes
        ratings_df['movie_idx'] = ratings_df['MovieID'].map(self.movie_id_to_idx)

        # Dimensions of the matrix
        # Correctly determine the dimensions of the matrix
        n_users = ratings_df['UserID'].nunique()
        n_movies = len(self.movie_id_to_idx)

        # Create mappings for user IDs to a contiguous range of indices for the matrix
        user_id_to_matrix_idx = {uid: i for i, uid in enumerate(ratings_df['UserID'].unique())}
        ratings_df['user_matrix_idx'] = ratings_df['UserID'].map(user_id_to_matrix_idx)

        # Use the correct indices and shape for the sparse matrix
        user_item_matrix = csr_matrix((
            ratings_df['Rating'],
            (ratings_df['movie_idx'], ratings_df['user_matrix_idx'])
        ), shape=(n_movies, n_users))

        
        # Compute item-item similarity matrix
        self.item_sim_matrix = cosine_similarity(user_item_matrix, dense_output=False)
        print("Collaborative filtering model built.")

    def get_content_recommendations(self, movie_id, k=10):
        if movie_id not in self.movie_id_to_idx:
            return []
        movie_idx = self.movie_id_to_idx[movie_id]
        _, indices = self.faiss_index.search(np.array([self.embeddings[movie_idx]]), k + 1)
        neighbor_indices = indices[0][1:]
        return [self.movie_idx_to_id[i] for i in neighbor_indices]

    def get_cf_recommendations(self, movie_id, k=10):
        if movie_id not in self.movie_id_to_idx:
            return []
        movie_idx = self.movie_id_to_idx[movie_id]
        sim_scores = self.item_sim_matrix[movie_idx].toarray().ravel()
        top_indices = np.argsort(sim_scores)[::-1][1:k+1]
        return [self.movie_idx_to_id[i] for i in top_indices]

    def get_hybrid_recommendations(self, movie_id, k=10, alpha=0.5):
        content_recs = self.get_content_recommendations(movie_id, k * 2)
        cf_recs = self.get_cf_recommendations(movie_id, k * 2)

        # Simple weighted scoring
        scores = {}
        for i, mid in enumerate(content_recs):
            scores[mid] = scores.get(mid, 0) + (1 - alpha) * (1 / (i + 1))
        for i, mid in enumerate(cf_recs):
            scores[mid] = scores.get(mid, 0) + alpha * (1 / (i + 1))
            
        # Exclude the original movie
        scores.pop(movie_id, None)

        sorted_recs = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return [mid for mid, score in sorted_recs[:k]]

if __name__ == '__main__':
    project_root = Path(__file__).resolve().parent.parent
    recommender = HybridRecommender(data_dir=project_root / "data", cache_dir=project_root / "Myrecllm")
    
    movie_id_to_test = 1 # Toy Story

    print(f"\n--- Recommendations for '{recommender.movies[recommender.movies['MovieID'] == movie_id_to_test]['Title'].values[0]}' ---")

    content_recs = recommender.get_content_recommendations(movie_id_to_test, k=5)
    print("\nContent-Based Recommendations:")
    for mid in content_recs:
        print(f"- {recommender.movies.set_index('MovieID').loc[mid]['Title']}")

    cf_recs = recommender.get_cf_recommendations(movie_id_to_test, k=5)
    print("\nCollaborative Filtering Recommendations:")
    for mid in cf_recs:
        print(f"- {recommender.movies.set_index('MovieID').loc[mid]['Title']}")

    hybrid_recs = recommender.get_hybrid_recommendations(movie_id_to_test, k=5, alpha=0.5)
    print("\nHybrid Recommendations (alpha=0.5):")
    for mid in hybrid_recs:
        print(f"- {recommender.movies.set_index('MovieID').loc[mid]['Title']}")
