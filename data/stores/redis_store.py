import logging
import os
import redis.asyncio as redis
from typing import Optional, Any
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class RedisStore:
    """Redis data store for caching and session storage"""
    
    _instance = None
    _client = None
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._initialize_client()
    
    @classmethod
    async def get_instance(cls):
        """Get singleton instance"""
        if cls._instance is None:
            cls._instance = RedisStore()
            await cls._instance.initialize()
        return cls._instance
    
    def _initialize_client(self):
        """Initialize Redis client"""
        try:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self._client = redis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            
        except Exception as e:
            self.logger.error(f"Failed to initialize Redis client: {str(e)}")
            raise ServiceError(f"Redis initialization failed: {str(e)}")
    
    async def initialize(self):
        """Test Redis connection"""
        try:
            await self._client.ping()
            self.logger.info("Redis connection established")
        except Exception as e:
            self.logger.error(f"Redis connection test failed: {str(e)}")
            raise ServiceError(f"Redis connection failed: {str(e)}")
    
    async def get(self, key: str) -> Optional[str]:
        """Get value by key"""
        try:
            return await self._client.get(key)
        except Exception as e:
            self.logger.error(f"Redis GET failed for key {key}: {str(e)}")
            return None
    
    async def set(self, key: str, value: str, expire: Optional[int] = None) -> bool:
        """Set value with optional expiration"""
        try:
            if expire:
                await self._client.setex(key, expire, value)
            else:
                await self._client.set(key, value)
            return True
        except Exception as e:
            self.logger.error(f"Redis SET failed for key {key}: {str(e)}")
            return False
    
    async def delete(self, key: str) -> bool:
        """Delete key"""
        try:
            await self._client.delete(key)
            return True
        except Exception as e:
            self.logger.error(f"Redis DELETE failed for key {key}: {str(e)}")
            return False
    
    async def incr(self, key: str) -> int:
        """Increment counter"""
        try:
            return await self._client.incr(key)
        except Exception as e:
            self.logger.error(f"Redis INCR failed for key {key}: {str(e)}")
            return 0
    
    async def expire(self, key: str, seconds: int) -> bool:
        """Set key expiration"""
        try:
            await self._client.expire(key, seconds)
            return True
        except Exception as e:
            self.logger.error(f"Redis EXPIRE failed for key {key}: {str(e)}")
            return False
    
    async def health_check(self) -> str:
        """Check Redis health"""
        try:
            await self._client.ping()
            return "healthy"
        except Exception as e:
            self.logger.error(f"Redis health check failed: {str(e)}")
            return "unhealthy"