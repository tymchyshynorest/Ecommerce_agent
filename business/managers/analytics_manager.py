import logging
import time
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
from data.stores.postgres_store import PostgresStore
from data.stores.redis_store import RedisStore
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


@dataclass
class SessionAnalytics:
    session_id: str
    tenant_id: str
    duration_seconds: int
    turn_count: int
    domains_used: List[str]
    tools_used: List[str]
    success_rate: float
    user_satisfaction: Optional[int] = None


@dataclass
class TenantAnalytics:
    tenant_id: str
    total_sessions: int
    active_sessions: int
    average_session_duration: float
    popular_domains: Dict[str, int]
    tool_usage: Dict[str, int]
    error_rate: float


class AnalyticsManager:
    """Manager for analytics and reporting"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.redis_prefix = "analytics"
    
    async def track_session_start(self, session_id: str, tenant_id: str, domain: str):
        """Track session start"""
        try:
            redis = await RedisStore.get_instance()
            
            timestamp = int(time.time())
            await redis.set(
                f"{self.redis_prefix}:session:{session_id}:start",
                timestamp,
                expire=86400  # 24 hours
            )
            
            await redis.set(
                f"{self.redis_prefix}:session:{session_id}:domain",
                domain,
                expire=86400
            )
            
            # Increment tenant session counter
            await redis.incr(f"{self.redis_prefix}:tenant:{tenant_id}:sessions:total")
            await redis.incr(f"{self.redis_prefix}:tenant:{tenant_id}:sessions:active")
            
            # Track domain usage
            await redis.zincrby(
                f"{self.redis_prefix}:tenant:{tenant_id}:domains",
                1,
                domain
            )
            
            logger.debug(f"Tracked session start: {session_id}")
            
        except Exception as e:
            logger.error(f"Failed to track session start: {str(e)}")
    
    async def track_session_end(self, session_id: str, tenant_id: str, user_satisfaction: Optional[int] = None):
        """Track session end and calculate analytics"""
        try:
            redis = await RedisStore.get_instance()
            
            # Get session start time
            start_time_str = await redis.get(f"{self.redis_prefix}:session:{session_id}:start")
            if not start_time_str:
                logger.warning(f"No start time found for session: {session_id}")
                return
            
            start_time = int(start_time_str)
            duration = int(time.time()) - start_time
            
            # Get session data from database
            session_data = await self._get_session_data(session_id)
            if not session_data:
                return
            
            # Calculate analytics
            analytics = SessionAnalytics(
                session_id=session_id,
                tenant_id=tenant_id,
                duration_seconds=duration,
                turn_count=session_data["turn_count"],
                domains_used=session_data["domains_used"],
                tools_used=session_data["tools_used"],
                success_rate=session_data["success_rate"],
                user_satisfaction=user_satisfaction
            )
            
            # Store session analytics
            await self._store_session_analytics(analytics)
            
            # Update tenant analytics
            await self._update_tenant_analytics(tenant_id, analytics)
            
            # Decrement active sessions
            await redis.decr(f"{self.redis_prefix}:tenant:{tenant_id}:sessions:active")
            
            # Clean up session tracking keys
            await redis.delete(f"{self.redis_prefix}:session:{session_id}:start")
            await redis.delete(f"{self.redis_prefix}:session:{session_id}:domain")
            
            logger.debug(f"Tracked session end: {session_id}, duration: {duration}s")
            
        except Exception as e:
            logger.error(f"Failed to track session end: {str(e)}")
    
    async def track_tool_usage(self, session_id: str, tenant_id: str, tool_name: str, success: bool):
        """Track tool usage"""
        try:
            redis = await RedisStore.get_instance()
            
            # Increment tool usage counters
            await redis.zincrby(
                f"{self.redis_prefix}:tenant:{tenant_id}:tools",
                1,
                tool_name
            )
            
            if success:
                await redis.zincrby(
                    f"{self.redis_prefix}:tenant:{tenant_id}:tools:success",
                    1,
                    tool_name
                )
            else:
                await redis.zincrby(
                    f"{self.redis_prefix}:tenant:{tenant_id}:tools:errors",
                    1,
                    tool_name
                )
            
            # Track tool usage for this session
            await redis.sadd(
                f"{self.redis_prefix}:session:{session_id}:tools",
                tool_name
            )
            
            logger.debug(f"Tracked tool usage: {tool_name}, success: {success}")
            
        except Exception as e:
            logger.error(f"Failed to track tool usage: {str(e)}")
    
    async def track_conversation_turn(self, session_id: str, tenant_id: str, intent: str, success: bool):
        """Track conversation turn"""
        try:
            redis = await RedisStore.get_instance()
            
            # Increment turn counter
            await redis.incr(f"{self.redis_prefix}:session:{session_id}:turns")
            
            # Track intent usage
            await redis.zincrby(
                f"{self.redis_prefix}:tenant:{tenant_id}:intents",
                1,
                intent
            )
            
            if not success:
                await redis.incr(f"{self.redis_prefix}:session:{session_id}:errors")
            
            logger.debug(f"Tracked conversation turn: {intent}, success: {success}")
            
        except Exception as e:
            logger.error(f"Failed to track conversation turn: {str(e)}")
    
    async def get_tenant_analytics(self, tenant_id: str, days: int = 7) -> TenantAnalytics:
        """Get analytics for a tenant"""
        try:
            postgres = await PostgresStore.get_instance()
            
            # Get session statistics
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                # Total sessions
                result = await session.execute(
                    text("""
                        SELECT COUNT(*) as total_sessions,
                               COUNT(*) FILTER (WHERE status = 'active') as active_sessions,
                               AVG(EXTRACT(EPOCH FROM (updated_at - created_at))) as avg_duration
                        FROM sessions 
                        WHERE tenant_id = :tenant_id 
                        AND created_at >= NOW() - INTERVAL ':days days'
                    """),
                    {"tenant_id": tenant_id, "days": days}
                )
                session_stats = result.fetchone()
                
                # Domain usage
                result = await session.execute(
                    text("""
                        SELECT domain, COUNT(*) as count
                        FROM sessions 
                        WHERE tenant_id = :tenant_id 
                        AND created_at >= NOW() - INTERVAL ':days days'
                        GROUP BY domain
                        ORDER BY count DESC
                        LIMIT 10
                    """),
                    {"tenant_id": tenant_id, "days": days}
                )
                domain_usage = {row.domain: row.count for row in result.fetchall()}
                
                # Tool usage from conversation turns
                result = await session.execute(
                    text("""
                        SELECT DISTINCT jsonb_array_elements_text(tools_used) as tool,
                               COUNT(*) as count
                        FROM conversation_turns ct
                        JOIN sessions s ON ct.session_id = s.session_id
                        WHERE s.tenant_id = :tenant_id
                        AND ct.timestamp >= NOW() - INTERVAL ':days days'
                        AND tools_used IS NOT NULL
                        GROUP BY tool
                        ORDER BY count DESC
                        LIMIT 20
                    """),
                    {"tenant_id": tenant_id, "days": days}
                )
                tool_usage = {row.tool: row.count for row in result.fetchall()}
                
                # Error rate
                result = await session.execute(
                    text("""
                        SELECT 
                            COUNT(*) as total_turns,
                            COUNT(*) FILTER (WHERE system_intent = 'error') as error_turns
                        FROM conversation_turns ct
                        JOIN sessions s ON ct.session_id = s.session_id
                        WHERE s.tenant_id = :tenant_id
                        AND ct.timestamp >= NOW() - INTERVAL ':days days'
                    """),
                    {"tenant_id": tenant_id, "days": days}
                )
                error_stats = result.fetchone()
                error_rate = (error_stats.error_turns / error_stats.total_turns) if error_stats.total_turns > 0 else 0
            
            return TenantAnalytics(
                tenant_id=tenant_id,
                total_sessions=session_stats.total_sessions or 0,
                active_sessions=session_stats.active_sessions or 0,
                average_session_duration=session_stats.avg_duration or 0,
                popular_domains=domain_usage,
                tool_usage=tool_usage,
                error_rate=error_rate
            )
            
        except Exception as e:
            logger.error(f"Failed to get tenant analytics: {str(e)}")
            raise ServiceError(f"Analytics retrieval failed: {str(e)}")
    
    async def get_session_analytics(self, session_id: str) -> Optional[SessionAnalytics]:
        """Get analytics for a specific session"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                # Get session basic info
                result = await session.execute(
                    text("""
                        SELECT s.session_id, s.tenant_id, s.domain, s.created_at, s.updated_at,
                               COUNT(ct.id) as turn_count
                        FROM sessions s
                        LEFT JOIN conversation_turns ct ON s.session_id = ct.session_id
                        WHERE s.session_id = :session_id
                        GROUP BY s.session_id, s.tenant_id, s.domain, s.created_at, s.updated_at
                    """),
                    {"session_id": session_id}
                )
                session_info = result.fetchone()
                
                if not session_info:
                    return None
                
                # Get tools used in this session
                result = await session.execute(
                    text("""
                        SELECT DISTINCT jsonb_array_elements_text(tools_used) as tool
                        FROM conversation_turns
                        WHERE session_id = :session_id
                        AND tools_used IS NOT NULL
                    """),
                    {"session_id": session_id}
                )
                tools_used = [row.tool for row in result.fetchall()]
                
                # Calculate success rate
                result = await session.execute(
                    text("""
                        SELECT 
                            COUNT(*) as total_turns,
                            COUNT(*) FILTER (WHERE system_intent != 'error') as successful_turns
                        FROM conversation_turns
                        WHERE session_id = :session_id
                    """),
                    {"session_id": session_id}
                )
                success_stats = result.fetchone()
                success_rate = (success_stats.successful_turns / success_stats.total_turns) if success_stats.total_turns > 0 else 1.0
                
                duration = (session_info.updated_at - session_info.created_at).total_seconds()
                
                return SessionAnalytics(
                    session_id=session_id,
                    tenant_id=session_info.tenant_id,
                    duration_seconds=int(duration),
                    turn_count=session_info.turn_count,
                    domains_used=[session_info.domain],
                    tools_used=tools_used,
                    success_rate=success_rate
                )
                
        except Exception as e:
            logger.error(f"Failed to get session analytics: {str(e)}")
            return None
    
    async def _get_session_data(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session data for analytics"""
        try:
            analytics = await self.get_session_analytics(session_id)
            if not analytics:
                return None
            
            return {
                "turn_count": analytics.turn_count,
                "domains_used": analytics.domains_used,
                "tools_used": analytics.tools_used,
                "success_rate": analytics.success_rate
            }
            
        except Exception as e:
            logger.error(f"Failed to get session data: {str(e)}")
            return None
    
    async def _store_session_analytics(self, analytics: SessionAnalytics):
        """Store session analytics in database"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                await session.execute(
                    text("""
                        INSERT INTO session_analytics 
                        (session_id, tenant_id, duration_seconds, turn_count, domains_used, 
                         tools_used, success_rate, user_satisfaction, analyzed_at)
                        VALUES 
                        (:session_id, :tenant_id, :duration_seconds, :turn_count, :domains_used,
                         :tools_used, :success_rate, :user_satisfaction, NOW())
                    """),
                    {
                        "session_id": analytics.session_id,
                        "tenant_id": analytics.tenant_id,
                        "duration_seconds": analytics.duration_seconds,
                        "turn_count": analytics.turn_count,
                        "domains_used": analytics.domains_used,
                        "tools_used": analytics.tools_used,
                        "success_rate": analytics.success_rate,
                        "user_satisfaction": analytics.user_satisfaction
                    }
                )
                await session.commit()
                
        except Exception as e:
            logger.error(f"Failed to store session analytics: {str(e)}")
    
    async def _update_tenant_analytics(self, tenant_id: str, session_analytics: SessionAnalytics):
        """Update tenant-level analytics"""
        try:
            redis = await RedisStore.get_instance()
            
            # Update various counters and aggregates
            pipeline = redis.pipeline()
            
            # Update session duration average
            pipeline.zadd(
                f"{self.redis_prefix}:tenant:{tenant_id}:durations",
                {session_analytics.session_id: session_analytics.duration_seconds}
            )
            
            # Update tools usage
            for tool in session_analytics.tools_used:
                pipeline.zincrby(
                    f"{self.redis_prefix}:tenant:{tenant_id}:tools:aggregate",
                    1,
                    tool
                )
            
            await pipeline.execute()
            
        except Exception as e:
            logger.error(f"Failed to update tenant analytics: {str(e)}")
    
    async def export_analytics(self, tenant_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Export analytics data for reporting"""
        try:
            analytics = await self.get_tenant_analytics(tenant_id)
            
            # Get additional detailed data
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                # Get daily session counts
                result = await session.execute(
                    text("""
                        SELECT DATE(created_at) as date, COUNT(*) as session_count
                        FROM sessions
                        WHERE tenant_id = :tenant_id
                        AND created_at BETWEEN :start_date AND :end_date
                        GROUP BY DATE(created_at)
                        ORDER BY date
                    """),
                    {"tenant_id": tenant_id, "start_date": start_date, "end_date": end_date}
                )
                daily_sessions = {row.date.isoformat(): row.session_count for row in result.fetchall()}
                
                # Get user satisfaction data
                result = await session.execute(
                    text("""
                        SELECT user_satisfaction, COUNT(*) as count
                        FROM session_analytics
                        WHERE tenant_id = :tenant_id
                        AND analyzed_at BETWEEN :start_date AND :end_date
                        AND user_satisfaction IS NOT NULL
                        GROUP BY user_satisfaction
                        ORDER BY user_satisfaction
                    """),
                    {"tenant_id": tenant_id, "start_date": start_date, "end_date": end_date}
                )
                satisfaction_scores = {row.user_satisfaction: row.count for row in result.fetchall()}
            
            return {
                "tenant_id": tenant_id,
                "period": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat()
                },
                "summary": {
                    "total_sessions": analytics.total_sessions,
                    "active_sessions": analytics.active_sessions,
                    "average_session_duration": analytics.average_session_duration,
                    "error_rate": analytics.error_rate
                },
                "domain_usage": analytics.popular_domains,
                "tool_usage": analytics.tool_usage,
                "daily_sessions": daily_sessions,
                "user_satisfaction": satisfaction_scores
            }
            
        except Exception as e:
            logger.error(f"Failed to export analytics: {str(e)}")
            raise ServiceError(f"Analytics export failed: {str(e)}")