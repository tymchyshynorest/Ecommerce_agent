from fastapi import Request, HTTPException, status
import logging
from data.stores.postgres_store import PostgresStore


logger = logging.getLogger(__name__)


class TenantResolverMiddleware:
    """Middleware to resolve and validate tenant context"""
    
    async def __call__(self, request: Request, call_next):
        """Resolve tenant from various sources"""
        try:
            # Try to get tenant from header
            tenant_id = request.headers.get("X-Tenant-ID")
            
            if not tenant_id:
                # Try from subdomain
                host = request.headers.get("Host", "")
                if "." in host:
                    subdomain = host.split(".")[0]
                    if subdomain and subdomain != "www":
                        tenant_id = subdomain
            
            if tenant_id:
                # Validate tenant exists and is active
                if await self.validate_tenant(tenant_id):
                    request.state.tenant_id = tenant_id
                else:
                    logger.warning(f"Invalid or inactive tenant: {tenant_id}")
            
            response = await call_next(request)
            return response
            
        except Exception as e:
            logger.error(f"Tenant resolution failed: {str(e)}")
            response = await call_next(request)
            return response
    
    async def validate_tenant(self, tenant_id: str) -> bool:
        """Validate that tenant exists and is active"""
        try:
            postgres = await PostgresStore.get_instance()
            async with postgres.get_session() as session:
                result = await session.execute(
                    "SELECT is_active FROM tenants WHERE tenant_id = :tenant_id",
                    {"tenant_id": tenant_id}
                )
                tenant = result.fetchone()
                return bool(tenant and tenant.is_active)
                
        except Exception as e:
            logger.error(f"Tenant validation failed: {str(e)}")
            return False