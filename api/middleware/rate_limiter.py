from fastapi import Request, HTTPException, status
import asyncio
import time
import logging
from data.stores.redis_store import RedisStore


logger = logging.getLogger(__name__)


class RateLimitingMiddleware:
    """Rate limiting middleware based on tenant and endpoint"""
    
    def __init__(self):
        self.redis_prefix = "rate_limit"
    
    async def __call__(self, request: Request, call_next):
        """Apply rate limiting to incoming requests"""
        # Skip rate limiting for health checks
        if request.url.path in ["/api/v1/health", "/api/v1/health/detailed"]:
            return await call_next(request)
        
        tenant_id = getattr(request.state, 'tenant_id', None)
        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Tenant not identified for rate limiting"
            )
        
        # Get rate limit configuration for tenant
        rate_limit = await self.get_tenant_rate_limit(tenant_id)
        endpoint = request.url.path
        
        # Check rate limit
        if not await self.check_rate_limit(tenant_id, endpoint, rate_limit):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded"
            )
        
        # Process request
        response = await call_next(request)
        return response
    
    async def get_tenant_rate_limit(self, tenant_id: str) -> int:
        """Get rate limit for tenant"""
        try:
            postgres = await PostgresStore.get_instance()
            async with postgres.get_session() as session:
                result = await session.execute(
                    "SELECT rate_limit FROM tenants WHERE tenant_id = :tenant_id",
                    {"tenant_id": tenant_id}
                )
                tenant = result.fetchone()
                return tenant.rate_limit if tenant else 1000  # default
                
        except Exception as e:
            logger.error(f"Failed to get tenant rate limit: {str(e)}")
            return 1000  # default fallback
    
    async def check_rate_limit(self, tenant_id: str, endpoint: str, limit: int) -> bool:
        """Check if request is within rate limit"""
        try:
            redis = await RedisStore.get_instance()
            key = f"{self.redis_prefix}:{tenant_id}:{endpoint}:{int(time.time() // 3600)}"
            
            current = await redis.incr(key)
            if current == 1:
                await redis.expire(key, 3600)  # Expire after 1 hour
            
            return current <= limit
            
        except Exception as e:
            logger.error(f"Rate limit check failed: {str(e)}")
            return True  # Fail open