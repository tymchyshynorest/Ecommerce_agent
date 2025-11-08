from fastapi import APIRouter, Depends, HTTPException, status
from typing import List, Dict, Any
from pydantic import BaseModel

from business.managers.tenant_manager import TenantManager
from business.managers.session_manager import SessionManager
from data.stores.postgres_store import PostgresStore
from api.middleware.auth import validate_api_key


router = APIRouter()


class TenantResponse(BaseModel):
    tenant_id: str
    name: str
    primary_domain: str
    is_active: bool
    created_at: str


class SessionStatsResponse(BaseModel):
    total_sessions: int
    active_sessions: int
    average_session_length: float
    domains_usage: Dict[str, int]


@router.get("/tenants", response_model=List[TenantResponse])
async def list_tenants(tenant_id: str = Depends(validate_api_key)):
    """Get list of all tenants (admin only)"""
    try:
        tenant_manager = TenantManager()
        tenants = await tenant_manager.get_all_active_tenants()
        return tenants
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve tenants: {str(e)}"
        )


@router.get("/tenants/{target_tenant_id}", response_model=TenantResponse)
async def get_tenant_details(target_tenant_id: str, tenant_id: str = Depends(validate_api_key)):
    """Get detailed information about a specific tenant"""
    try:
        tenant_manager = TenantManager()
        tenant = await tenant_manager.get_tenant(target_tenant_id)
        
        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant not found: {target_tenant_id}"
            )
        
        return TenantResponse(
            tenant_id=tenant["tenant_id"],
            name=tenant["name"],
            primary_domain=tenant["primary_domain"],
            is_active=tenant["is_active"],
            created_at=tenant.get("created_at", "")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve tenant details: {str(e)}"
        )


@router.get("/sessions/stats", response_model=SessionStatsResponse)
async def get_session_statistics(tenant_id: str = Depends(validate_api_key)):
    """Get session statistics"""
    try:
        postgres = await PostgresStore.get_instance()
        
        async with postgres.get_session() as session:
            from sqlalchemy import text
            
            # Total sessions
            result = await session.execute(
                text("SELECT COUNT(*) as total FROM sessions WHERE tenant_id = :tenant_id"),
                {"tenant_id": tenant_id}
            )
            total_sessions = result.scalar() or 0
            
            # Active sessions
            result = await session.execute(
                text("SELECT COUNT(*) as active FROM sessions WHERE tenant_id = :tenant_id AND status = 'active'"),
                {"tenant_id": tenant_id}
            )
            active_sessions = result.scalar() or 0
            
            # Domain usage
            result = await session.execute(
                text("""
                    SELECT domain, COUNT(*) as count 
                    FROM sessions 
                    WHERE tenant_id = :tenant_id 
                    GROUP BY domain
                """),
                {"tenant_id": tenant_id}
            )
            domains_usage = {row.domain: row.count for row in result.fetchall()}
            
            # Average session length (in turns)
            result = await session.execute(
                text("""
                    SELECT AVG(turn_count) as avg_turns 
                    FROM (
                        SELECT session_id, COUNT(*) as turn_count 
                        FROM conversation_turns 
                        WHERE session_id IN (
                            SELECT session_id FROM sessions WHERE tenant_id = :tenant_id
                        )
                        GROUP BY session_id
                    ) as session_turns
                """),
                {"tenant_id": tenant_id}
            )
            avg_turns = result.scalar() or 0.0
        
        return SessionStatsResponse(
            total_sessions=total_sessions,
            active_sessions=active_sessions,
            average_session_length=round(avg_turns, 2),
            domains_usage=domains_usage
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve session statistics: {str(e)}"
        )


@router.get("/sessions/{session_id}/history")
async def get_session_history(session_id: str, tenant_id: str = Depends(validate_api_key)):
    """Get detailed history for a specific session"""
    try:
        session_manager = SessionManager()
        
        # Verify session belongs to tenant
        session = await session_manager.get_session(session_id)
        if session.tenant_id != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Session does not belong to your tenant"
            )
        
        history = await session_manager.get_session_history(session_id, limit=50)
        
        return {
            "session_id": session_id,
            "tenant_id": tenant_id,
            "domain": session.domain,
            "history": history
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve session history: {str(e)}"
        )