import logging
from typing import Optional, List, Dict, Any
from fastapi import Request, HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
import os
from data.stores.postgres_store import PostgresStore
from business.config.loader import ConfigLoader
from utils.error_handler import ServiceError, AuthenticationError


security = HTTPBearer()
logger = logging.getLogger(__name__)


class AuthMiddleware:
    """Authentication middleware for API requests with configuration-driven settings"""
    
    def __init__(self):
        self._auth_config: Optional[Dict[str, Any]] = None
        self._skip_paths: Optional[List[str]] = None
    
    async def _get_auth_config(self) -> Dict[str, Any]:
        """Get authentication configuration"""
        if self._auth_config is None:
            try:
                self._auth_config = await ConfigLoader.get_api_config("authentication")
            except ServiceError:
                # Fallback to environment variables and defaults
                self._auth_config = {
                    "jwt_algorithm": os.getenv("JWT_ALGORITHM", "HS256"),
                    "secret_key": os.getenv("SECRET_KEY", "fallback-secret-key-change-in-production"),
                    "token_prefix": "Bearer ",
                    "skip_paths": ["/health", "/docs", "/openapi.json", "/redoc"]
                }
        return self._auth_config
    
    async def _get_skip_paths(self) -> List[str]:
        """Get paths that skip authentication"""
        if self._skip_paths is None:
            config = await self._get_auth_config()
            self._skip_paths = config.get("skip_paths", [])
        return self._skip_paths
    
    async def __call__(self, request: Request, call_next):
        """Process incoming request with authentication"""
        try:
            # Check if path should skip authentication
            skip_paths = await self._get_skip_paths()
            if any(request.url.path.startswith(path) for path in skip_paths):
                return await call_next(request)
            
            # Extract and validate authentication
            auth_header = request.headers.get("Authorization")
            if not auth_header:
                raise AuthenticationError(
                    message="Authentication required",
                    details={"path": request.url.path, "method": request.method}
                )
            
            # Determine authentication method and validate
            tenant_id = await self._authenticate_request(auth_header)
            if not tenant_id:
                raise AuthenticationError(
                    message="Authentication failed",
                    details={"auth_header_present": True, "path": request.url.path}
                )
            
            # Add tenant to request state
            request.state.tenant_id = tenant_id
            
            # Continue processing
            response = await call_next(request)
            return response
            
        except ServiceError as e:
            # Convert ServiceError to HTTPException for middleware
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=e.message
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Authentication processing error: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication processing failed"
            )
    
    async def _authenticate_request(self, auth_header: str) -> Optional[str]:
        """Authenticate request using appropriate method"""
        config = await self._get_auth_config()
        token_prefix = config.get("token_prefix", "Bearer ")
        
        if auth_header.startswith(token_prefix):
            # JWT Token authentication
            token = auth_header[len(token_prefix):]
            return await self._validate_jwt_token(token)
        else:
            # API Key authentication (no prefix)
            return await self._validate_api_key(auth_header)
    
    async def _validate_jwt_token(self, token: str) -> Optional[str]:
        """Validate JWT token and return tenant ID"""
        try:
            config = await self._get_auth_config()
            secret_key = config.get("secret_key")
            algorithm = config.get("jwt_algorithm", "HS256")
            
            # Decode JWT token
            payload = jwt.decode(token, secret_key, algorithms=[algorithm])
            tenant_id = payload.get("tenant_id")
            
            if not tenant_id:
                return None
            
            # Verify tenant exists and is active
            return await self._verify_tenant_active(tenant_id)
            
        except JWTError as e:
            logger.warning(f"JWT validation failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"JWT token validation error: {str(e)}")
            return None
    
    async def _validate_api_key(self, api_key: str) -> Optional[str]:
        """Validate API key and return tenant ID"""
        try:
            postgres = await PostgresStore.get_instance()
            
            # Get API key validation query from configuration
            query_config = await self._get_api_key_validation_query()
            query = query_config["query"]
            params = {"api_key": api_key}
            
            async with postgres.get_session() as session:
                result = await session.execute(query, params)
                api_key_record = result.fetchone()
                
                if not api_key_record:
                    logger.warning(f"Invalid API key attempt: {api_key[:8]}...")
                    return None
                
                # Update last used timestamp
                await self._update_api_key_usage(api_key_record.id)
                
                return api_key_record.tenant_id
            
        except Exception as e:
            logger.error(f"API key validation error: {str(e)}")
            return None
    
    async def _verify_tenant_active(self, tenant_id: str) -> Optional[str]:
        """Verify tenant exists and is active"""
        try:
            postgres = await PostgresStore.get_instance()
            
            query_config = await self._get_tenant_verification_query()
            query = query_config["query"]
            params = {"tenant_id": tenant_id}
            
            async with postgres.get_session() as session:
                result = await session.execute(query, params)
                tenant = result.fetchone()
                
                return tenant.tenant_id if tenant else None
                
        except Exception as e:
            logger.error(f"Tenant verification error: {str(e)}")
            return None
    
    async def _get_api_key_validation_query(self) -> Dict[str, Any]:
        """Get API key validation query from configuration"""
        try:
            auth_config = await ConfigLoader.get_api_config("authentication")
            return auth_config.get("api_key_validation_query", {
                "query": """
                    SELECT tak.id, t.tenant_id, t.name, tak.is_active 
                    FROM tenant_api_keys tak 
                    JOIN tenants t ON tak.tenant_id = t.tenant_id 
                    WHERE tak.api_key = :api_key 
                    AND tak.is_active = true 
                    AND t.is_active = true
                    AND (tak.expires_at IS NULL OR tak.expires_at > NOW())
                """
            })
        except ServiceError:
            return {
                "query": """
                    SELECT tak.id, t.tenant_id, t.name, tak.is_active 
                    FROM tenant_api_keys tak 
                    JOIN tenants t ON tak.tenant_id = t.tenant_id 
                    WHERE tak.api_key = :api_key 
                    AND tak.is_active = true 
                    AND t.is_active = true
                    AND (tak.expires_at IS NULL OR tak.expires_at > NOW())
                """
            }
    
    async def _get_tenant_verification_query(self) -> Dict[str, Any]:
        """Get tenant verification query from configuration"""
        try:
            auth_config = await ConfigLoader.get_api_config("authentication")
            return auth_config.get("tenant_verification_query", {
                "query": "SELECT tenant_id FROM tenants WHERE tenant_id = :tenant_id AND is_active = true"
            })
        except ServiceError:
            return {
                "query": "SELECT tenant_id FROM tenants WHERE tenant_id = :tenant_id AND is_active = true"
            }
    
    async def _update_api_key_usage(self, api_key_id: int):
        """Update API key last used timestamp"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                await session.execute(
                    "UPDATE tenant_api_keys SET last_used = NOW() WHERE id = :id",
                    {"id": api_key_id}
                )
                await session.commit()
                
        except Exception as e:
            logger.warning(f"Failed to update API key usage: {str(e)}")


async def get_current_tenant(request: Request) -> str:
    """Dependency to get current tenant from request state"""
    tenant_id = getattr(request.state, 'tenant_id', None)
    if not tenant_id:
        raise AuthenticationError(
            message="Tenant identification required",
            details={"path": request.url.path}
        )
    return tenant_id


async def validate_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    """Validate API key and return tenant ID using shared authentication logic"""
    try:
        auth_middleware = AuthMiddleware()
        tenant_id = await auth_middleware._validate_api_key(credentials.credentials)
        
        if not tenant_id:
            raise AuthenticationError(
                message="API key validation failed",
                details={"api_key_provided": True}
            )
        
        return tenant_id
        
    except AuthenticationError:
        raise
    except Exception as e:
        logger.error(f"API key validation dependency error: {str(e)}")
        raise AuthenticationError(
            message="API key validation processing failed",
            details={"error": str(e)}
        )