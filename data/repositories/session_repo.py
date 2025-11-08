import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy import text
from data.stores.postgres_store import PostgresStore
from data.models.session import Session, ConversationTurn
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class SessionRepository:
    """Repository for session data operations"""
    
    def __init__(self):
        self.postgres = None
    
    async def _get_postgres(self):
        """Lazy initialization of postgres connection"""
        if self.postgres is None:
            self.postgres = await PostgresStore.get_instance()
        return self.postgres
    
    async def create_session(self, session_data: Dict[str, Any]) -> Session:
        """Create a new session"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                session = Session(**session_data)
                db_session.add(session)
                await db_session.commit()
                await db_session.refresh(session)
                return session
                
        except Exception as e:
            logger.error(f"Failed to create session: {str(e)}")
            raise ServiceError(f"Session creation failed: {str(e)}")
    
    async def get_session_by_id(self, session_id: str) -> Optional[Session]:
        """Get session by ID"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    text("SELECT * FROM sessions WHERE session_id = :session_id"),
                    {"session_id": session_id}
                )
                session_data = result.fetchone()
                
                if not session_data:
                    return None
                
                return Session(**dict(session_data._mapping))
                
        except Exception as e:
            logger.error(f"Failed to get session: {str(e)}")
            raise ServiceError(f"Session retrieval failed: {str(e)}")
    
    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update session data"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                if not updates:
                    return True
                
                set_clauses = []
                params = {"session_id": session_id}
                
                for key, value in updates.items():
                    set_clauses.append(f"{key} = :{key}")
                    params[key] = value
                
                set_clauses.append("updated_at = NOW()")
                
                query = f"UPDATE sessions SET {', '.join(set_clauses)} WHERE session_id = :session_id"
                await db_session.execute(text(query), params)
                await db_session.commit()
                
                return True
                
        except Exception as e:
            logger.error(f"Failed to update session: {str(e)}")
            raise ServiceError(f"Session update failed: {str(e)}")
    
    async def add_conversation_turn(self, turn_data: Dict[str, Any]) -> ConversationTurn:
        """Add a conversation turn"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                # Get next turn number
                result = await db_session.execute(
                    text("""
                        SELECT COALESCE(MAX(turn_number), 0) as max_turn 
                        FROM conversation_turns 
                        WHERE session_id = :session_id
                    """),
                    {"session_id": turn_data["session_id"]}
                )
                max_turn = result.scalar() or 0
                
                turn_data["turn_number"] = max_turn + 1
                turn = ConversationTurn(**turn_data)
                
                db_session.add(turn)
                await db_session.commit()
                await db_session.refresh(turn)
                
                return turn
                
        except Exception as e:
            logger.error(f"Failed to add conversation turn: {str(e)}")
            raise ServiceError(f"Conversation turn creation failed: {str(e)}")
    
    async def get_conversation_history(self, session_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get conversation history for session"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    text("""
                        SELECT turn_number, user_input, system_response, user_intent, 
                               system_intent, tools_used, timestamp
                        FROM conversation_turns 
                        WHERE session_id = :session_id 
                        ORDER BY turn_number DESC 
                        LIMIT :limit
                    """),
                    {"session_id": session_id, "limit": limit}
                )
                
                turns = result.fetchall()
                return [
                    {
                        "turn_number": turn.turn_number,
                        "user_input": turn.user_input,
                        "system_response": turn.system_response,
                        "user_intent": turn.user_intent,
                        "system_intent": turn.system_intent,
                        "tools_used": turn.tools_used or [],
                        "timestamp": turn.timestamp.isoformat()
                    }
                    for turn in reversed(turns)  # Return in chronological order
                ]
                
        except Exception as e:
            logger.error(f"Failed to get conversation history: {str(e)}")
            raise ServiceError(f"History retrieval failed: {str(e)}")
    
    async def get_active_sessions_by_tenant(self, tenant_id: str, hours: int = 24) -> List[Session]:
        """Get active sessions for tenant within time range"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    text("""
                        SELECT * FROM sessions 
                        WHERE tenant_id = :tenant_id 
                        AND status = 'active'
                        AND created_at >= NOW() - INTERVAL ':hours hours'
                        ORDER BY created_at DESC
                    """),
                    {"tenant_id": tenant_id, "hours": hours}
                )
                
                sessions = result.fetchall()
                return [Session(**dict(session._mapping)) for session in sessions]
                
        except Exception as e:
            logger.error(f"Failed to get active sessions: {str(e)}")
            raise ServiceError(f"Active sessions retrieval failed: {str(e)}")
    
    async def close_session(self, session_id: str) -> bool:
        """Close a session"""
        try:
            postgres = await self._get_postgres()
            
            async with postgres.get_session() as db_session:
                await db_session.execute(
                    text("""
                        UPDATE sessions 
                        SET status = 'closed', updated_at = NOW() 
                        WHERE session_id = :session_id
                    """),
                    {"session_id": session_id}
                )
                await db_session.commit()
                return True
                
        except Exception as e:
            logger.error(f"Failed to close session: {str(e)}")
            raise ServiceError(f"Session closure failed: {str(e)}")