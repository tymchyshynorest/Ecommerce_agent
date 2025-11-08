import logging
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from data.stores.postgres_store import PostgresStore
from data.models.session import Session, ConversationTurn
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class SessionManager:
    """Manager for conversation sessions"""
    
    def __init__(self):
        self.session_timeout = timedelta(hours=24)
    
    async def create_session(
        self, 
        tenant_id: str, 
        domain: str, 
        user_id: Optional[str] = None
    ) -> Session:
        """Create a new conversation session"""
        try:
            postgres = await PostgresStore.get_instance()
            
            session = Session(
                session_id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                user_id=user_id,
                domain=domain,
                expires_at=datetime.utcnow() + self.session_timeout
            )
            
            async with postgres.get_session() as db_session:
                db_session.add(session)
                await db_session.commit()
                await db_session.refresh(session)
            
            logger.info(f"Created session {session.session_id} for tenant {tenant_id}")
            return session
            
        except Exception as e:
            logger.error(f"Failed to create session: {str(e)}")
            raise ServiceError(f"Session creation failed: {str(e)}")
    
    async def get_session(self, session_id: str) -> Session:
        """Get session by ID"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                result = await session.execute(
                    "SELECT * FROM sessions WHERE session_id = :session_id",
                    {"session_id": session_id}
                )
                session_obj = result.fetchone()
                
                if not session_obj:
                    raise ServiceError(f"Session not found: {session_id}")
                
                return session_obj
                
        except ServiceError:
            raise
        except Exception as e:
            logger.error(f"Failed to get session: {str(e)}")
            raise ServiceError(f"Session retrieval failed: {str(e)}")
    
    async def update_session_conversation(
        self, 
        session_id: str, 
        user_input: str, 
        system_response: str,
        user_intent: Optional[str] = None,
        system_intent: Optional[str] = None,
        tools_used: Optional[List[str]] = None
    ):
        """Update session with new conversation turn"""
        try:
            postgres = await PostgresStore.get_instance()
            
            # Get current turn number
            async with postgres.get_session() as db_session:
                result = await db_session.execute(
                    "SELECT COALESCE(MAX(turn_number), 0) FROM conversation_turns WHERE session_id = :session_id",
                    {"session_id": session_id}
                )
                max_turn = result.scalar() or 0
                
                # Create conversation turn
                turn = ConversationTurn(
                    session_id=session_id,
                    turn_number=max_turn + 1,
                    user_input=user_input,
                    user_intent=user_intent,
                    system_response=system_response,
                    system_intent=system_intent,
                    tools_used=tools_used or []
                )
                
                db_session.add(turn)
                
                # Update session timestamp
                await db_session.execute(
                    "UPDATE sessions SET updated_at = NOW() WHERE session_id = :session_id",
                    {"session_id": session_id}
                )
                
                await db_session.commit()
            
            logger.debug(f"Added conversation turn {max_turn + 1} to session {session_id}")
            
        except Exception as e:
            logger.error(f"Failed to update session conversation: {str(e)}")
            raise ServiceError(f"Session update failed: {str(e)}")
    
    async def update_session_data(
        self, 
        session_id: str, 
        extracted_data: Optional[Dict[str, Any]] = None,
        current_step: Optional[str] = None,
        property_data: Optional[Dict[str, Any]] = None
    ):
        """Update session data and state"""
        try:
            postgres = await PostgresStore.get_instance()
            
            updates = {}
            if extracted_data is not None:
                updates["extracted_data"] = extracted_data
            if current_step is not None:
                updates["current_step"] = current_step
            if property_data is not None:
                updates["property_data"] = property_data
            
            if updates:
                async with postgres.get_session() as session:
                    query = "UPDATE sessions SET "
                    query += ", ".join([f"{key} = :{key}" for key in updates.keys()])
                    query += ", updated_at = NOW() WHERE session_id = :session_id"
                    
                    updates["session_id"] = session_id
                    await session.execute(query, updates)
                    await session.commit()
            
        except Exception as e:
            logger.error(f"Failed to update session data: {str(e)}")
            raise ServiceError(f"Session data update failed: {str(e)}")
    
    async def get_session_history(self, session_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get conversation history for session"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                result = await session.execute(
                    """SELECT turn_number, user_input, system_response, timestamp 
                    FROM conversation_turns 
                    WHERE session_id = :session_id 
                    ORDER BY turn_number DESC 
                    LIMIT :limit""",
                    {"session_id": session_id, "limit": limit}
                )
                
                turns = result.fetchall()
                return [
                    {
                        "turn_number": turn.turn_number,
                        "user_input": turn.user_input,
                        "system_response": turn.system_response,
                        "timestamp": turn.timestamp.isoformat()
                    }
                    for turn in reversed(turns)  # Return in chronological order
                ]
                
        except Exception as e:
            logger.error(f"Failed to get session history: {str(e)}")
            raise ServiceError(f"History retrieval failed: {str(e)}")
    
    async def close_session(self, session_id: str):
        """Close a session"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                await session.execute(
                    "UPDATE sessions SET status = 'closed', updated_at = NOW() WHERE session_id = :session_id",
                    {"session_id": session_id}
                )
                await session.commit()
            
            logger.info(f"Closed session {session_id}")
            
        except Exception as e:
            logger.error(f"Failed to close session: {str(e)}")
            raise ServiceError(f"Session closure failed: {str(e)}")