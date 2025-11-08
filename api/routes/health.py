from fastapi import APIRouter, Depends
from data.stores.redis_store import RedisStore
from data.stores.postgres_store import PostgresStore
from data.stores.qdrant_store import QdrantStore


router = APIRouter()


@router.get("/")
async def health_check():
    """Basic health check"""
    return {"status": "healthy", "service": "voice-engine"}


@router.get("/detailed")
async def detailed_health_check(
    redis: RedisStore = Depends(RedisStore.get_instance),
    postgres: PostgresStore = Depends(PostgresStore.get_instance),
    qdrant: QdrantStore = Depends(QdrantStore.get_instance)
):
    """Detailed health check with dependencies"""
    checks = {
        "api": "healthy",
        "redis": await redis.health_check(),
        "postgres": await postgres.health_check(),
        "qdrant": await qdrant.health_check()
    }
    
    overall_status = "healthy" if all(
        status == "healthy" for status in checks.values()
    ) else "degraded"
    
    return {"status": overall_status, "checks": checks}