import logging
from typing import Optional, Dict, Any, List
from sqlalchemy import text
from data.stores.postgres_store import PostgresStore
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class ConfigRepository:
    """Repository for configuration data operations"""
    
    def __init__(self):
        self.postgres = None
    
    async def _get_postgres(self):
        """Lazy initialization of postgres connection"""
        if self.postgres is None:
            self.postgres = await PostgresStore.get_instance()
        return self.postgres
    
    async def get_tenant_config(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        """Get tenant configuration"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    text("""
                        SELECT tenant_id, name, primary_domain, supported_domains,
                               api_configs, features, business_rules, validation_rules,
                               rate_limit, is_active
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
                    "primary_domain": tenant.primary_domain,
                    "supported_domains": tenant.supported_domains or [],
                    "api_configs": tenant.api_configs or {},
                    "features": tenant.features or {},
                    "business_rules": tenant.business_rules or {},
                    "validation_rules": tenant.validation_rules or {},
                    "rate_limit": tenant.rate_limit,
                    "is_active": tenant.is_active
                }
                
        except Exception as e:
            logger.error(f"Failed to get tenant config: {str(e)}")
            raise ServiceError(f"Tenant config retrieval failed: {str(e)}")
    
    async def get_tenant_api_keys(self, tenant_id: str) -> List[Dict[str, Any]]:
        """Get API keys for tenant"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    text("""
                        SELECT api_key, name, permissions, rate_limit, is_active, created_at, expires_at
                        FROM tenant_api_keys 
                        WHERE tenant_id = :tenant_id 
                        AND is_active = true
                        AND (expires_at IS NULL OR expires_at > NOW())
                    """),
                    {"tenant_id": tenant_id}
                )
                
                api_keys = result.fetchall()
                return [
                    {
                        "api_key": key.api_key,
                        "name": key.name,
                        "permissions": key.permissions or [],
                        "rate_limit": key.rate_limit,
                        "is_active": key.is_active,
                        "created_at": key.created_at.isoformat(),
                        "expires_at": key.expires_at.isoformat() if key.expires_at else None
                    }
                    for key in api_keys
                ]
                
        except Exception as e:
            logger.error(f"Failed to get tenant API keys: {str(e)}")
            raise ServiceError(f"API keys retrieval failed: {str(e)}")
    
    async def validate_api_key(self, api_key: str) -> Optional[Dict[str, Any]]:
        """Validate API key and return tenant info"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    text("""
                        SELECT t.tenant_id, t.name, t.primary_domain, t.is_active as tenant_active,
                               tak.name as key_name, tak.permissions, tak.rate_limit as key_rate_limit,
                               tak.is_active as key_active, tak.expires_at
                        FROM tenant_api_keys tak
                        JOIN tenants t ON tak.tenant_id = t.tenant_id
                        WHERE tak.api_key = :api_key
                        AND tak.is_active = true
                        AND t.is_active = true
                        AND (tak.expires_at IS NULL OR tak.expires_at > NOW())
                    """),
                    {"api_key": api_key}
                )
                
                key_info = result.fetchone()
                if not key_info:
                    return None
                
                return {
                    "tenant_id": key_info.tenant_id,
                    "tenant_name": key_info.name,
                    "primary_domain": key_info.primary_domain,
                    "tenant_active": key_info.tenant_active,
                    "key_name": key_info.key_name,
                    "permissions": key_info.permissions or [],
                    "key_rate_limit": key_info.key_rate_limit,
                    "key_active": key_info.key_active,
                    "expires_at": key_info.expires_at.isoformat() if key_info.expires_at else None
                }
                
        except Exception as e:
            logger.error(f"Failed to validate API key: {str(e)}")
            raise ServiceError(f"API key validation failed: {str(e)}")
    
    async def get_all_tenants(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """Get all tenants"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                query = "SELECT tenant_id, name, primary_domain, is_active, created_at FROM tenants"
                params = {}
                
                if active_only:
                    query += " WHERE is_active = true"
                
                query += " ORDER BY name"
                
                result = await db_session.execute(text(query), params)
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
            logger.error(f"Failed to get all tenants: {str(e)}")
            raise ServiceError(f"Tenants retrieval failed: {str(e)}")
    
    async def update_tenant_config(self, tenant_id: str, updates: Dict[str, Any]) -> bool:
        """Update tenant configuration"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                if not updates:
                    return True
                
                set_clauses = []
                params = {"tenant_id": tenant_id}
                
                for key, value in updates.items():
                    set_clauses.append(f"{key} = :{key}")
                    params[key] = value
                
                set_clauses.append("updated_at = NOW()")
                
                query = f"UPDATE tenants SET {', '.join(set_clauses)} WHERE tenant_id = :tenant_id"
                await db_session.execute(text(query), params)
                await db_session.commit()
                
                return True
                
        except Exception as e:
            logger.error(f"Failed to update tenant config: {str(e)}")
            raise ServiceError(f"Tenant config update failed: {str(e)}")