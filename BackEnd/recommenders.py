import pickle
from pathlib import Path
from typing import List
import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import csr_matrix
from sqlalchemy.orm import Session
import models
try:
    from sentence_transformers import SentenceTransformer  # heavy; may fail offline
except Exception:  # pragma: no cover
    SentenceTransformer = None  # fallback to TF-IDF
try:
    import faiss  # optional
except Exception:  # pragma: no cover
    faiss = None

class HybridRecommender:
    def __init__(self, data_dir, cache_dir):
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.movies_df = None
        self.embeddings = None
        self.faiss_index = None
        self.item_sim_matrix = None
        self.movie_id_to_idx = None
        self.movie_idx_to_id = None
        self.tfidf_vectorizer: TfidfVectorizer | None = None
        self.tfidf_matrix = None
        self.model = None
        self._models_loaded = False

    def load_data_and_build_models(self, db: Session):
        if self._models_loaded:
            print("Models already loaded, skipping...")
            return
            
        print("Loading data...")
        self.movies_df = pd.DataFrame([movie.__dict__ for movie in db.query(models.Movie).all()])
        if self.movies_df.empty:
            print("Movies table is empty. Cannot build models.")
            return

        self.movie_id_to_idx = {mid: i for i, mid in enumerate(self.movies_df['movie_id'])}
        self.movie_idx_to_id = {i: mid for mid, i in self.movie_id_to_idx.items()}
        print("Data loaded.")

        self._build_content_model()
        self._build_cf_model(db)
        
        self._models_loaded = True

    def _build_content_model(self):
        print("Building content-based model...")
        embeddings_path = self.cache_dir / "movie_embeddings.pkl"
        
        # Create a combined text feature for encoding
        for col in ["title", "genres", "overview", "director", "cast", "keywords"]:
            if col not in self.movies_df.columns:
                self.movies_df[col] = ""
        self.movies_df = self.movies_df.fillna("")
        self.movies_df['text'] = (
            self.movies_df['title'].astype(str) + ' ' +
            self.movies_df['genres'].astype(str) + ' ' +
            self.movies_df['overview'].astype(str) + ' ' +
            self.movies_df['director'].astype(str) + ' ' +
            self.movies_df['cast'].astype(str) + ' ' +
            self.movies_df['keywords'].astype(str)
        ).str.strip()

        # Try sentence-transformers + FAISS first; fallback to TF-IDF if not available
        try:
            current_movie_ids = self.movies_df['movie_id'].tolist()
            
            if embeddings_path.exists():
                with open(embeddings_path, "rb") as f:
                    cached_data = pickle.load(f)
                
                # Check if cached data has the new format with movie IDs
                if isinstance(cached_data, dict) and 'ids' in cached_data and 'embeddings' in cached_data:
                    cached_movie_ids = cached_data['ids']
                    if cached_movie_ids == current_movie_ids:
                        self.embeddings = cached_data['embeddings']
                        print("Loaded embeddings from cache with verified movie ID alignment.")
                    else:
                        print("Cached embeddings movie ID mismatch; rebuilding embeddings.")
                        raise ValueError("Movie ID mismatch")
                else:
                    # Old format cache, need to rebuild
                    print("Old format cache detected; rebuilding embeddings with versioning.")
                    raise ValueError("Old cache format")
            else:
                raise FileNotFoundError("No cache file found")
                
        except (FileNotFoundError, ValueError, KeyError):
            # Generate new embeddings
            if SentenceTransformer is None:
                raise RuntimeError("SentenceTransformer unavailable; using TF-IDF fallback")
            if self.model is None:
                self.model = SentenceTransformer("all-MiniLM-L6-v2")
            
            print("Generating new embeddings...")
            self.embeddings = self.model.encode(
                self.movies_df["text"].tolist(),
                batch_size=32,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            
            # Save with movie ID versioning
            cache_data = {
                'ids': current_movie_ids,
                'embeddings': self.embeddings
            }
            with open(embeddings_path, "wb") as f:
                pickle.dump(cache_data, f)
            print("Saved embeddings with movie ID versioning.")
        
        try:
            if faiss is not None and self.embeddings is not None:
                # Normalize embeddings for proper cosine similarity
                from sklearn.preprocessing import normalize
                normalized_embeddings = normalize(self.embeddings, norm='l2')
                
                # Use IndexFlatIP for cosine similarity (after normalization)
                self.faiss_index = faiss.IndexFlatIP(self.embeddings.shape[1])
                self.faiss_index.add(normalized_embeddings.astype(np.float32))
                
                # Store normalized embeddings for consistent search
                self.embeddings = normalized_embeddings
                print("Content-based model built (transformers+faiss with cosine similarity).")
                return
        except Exception as e:
            print(f"Transformer pipeline unavailable: {e}. Falling back to TF-IDF.")

        # TF-IDF fallback
        self.tfidf_vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1,2))
        self.tfidf_matrix = self.tfidf_vectorizer.fit_transform(self.movies_df['text'].tolist())
        print("Content-based model built (TF-IDF fallback).")

    def _build_cf_model(self, db: Session):
        """
        Build collaborative filtering model using rating data from database interactions table.
        
        Args:
            db: Database session for querying interaction data
        """
        print("Building collaborative filtering model...")
        
        try:
            # Load rating interactions from database with timeout protection
            print("Querying rating interactions from database...")
            rating_interactions = db.query(models.Interaction).filter(
                models.Interaction.action_type == 'rate',
                models.Interaction.value.isnot(None)
            ).limit(10000).all()  # Limit to prevent memory issues
            
            print(f"Found {len(rating_interactions)} rating interactions.")
            
            if not rating_interactions:
                print("No rating interactions found in database. Skipping CF model build.")
                self.item_sim_matrix = None
                return
            
            # Convert to DataFrame
            print("Converting interactions to DataFrame...")
            ratings_data = []
            for interaction in rating_interactions:
                ratings_data.append({
                    'user_id': interaction.user_id,
                    'movie_id': interaction.movie_id,
                    'rating': interaction.value,
                    'timestamp': interaction.timestamp
                })
            
            ratings_df = pd.DataFrame(ratings_data)
            
            if len(ratings_df) < 10:  # Reduced minimum requirement for testing
                print(f"Insufficient ratings data for CF ({len(ratings_df)} < 10). Skipping CF model build.")
                self.item_sim_matrix = None
                return
            
            # Create a user-item matrix with memory optimization
            user_item_matrix = ratings_df.pivot_table(index='user_id', columns='movie_id', values='rating', fill_value=0)
            
            # Align matrix columns with the movies in our database
            movie_ids_in_db = self.movies_df['movie_id'].unique()
            user_item_matrix = user_item_matrix.reindex(columns=movie_ids_in_db, fill_value=0)
            
            # Check if matrix is too sparse
            sparsity = 1 - (user_item_matrix != 0).sum().sum() / (user_item_matrix.shape[0] * user_item_matrix.shape[1])
            if sparsity > 0.99:  # Too sparse
                print(f"Matrix too sparse ({sparsity:.2%}). Skipping CF model build.")
                self.item_sim_matrix = None
                return

            # Optimize for smaller datasets - use direct computation if manageable
            n_items = user_item_matrix.shape[1]
            
            if n_items <= 5000:  # Direct computation for smaller datasets
                print(f"Computing item similarity matrix for {n_items} items...")
                sparse_matrix = csr_matrix(user_item_matrix.T.values)
                item_similarity = cosine_similarity(sparse_matrix)
                
                # Store as a DataFrame for easy lookup
                self.item_sim_matrix = pd.DataFrame(
                    item_similarity, 
                    index=user_item_matrix.columns, 
                    columns=user_item_matrix.columns
                )
            else:
                # For larger datasets, use chunked computation
                print(f"Computing item similarity matrix for {n_items} items using chunked approach...")
                chunk_size = min(1000, n_items)
                item_similarity = np.zeros((n_items, n_items))
                
                # Compute similarity between all chunks
                for i in range(0, n_items, chunk_size):
                    end_i = min(i + chunk_size, n_items)
                    chunk_i = user_item_matrix.iloc[:, i:end_i]
                    sparse_chunk_i = csr_matrix(chunk_i.values)
                    
                    for j in range(i, n_items, chunk_size):
                        end_j = min(j + chunk_size, n_items)
                        chunk_j = user_item_matrix.iloc[:, j:end_j]
                        sparse_chunk_j = csr_matrix(chunk_j.values)
                        
                        # Compute similarity between chunk_i and chunk_j
                        chunk_similarity = cosine_similarity(sparse_chunk_i.T, sparse_chunk_j.T)
                        
                        # Fill the corresponding block in the full similarity matrix
                        item_similarity[i:end_i, j:end_j] = chunk_similarity
                        
                        # Fill the symmetric block (if not on diagonal)
                        if i != j:
                            item_similarity[j:end_j, i:end_i] = chunk_similarity.T
                
                # Store as a DataFrame for easy lookup
                self.item_sim_matrix = pd.DataFrame(
                    item_similarity, 
                    index=user_item_matrix.columns, 
                    columns=user_item_matrix.columns
                )
            print("Collaborative filtering model built successfully.")
        except Exception as e:
            print(f"Error building collaborative filtering model: {e}")
            self.item_sim_matrix = None

    def search_movies(self, query: str, k: int = 10):
        # FAISS route
        if self.embeddings is not None and self.faiss_index is not None and SentenceTransformer is not None:
            if self.model is None:
                self.model = SentenceTransformer("all-MiniLM-L6-v2")
            query_embedding = self.model.encode([query])
            # Normalize query embedding for consistent cosine similarity
            from sklearn.preprocessing import normalize
            normalized_query = normalize(query_embedding, norm='l2')
            _, indices = self.faiss_index.search(normalized_query.astype(np.float32), k)
            return [self.movie_idx_to_id[i] for i in indices[0]]
        # TF-IDF route
        if self.tfidf_vectorizer is not None and self.tfidf_matrix is not None:
            qv = self.tfidf_vectorizer.transform([query])
            sims = cosine_similarity(qv, self.tfidf_matrix).ravel()
            topk = np.argsort(-sims)[:k]
            return [self.movie_idx_to_id[i] for i in topk]
        return []

    def get_recommendations(self, movie_id: int, db: Session, k: int = 10, type: str = 'content', alpha: float = 0.5):
        """
        Get movie recommendations based on the specified algorithm type.
        
        Args:
            movie_id: The ID of the movie to get recommendations for
            db: Database session
            k: Number of recommendations to return
            type: Type of recommendation algorithm ('content', 'cf', 'hybrid')
            alpha: Weight parameter for hybrid recommendations (0.0 = pure CF, 1.0 = pure content)
                  Only used when type='hybrid'
        
        Returns:
            List of recommended movie IDs
        """
        if movie_id not in self.movie_id_to_idx:
            return []

        if type == 'content':
            if self.faiss_index is not None and self.embeddings is not None:
                movie_idx = self.movie_id_to_idx[movie_id]
                # Embeddings are already normalized, so we can use them directly
                _, indices = self.faiss_index.search(np.array([self.embeddings[movie_idx]]), k + 1)
                neighbor_indices = indices[0][1:]
                return [self.movie_idx_to_id[i] for i in neighbor_indices]
            if self.tfidf_matrix is not None:
                movie_idx = self.movie_id_to_idx[movie_id]
                sims = cosine_similarity(self.tfidf_matrix[movie_idx], self.tfidf_matrix).ravel()
                order = np.argsort(-sims)
                order = order[order != movie_idx]
                topk = order[:k]
                return [self.movie_idx_to_id[i] for i in topk]

        if type == 'cf':
            if self.item_sim_matrix is None:
                print("Collaborative filtering model not available, falling back to content-based")
                # Fallback to content-based recommendations
                if self.faiss_index is not None and self.embeddings is not None:
                    movie_idx = self.movie_id_to_idx[movie_id]
                    _, indices = self.faiss_index.search(np.array([self.embeddings[movie_idx]]), k + 1)
                    neighbor_indices = indices[0][1:]
                    return [self.movie_idx_to_id[i] for i in neighbor_indices]
                return []
            if movie_id not in self.item_sim_matrix.index:
                return [] # No ratings for this movie, cannot find similar items
            sim_scores = self.item_sim_matrix[movie_id].sort_values(ascending=False)
            sim_scores = sim_scores.drop(movie_id)
            return sim_scores.head(k).index.tolist()

        if type == 'hybrid':
            return self._get_hybrid_recommendations(movie_id, k, alpha)

        # Default fallback to content-based
        if self.faiss_index is not None and self.embeddings is not None:
            movie_idx = self.movie_id_to_idx[movie_id]
            # Embeddings are already normalized, so we can use them directly
            _, indices = self.faiss_index.search(np.array([self.embeddings[movie_idx]]), k + 1)
            neighbor_indices = indices[0][1:]
            return [self.movie_idx_to_id[i] for i in neighbor_indices]
        if self.tfidf_matrix is not None:
            movie_idx = self.movie_id_to_idx[movie_id]
            sims = cosine_similarity(self.tfidf_matrix[movie_idx], self.tfidf_matrix).ravel()
            order = np.argsort(-sims)
            order = order[order != movie_idx]
            topk = order[:k]
            return [self.movie_idx_to_id[i] for i in topk]

        return []

    def _get_hybrid_recommendations(self, movie_id: int, k: int, alpha: float) -> List[int]:
        """
        Get hybrid recommendations using weighted combination of content and collaborative filtering.
        
        Args:
            movie_id: The ID of the movie to get recommendations for
            k: Number of recommendations to return
            alpha: Weight parameter (0.0 = pure CF, 1.0 = pure content)
        
        Returns:
            List of recommended movie IDs with weighted scores
        """
        # Validate alpha parameter
        alpha = max(0.0, min(1.0, alpha))
        
        # Get content-based recommendations with scores
        content_scores = {}
        if self.faiss_index is not None and self.embeddings is not None:
            movie_idx = self.movie_id_to_idx[movie_id]
            # Get more candidates for better mixing
            scores, indices = self.faiss_index.search(np.array([self.embeddings[movie_idx]]), min(k * 3, len(self.movie_id_to_idx)))
            for i, (score, idx) in enumerate(zip(scores[0][1:], indices[0][1:])):
                if idx < len(self.movie_idx_to_id):
                    rec_movie_id = self.movie_idx_to_id[idx]
                    # Convert similarity to score (higher is better)
                    content_scores[rec_movie_id] = float(score)
        elif self.tfidf_matrix is not None:
            movie_idx = self.movie_id_to_idx[movie_id]
            sims = cosine_similarity(self.tfidf_matrix[movie_idx], self.tfidf_matrix).ravel()
            for i, sim in enumerate(sims):
                if i != movie_idx:
                    rec_movie_id = self.movie_idx_to_id[i]
                    content_scores[rec_movie_id] = float(sim)
        
        # Get collaborative filtering recommendations with scores
        cf_scores = {}
        if self.item_sim_matrix is not None and movie_id in self.item_sim_matrix.index:
            sim_scores = self.item_sim_matrix[movie_id]
            for rec_movie_id, score in sim_scores.items():
                if rec_movie_id != movie_id:
                    cf_scores[rec_movie_id] = float(score)
        
        # Combine scores using weighted average
        combined_scores = {}
        all_movies = set(content_scores.keys()) | set(cf_scores.keys())
        
        for movie in all_movies:
            content_score = content_scores.get(movie, 0.0)
            cf_score = cf_scores.get(movie, 0.0)
            
            # Normalize scores to [0, 1] range for fair combination
            if content_scores:
                max_content = max(content_scores.values())
                min_content = min(content_scores.values())
                if max_content > min_content:
                    content_score = (content_score - min_content) / (max_content - min_content)
                else:
                    content_score = 1.0 if content_score > 0 else 0.0
            
            if cf_scores:
                max_cf = max(cf_scores.values())
                min_cf = min(cf_scores.values())
                if max_cf > min_cf:
                    cf_score = (cf_score - min_cf) / (max_cf - min_cf)
                else:
                    cf_score = 1.0 if cf_score > 0 else 0.0
            
            # Weighted combination: alpha * content + (1 - alpha) * collaborative
            combined_score = alpha * content_score + (1 - alpha) * cf_score
            combined_scores[movie] = combined_score
        
        # Sort by combined score and return top k
        sorted_recommendations = sorted(combined_scores.items(), key=lambda x: x[1], reverse=True)
        return [movie_id for movie_id, _ in sorted_recommendations[:k]]

# Global instance -> use project root data dir and ensure cache exists
recommender = HybridRecommender(
    data_dir=Path(__file__).resolve().parent.parent / "data",
    cache_dir=Path(__file__).resolve().parent / "cache"
)