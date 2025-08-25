from typing import Dict, Any, Optional, List
import json
import time
import hashlib
from functools import wraps
import logging

logger = logging.getLogger(__name__)

class CacheManager:
    """
    In-memory cache manager for improving API response times.
    Implements TTL (Time To Live) based caching with automatic cleanup.
    """
    
    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._default_ttl = 300  # 5 minutes default TTL
        
    def _generate_key(self, prefix: str, *args, **kwargs) -> str:
        """
        Generate a unique cache key based on function arguments.
        """
        key_data = f"{prefix}:{str(args)}:{str(sorted(kwargs.items()))}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def get(self, key: str) -> Optional[Any]:
        """
        Retrieve value from cache if it exists and hasn't expired.
        """
        if key in self._cache:
            cache_entry = self._cache[key]
            if time.time() < cache_entry['expires_at']:
                logger.debug(f"Cache hit for key: {key}")
                return cache_entry['value']
            else:
                # Remove expired entry
                del self._cache[key]
                logger.debug(f"Cache expired for key: {key}")
        
        logger.debug(f"Cache miss for key: {key}")
        return None
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Store value in cache with specified TTL.
        """
        if ttl is None:
            ttl = self._default_ttl
            
        self._cache[key] = {
            'value': value,
            'expires_at': time.time() + ttl,
            'created_at': time.time()
        }
        logger.debug(f"Cache set for key: {key}, TTL: {ttl}s")
    
    def delete(self, key: str) -> bool:
        """
        Remove specific key from cache.
        """
        if key in self._cache:
            del self._cache[key]
            logger.debug(f"Cache deleted for key: {key}")
            return True
        return False
    
    def clear(self) -> None:
        """
        Clear all cache entries.
        """
        self._cache.clear()
        logger.info("Cache cleared")
    
    def cleanup_expired(self) -> int:
        """
        Remove all expired entries from cache.
        Returns the number of entries removed.
        """
        current_time = time.time()
        expired_keys = [
            key for key, entry in self._cache.items()
            if current_time >= entry['expires_at']
        ]
        
        for key in expired_keys:
            del self._cache[key]
            
        if expired_keys:
            logger.info(f"Cleaned up {len(expired_keys)} expired cache entries")
            
        return len(expired_keys)
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        """
        current_time = time.time()
        active_entries = sum(
            1 for entry in self._cache.values()
            if current_time < entry['expires_at']
        )
        
        return {
            'total_entries': len(self._cache),
            'active_entries': active_entries,
            'expired_entries': len(self._cache) - active_entries
        }

# Global cache instance
cache = CacheManager()

def cached(ttl: int = 300, key_prefix: str = "default"):
    """
    Decorator for caching function results.
    
    Args:
        ttl: Time to live in seconds
        key_prefix: Prefix for cache key generation
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generate cache key
            cache_key = cache._generate_key(f"{key_prefix}:{func.__name__}", *args, **kwargs)
            
            # Try to get from cache
            cached_result = cache.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Execute function and cache result
            result = func(*args, **kwargs)
            cache.set(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator

def invalidate_cache_pattern(pattern: str) -> int:
    """
    Invalidate cache entries matching a pattern.
    
    Args:
        pattern: Pattern to match against cache keys
        
    Returns:
        Number of entries invalidated
    """
    keys_to_delete = [
        key for key in cache._cache.keys()
        if pattern in key
    ]
    
    for key in keys_to_delete:
        cache.delete(key)
        
    logger.info(f"Invalidated {len(keys_to_delete)} cache entries matching pattern: {pattern}")
    return len(keys_to_delete)