import logging
import os
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from data.models.session import Base
from utils.error_handler import DatabaseError


logger = logging.getLogger(__name__)


class PostgresStore:
    """PostgreSQL data store"""
    
    _instance = None
    _engine = None
    _async_session = None
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._initialize_engine()
    
    @classmethod
    async def get_instance(cls):
        """Get singleton instance"""
        if cls._instance is None:
            cls._instance = PostgresStore()
            await cls._instance.initialize()
        return cls._instance
    
    def _initialize_engine(self):
        """Initialize database engine"""
        try:
            database_url = os.getenv(
                "DATABASE_URL", 
                "postgresql+asyncpg://voice_user:voice_pass@localhost:5432/voice_engine"
            )
            
            # Use async engine for better performance
            self._engine = create_async_engine(
                database_url,
                echo=False,
                pool_size=10,
                max_overflow=20,
                pool_pre_ping=True  # Check connection health
            )
            
            self._async_session = sessionmaker(
                self._engine, class_=AsyncSession, expire_on_commit=False
            )
            
        except Exception as e:
            self.logger.error(f"Failed to initialize PostgreSQL engine: {str(e)}")
            raise DatabaseError(f"Database initialization failed: {str(e)}")
    
    async def initialize(self):
        """Initialize database tables"""
        try:
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            self.logger.info("Database tables initialized")
        except Exception as e:
            self.logger.error(f"Failed to create database tables: {str(e)}")
            raise DatabaseError(f"Table creation failed: {str(e)}")
    
    async def get_session(self) -> AsyncSession:
        """Get database session"""
        if not self._async_session:
            raise DatabaseError("Database not initialized")
        return self._async_session()
    
    async def health_check(self) -> str:
        """Check database health"""
        try:
            async with self.get_session() as session:
                result = await session.execute(text("SELECT 1"))
                return "healthy"
        except Exception as e:
            self.logger.error(f"Database health check failed: {str(e)}")
            return "unhealthy"
    
    async def execute_query(self, query: str, params: dict = None) -> list:
        """Execute a raw query and return results"""
        try:
            async with self.get_session() as session:
                result = await session.execute(text(query), params or {})
                return result.fetchall()
        except Exception as e:
            self.logger.error(f"Query execution failed: {str(e)}")
            raise DatabaseError(f"Query execution failed: {str(e)}")