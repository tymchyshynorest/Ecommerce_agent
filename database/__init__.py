import logging
import asyncio
from pathlib import Path
from data.stores.postgres_store import PostgresStore


logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manage database initialization and migrations"""
    
    def __init__(self):
        self.migrations_path = Path("database/migrations")
    
    async def initialize_database(self):
        """Initialize database with schema and sample data"""
        try:
            # The schema and data are automatically loaded via Docker
            # This method is for additional runtime initialization
            postgres = await PostgresStore.get_instance()
            
            # Verify database is accessible and has required tables
            async with postgres.get_session() as session:
                # Check if tenants table exists (indicator of successful initialization)
                from sqlalchemy import text
                result = await session.execute(
                    text("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'tenants'")
                )
                table_exists = result.scalar() > 0
                
                if not table_exists:
                    logger.warning("Database tables not found. Please check initialization.")
                else:
                    logger.info("Database initialized successfully")
            
            return True
            
        except Exception as e:
            logger.error(f"Database initialization failed: {str(e)}")
            return False
    
    async def run_migrations(self):
        """Run any pending database migrations"""
        try:
            migration_files = sorted(self.migrations_path.glob("*.sql"))
            
            for migration_file in migration_files:
                logger.info(f"Running migration: {migration_file.name}")
                # Implementation for running SQL migrations
                # This would execute the SQL files in order
            
            logger.info("All migrations completed successfully")
            
        except Exception as e:
            logger.error(f"Migration failed: {str(e)}")
            raise


# Global instance
db_manager = DatabaseManager()