import numpy as np
import pandas as pd
from sklearn.metrics import precision_score, recall_score, f1_score, ndcg_score
from sklearn.model_selection import train_test_split
from typing import List, Dict, Tuple
import time
from sqlalchemy.orm import Session
import models

class RecommenderEvaluator:
    def __init__(self):
        self.metrics = {}
        
    def calculate_precision_at_k(self, recommended_items: List[int], relevant_items: List[int], k: int = 10) -> float:
        """Calculate Precision@K"""
        if k == 0:
            return 0.0
        recommended_k = recommended_items[:k]
        relevant_recommended = len(set(recommended_k) & set(relevant_items))
        return relevant_recommended / k if k > 0 else 0.0
    
    def calculate_recall_at_k(self, recommended_items: List[int], relevant_items: List[int], k: int = 10) -> float:
        """Calculate Recall@K"""
        if len(relevant_items) == 0:
            return 0.0
        recommended_k = recommended_items[:k]
        relevant_recommended = len(set(recommended_k) & set(relevant_items))
        return relevant_recommended / len(relevant_items)
    
    def calculate_ndcg_at_k(self, recommended_items: List[int], relevant_items: List[int], k: int = 10) -> float:
        """Calculate NDCG@K with proper relevance scoring"""
        if k == 0 or not recommended_items or not relevant_items:
            return 0.0
        
        # Get top-k recommendations
        recommended_k = recommended_items[:k]
        
        # Create relevance vector (1 for relevant items, 0 for non-relevant)
        relevance_scores = [1 if item in relevant_items else 0 for item in recommended_k]
        
        # Create ideal relevance vector (sorted in descending order)
        ideal_relevance = sorted(relevance_scores, reverse=True)
        
        # If no relevant items in recommendations, return 0
        if sum(ideal_relevance) == 0:
            return 0.0
        
        # Use sklearn's ndcg_score with proper format: [true_relevance], [predicted_relevance]
        # First parameter is true relevance (actual), second is predicted relevance (ideal)
        return ndcg_score([relevance_scores], [ideal_relevance])
    
    def calculate_diversity(self, recommended_items: List[int], movie_data: pd.DataFrame) -> float:
        """Calculate diversity of recommendations based on genres"""
        if len(recommended_items) == 0:
            return 0.0
        
        genres = []
        for movie_id in recommended_items:
            movie = movie_data[movie_data['movie_id'] == movie_id]
            if not movie.empty:
                genres.extend(movie['genres'].iloc[0].split('|'))
        
        unique_genres = len(set(genres))
        total_genres = len(genres)
        return unique_genres / total_genres if total_genres > 0 else 0.0
    
    def calculate_novelty(self, recommended_items: List[int], popular_items: List[int]) -> float:
        """Calculate novelty (inverse of popularity)"""
        if len(recommended_items) == 0:
            return 0.0
        
        non_popular_count = len(set(recommended_items) - set(popular_items))
        return non_popular_count / len(recommended_items)
    
    def evaluate_recommender(self, db: Session, recommender, test_users: List[int] = None, k: int = 10) -> Dict:
        """Comprehensive evaluation of the recommender system"""
        print("Starting recommender evaluation...")
        start_time = time.time()
        
        # Load data
        ratings_df = pd.read_csv("data/ratings.dat", sep='::', header=None, 
                               names=['user_id', 'movie_id', 'rating', 'timestamp'], engine='python')
        movies_df = pd.read_csv("data/movies.dat", sep='::', header=None, 
                              names=['movie_id', 'title', 'genres'], engine='python', encoding='ISO-8859-1')
        
        # Split data into train/test
        if test_users is None:
            test_users = ratings_df['user_id'].unique()[:100]  # Test with first 100 users
        
        # Get popular items for novelty calculation
        popular_items = ratings_df.groupby('movie_id')['rating'].mean().sort_values(ascending=False).head(100).index.tolist()
        
        precision_scores = []
        recall_scores = []
        ndcg_scores = []
        diversity_scores = []
        novelty_scores = []
        
        for user_id in test_users:
            # Get user's test items (ratings >= 4)
            user_ratings = ratings_df[(ratings_df['user_id'] == user_id) & (ratings_df['rating'] >= 4)]
            if len(user_ratings) < 2:
                continue
                
            # Split user's items into train/test
            train_items, test_items = train_test_split(user_ratings['movie_id'].tolist(), test_size=0.2, random_state=42)
            
            if len(test_items) == 0:
                continue
            
            # Get recommendations based on train items
            try:
                # Use the first train item as seed for recommendations
                seed_movie = train_items[0]
                recommended_items = recommender.get_recommendations(seed_movie, db, k=k, type='hybrid')
                
                # Calculate metrics
                precision = self.calculate_precision_at_k(recommended_items, test_items, k)
                recall = self.calculate_recall_at_k(recommended_items, test_items, k)
                ndcg = self.calculate_ndcg_at_k(recommended_items, test_items, k)
                diversity = self.calculate_diversity(recommended_items, movies_df)
                novelty = self.calculate_novelty(recommended_items, popular_items)
                
                precision_scores.append(precision)
                recall_scores.append(recall)
                ndcg_scores.append(ndcg)
                diversity_scores.append(diversity)
                novelty_scores.append(novelty)
                
            except Exception as e:
                print(f"Error evaluating user {user_id}: {e}")
                continue
        
        # Calculate average metrics
        results = {
            'precision_at_k': np.mean(precision_scores) if precision_scores else 0.0,
            'recall_at_k': np.mean(recall_scores) if recall_scores else 0.0,
            'ndcg_at_k': np.mean(ndcg_scores) if ndcg_scores else 0.0,
            'diversity': np.mean(diversity_scores) if diversity_scores else 0.0,
            'novelty': np.mean(novelty_scores) if novelty_scores else 0.0,
            'evaluation_time': time.time() - start_time,
            'users_evaluated': len(precision_scores)
        }
        
        print(f"Evaluation completed in {results['evaluation_time']:.2f} seconds")
        print(f"Users evaluated: {results['users_evaluated']}")
        print(f"Precision@K: {results['precision_at_k']:.4f}")
        print(f"Recall@K: {results['recall_at_k']:.4f}")
        print(f"NDCG@K: {results['ndcg_at_k']:.4f}")
        print(f"Diversity: {results['diversity']:.4f}")
        print(f"Novelty: {results['novelty']:.4f}")
        
        return results
    
    def compare_algorithms(self, db: Session, recommender) -> Dict:
        """Compare different recommendation algorithms"""
        algorithms = ['content', 'cf', 'hybrid']
        results = {}
        
        for algo in algorithms:
            print(f"\nEvaluating {algo} algorithm...")
            # Create a temporary recommender with specific algorithm
            temp_recommender = type(recommender)(recommender.data_dir, recommender.cache_dir)
            temp_recommender.load_data_and_build_models(db)
            
            # Override get_recommendations method for this evaluation
            def get_recommendations_wrapper(movie_id, db, k=10, type=algo):
                return temp_recommender.get_recommendations(movie_id, db, k, type)
            
            temp_recommender.get_recommendations = get_recommendations_wrapper
            
            # Evaluate this algorithm
            algo_results = self.evaluate_recommender(db, temp_recommender)
            results[algo] = algo_results
        
        return results

# Performance monitoring
class PerformanceMonitor:
    def __init__(self):
        self.metrics = {}
    
    def measure_response_time(self, func):
        """Decorator to measure API response time"""
        def wrapper(*args, **kwargs):
            start_time = time.time()
            result = func(*args, **kwargs)
            end_time = time.time()
            
            if func.__name__ not in self.metrics:
                self.metrics[func.__name__] = []
            
            self.metrics[func.__name__].append(end_time - start_time)
            return result
        return wrapper
    
    def get_performance_stats(self):
        """Get performance statistics"""
        stats = {}
        for func_name, times in self.metrics.items():
            if times:
                stats[func_name] = {
                    'avg_time': np.mean(times),
                    'min_time': np.min(times),
                    'max_time': np.max(times),
                    'std_time': np.std(times),
                    'count': len(times)
                }
        return stats

# Global instances
evaluator = RecommenderEvaluator()
performance_monitor = PerformanceMonitor()
