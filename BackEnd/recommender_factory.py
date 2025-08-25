from typing import Dict
from pathlib import Path
from sqlalchemy.orm import Session

import models
from recommenders import HybridRecommender
from advanced_recommenders import AdvancedRecommender, ContextAwareRecommender


class RecommenderFactory:
    """Factory class to manage different types of recommenders"""

    def __init__(self, data_dir: Path, cache_dir: Path):
        self.data_dir = data_dir
        self.cache_dir = cache_dir
        self._recommenders: Dict[str, object] = {}

    def get_recommender(self, recommender_type: str) -> object:
        """Get or create a recommender instance"""
        if recommender_type not in self._recommenders:
            self._recommenders[recommender_type] = self._create_recommender(recommender_type)
        return self._recommenders[recommender_type]

    def _create_recommender(self, recommender_type: str) -> object:
        """Create a new recommender instance based on type"""
        if recommender_type in ["content", "cf", "hybrid"]:
            return HybridRecommender(self.data_dir, self.cache_dir)
        if recommender_type == "neural":
            return AdvancedRecommender(self.data_dir, self.cache_dir)
        if recommender_type == "contextual":
            return ContextAwareRecommender(self.data_dir, self.cache_dir)
        raise ValueError(f"Unknown recommender type: {recommender_type}")

    def get_available_types(self) -> list:
        return ["content", "cf", "hybrid", "neural", "contextual"]

    def get_recommendations(self, recommender_type: str, **kwargs) -> list:
        """Get recommendations from the specified recommender type.
        
        Args:
            recommender_type: Type of recommender to use
            **kwargs: Additional parameters including alpha for hybrid recommendations
        """
        recommender = self.get_recommender(recommender_type)

        if recommender_type in ["content", "cf", "hybrid"]:
            movie_id = kwargs.get("movie_id")
            db: Session = kwargs.get("db")
            k = kwargs.get("k", 10)
            alpha = kwargs.get("alpha", 0.5)  # Default alpha for hybrid recommendations
            
            # Pass alpha parameter only for hybrid recommendations
            if recommender_type == "hybrid":
                return recommender.get_recommendations(movie_id, db, k, type=recommender_type, alpha=alpha)
            else:
                return recommender.get_recommendations(movie_id, db, k, type=recommender_type)

        if recommender_type == "neural":
            user_id = kwargs.get("user_id")
            k = kwargs.get("k", 10)
            return recommender.get_neural_recommendations(user_id, k)

        if recommender_type == "contextual":
            user_id = kwargs.get("user_id")
            db: Session = kwargs.get("db")
            k = kwargs.get("k", 10)
            return recommender.get_contextual_recommendations(user_id, db, k)

        raise ValueError(f"Unsupported recommender type: {recommender_type}")

    def initialize_recommender(self, recommender_type: str, db: Session):
        recommender = self.get_recommender(recommender_type)

        if recommender_type in ["content", "cf", "hybrid"]:
            recommender.load_data_and_build_models(db)
            return
        if recommender_type == "neural":
            recommender.load_data()
            if not recommender.load_neural_cf():
                recommender.train_neural_cf(epochs=20)
            return
        if recommender_type == "contextual":
            recommender.build_user_profiles(db)
            return

    def get_recommender_info(self, recommender_type: str) -> dict:
        info = {
            "content": {
                "name": "Content-Based Filtering",
                "description": "Recommendations based on movie content (title, genres)",
                "algorithm": "SentenceTransformers + FAISS",
                "complexity": "Medium",
                "dependencies": ["sentence-transformers", "faiss-cpu"],
            },
            "cf": {
                "name": "Collaborative Filtering",
                "description": "Recommendations based on user-item similarity",
                "algorithm": "Cosine Similarity",
                "complexity": "Medium",
                "dependencies": ["scikit-learn", "scipy"],
            },
            "hybrid": {
                "name": "Hybrid Recommendations",
                "description": "Combines content and collaborative filtering with configurable alpha parameter (0.0=pure CF, 1.0=pure content)",
                "algorithm": "Weighted Combination with Alpha Parameter",
                "complexity": "High",
                "dependencies": ["sentence-transformers", "faiss-cpu", "scikit-learn"],
                "parameters": {
                    "alpha": "Weight parameter for content vs collaborative filtering (default: 0.5)"
                }
            },
            "neural": {
                "name": "Neural Collaborative Filtering",
                "description": "Deep learning-based recommendations",
                "algorithm": "Neural Network with Embeddings",
                "complexity": "Very High",
                "dependencies": ["torch", "torchvision"],
            },
            "contextual": {
                "name": "Context-Aware Recommendations",
                "description": "Recommendations considering user preferences and context",
                "algorithm": "User Profile Analysis",
                "complexity": "High",
                "dependencies": ["pandas", "numpy"],
            },
        }
        return info.get(
            recommender_type,
            {
                "name": "Unknown",
                "description": "Unknown recommender type",
                "algorithm": "Unknown",
                "complexity": "Unknown",
                "dependencies": [],
            },
        )


# Global factory instance
recommender_factory = RecommenderFactory(
    data_dir=Path(__file__).resolve().parent.parent / "data",
    cache_dir=Path(__file__).resolve().parent / "cache",
)
