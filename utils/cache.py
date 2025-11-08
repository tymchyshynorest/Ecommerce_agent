import logging
import asyncio
from typing import Any, Optional, Dict
from datetime import datetime, timedelta
import json
from data.stores.redis_store import RedisStore
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class CacheManager:
    """
    Advanced caching manager with TTL, namespacing, and serialization
    """
    
    def __init__(self, namespace: str = "default", default_ttl: int = 3600):
        self.namespace = namespace
        self.default_ttl = default_ttl
        self.logger = logging.getLogger(__name__)
        self._redis = None
    
    async def _get_redis(self):
        """Lazy initialization of Redis connection"""
        if self._redis is None:
            self._redis = await RedisStore.get_instance()
        return self._redis
    
    def _build_key(self, key: str) -> str:
        """Build namespaced cache key"""
        return f"cache:{self.namespace}:{key}"
    
    async def get(self, key: str) -> Optional[Any]:
        """
        Retrieve value from cache
        
        Args:
            key: Cache key
            
        Returns:
            Cached value or None if not found/expired
        """
        try:
            redis = await self._get_redis()
            cache_key = self._build_key(key)
            
            cached_data = await redis.get(cache_key)
            if not cached_data:
                return None
            
            # Deserialize JSON data
            try:
                return json.loads(cached_data)
            except json.JSONDecodeError:
                self.logger.warning(f"Failed to deserialize cache data for key: {key}")
                return None
                
        except Exception as e:
            self.logger.error(f"Cache get operation failed for key {key}: {str(e)}")
            return None
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        Store value in cache with TTL
        
        Args:
            key: Cache key
            value: Value to cache (must be JSON serializable)
            ttl: Time to live in seconds (uses default if None)
            
        Returns:
            Success status
        """
        try:
            redis = await self._get_redis()
            cache_key = self._build_key(key)
            actual_ttl = ttl if ttl is not None else self.default_ttl
            
            # Serialize value to JSON
            try:
                serialized_value = json.dumps(value)
            except (TypeError, ValueError) as e:
                self.logger.error(f"Failed to serialize value for caching: {str(e)}")
                return False
            
            success = await redis.set(cache_key, serialized_value, expire=actual_ttl)
            
            if success:
                self.logger.debug(f"Cached value for key: {key} (TTL: {actual_ttl}s)")
            else:
                self.logger.warning(f"Failed to cache value for key: {key}")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Cache set operation failed for key {key}: {str(e)}")
            return False
    
    async def delete(self, key: str) -> bool:
        """
        Delete value from cache
        
        Args:
            key: Cache key
            
        Returns:
            Success status
        """
        try:
            redis = await self._get_redis()
            cache_key = self._build_key(key)
            
            success = await redis.delete(cache_key)
            
            if success:
                self.logger.debug(f"Deleted cache key: {key}")
            else:
                self.logger.warning(f"Failed to delete cache key: {key}")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Cache delete operation failed for key {key}: {str(e)}")
            return False
    
    async def exists(self, key: str) -> bool:
        """
        Check if key exists in cache
        
        Args:
            key: Cache key
            
        Returns:
            Existence status
        """
        try:
            redis = await self._get_redis()
            cache_key = self._build_key(key)
            
            value = await redis.get(cache_key)
            return value is not None
            
        except Exception as e:
            self.logger.error(f"Cache exists check failed for key {key}: {str(e)}")
            return False
    
    async def get_or_set(self, key: str, factory: callable, ttl: Optional[int] = None) -> Any:
        """
        Get value from cache or set it using factory function
        
        Args:
            key: Cache key
            factory: Function to generate value if not cached
            ttl: Time to live in seconds
            
        Returns:
            Cached or newly generated value
        """
        # Try to get cached value
        cached_value = await self.get(key)
        if cached_value is not None:
            return cached_value
        
        # Generate new value
        try:
            if asyncio.iscoroutinefunction(factory):
                new_value = await factory()
            else:
                new_value = factory()
            
            # Cache the new value
            await self.set(key, new_value, ttl)
            return new_value
            
        except Exception as e:
            self.logger.error(f"Cache get_or_set failed for key {key}: {str(e)}")
            raise ServiceError(f"Cache operation failed: {str(e)}")
    
    async def increment(self, key: str, amount: int = 1, ttl: Optional[int] = None) -> Optional[int]:
        """
        Increment integer value in cache
        
        Args:
            key: Cache key
            amount: Increment amount
            ttl: Time to live in seconds (applied if key is created)
            
        Returns:
            New value or None if operation failed
        """
        try:
            redis = await self._get_redis()
            cache_key = self._build_key(key)
            
            # Use Redis atomic increment
            new_value = await redis.incr(cache_key)
            
            # Set TTL if this is a new key
            if new_value == amount and ttl:
                await redis.expire(cache_key, ttl)
            
            return new_value
            
        except Exception as e:
            self.logger.error(f"Cache increment failed for key {key}: {str(e)}")
            return None
    
    async def get_ttl(self, key: str) -> Optional[int]:
        """
        Get remaining TTL for key
        
        Args:
            key: Cache key
            
        Returns:
            Remaining TTL in seconds or None if key doesn't exist
        """
        try:
            redis = await self._get_redis()
            cache_key = self._build_key(key)
            
            # Redis TTL returns -1 for no expiry, -2 for non-existent
            ttl = await redis.client.ttl(cache_key)
            
            if ttl == -2:  # Key doesn't exist
                return None
            elif ttl == -1:  # No expiry
                return -1
            else:
                return ttl
                
        except Exception as e:
            self.logger.error(f"Cache TTL check failed for key {key}: {str(e)}")
            return None
    
    async def clear_namespace(self) -> bool:
        """
        Clear all keys in current namespace
        
        Returns:
            Success status
        """
        try:
            redis = await self._get_redis()
            pattern = self._build_key("*")
            
            # Note: This uses Redis SCAN for production, but for simplicity:
            # In production, you'd use a more sophisticated pattern matching
            self.logger.warning("Namespace clearing not fully implemented for safety")
            return False
            
        except Exception as e:
            self.logger.error(f"Namespace clear failed: {str(e)}")
            return False
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics
        
        Returns:
            Dictionary with cache statistics
        """
        try:
            # This would provide cache hit/miss ratios, memory usage, etc.
            # Implementation depends on Redis monitoring capabilities
            return {
                "namespace": self.namespace,
                "default_ttl": self.default_ttl,
                "status": "active"
            }
        except Exception as e:
            self.logger.error(f"Cache stats retrieval failed: {str(e)}")
            return {"error": str(e)}


# Global cache instances for different purposes
session_cache = CacheManager(namespace="sessions", default_ttl=7200)  # 2 hours
config_cache = CacheManager(namespace="config", default_ttl=3600)     # 1 hour
response_cache = CacheManager(namespace="responses", default_ttl=300) # 5 minutes