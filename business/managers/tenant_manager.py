import logging
from typing import Optional, Dict, Any, List
from data.stores.postgres_store import PostgresStore
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class TenantManager:
    """Manager for tenant operations"""
    
    def __init__(self):
        pass
    
    async def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        """Get tenant details by ID"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("""
                        SELECT tenant_id, name, description, primary_domain, 
                               supported_domains, api_configs, features, 
                               business_rules, validation_rules, is_active, rate_limit
                        FROM tenants 
                        WHERE tenant_id = :tenant_id
                    """),
                    {"tenant_id": tenant_id}
                )
                tenant = result.fetchone()
                
                if not tenant:
                    return None
                
                return {
                    "tenant_id": tenant.tenant_id,
                    "name": tenant.name,
                    "description": tenant.description,
                    "primary_domain": tenant.primary_domain,
                    "supported_domains": tenant.supported_domains,
                    "api_configs": tenant.api_configs,
                    "features": tenant.features,
                    "business_rules": tenant.business_rules,
                    "validation_rules": tenant.validation_rules,
                    "is_active": tenant.is_active,
                    "rate_limit": tenant.rate_limit
                }
                
        except Exception as e:
            logger.error(f"Failed to get tenant: {str(e)}")
            raise ServiceError(f"Tenant retrieval failed: {str(e)}")
    
    async def get_tenant_domains(self, tenant_id: str) -> List[str]:
        """Get supported domains for a tenant"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("SELECT supported_domains FROM tenants WHERE tenant_id = :tenant_id"),
                    {"tenant_id": tenant_id}
                )
                tenant = result.fetchone()
                
                if not tenant:
                    return []
                
                return tenant.supported_domains or []
                
        except Exception as e:
            logger.error(f"Failed to get tenant domains: {str(e)}")
            return []
    
    async def validate_tenant_domain(self, tenant_id: str, domain: str) -> bool:
        """Validate that tenant supports the given domain"""
        try:
            supported_domains = await self.get_tenant_domains(tenant_id)
            return domain in supported_domains
            
        except Exception as e:
            logger.error(f"Domain validation failed: {str(e)}")
            return False
    
    async def get_tenant_api_config(self, tenant_id: str, api_name: str) -> Optional[Dict[str, Any]]:
        """Get API configuration for tenant"""
        try:
            tenant = await self.get_tenant(tenant_id)
            if not tenant:
                return None
            
            api_configs = tenant.get("api_configs", {})
            return api_configs.get(api_name)
            
        except Exception as e:
            logger.error(f"Failed to get API config: {str(e)}")
            return None
    
    async def get_all_active_tenants(self) -> List[Dict[str, Any]]:
        """Get all active tenants"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("""
                        SELECT tenant_id, name, primary_domain, is_active, created_at
                        FROM tenants 
                        WHERE is_active = true
                        ORDER BY name
                    """)
                )
                tenants = result.fetchall()
                
                return [
                    {
                        "tenant_id": tenant.tenant_id,
                        "name": tenant.name,
                        "primary_domain": tenant.primary_domain,
                        "is_active": tenant.is_active,
                        "created_at": tenant.created_at.isoformat()
                    }
                    for tenant in tenants
                ]
                
        except Exception as e:
            logger.error(f"Failed to get active tenants: {str(e)}")
            return []