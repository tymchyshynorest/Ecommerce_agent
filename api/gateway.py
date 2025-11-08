from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from .routes import conversation, admin, health
from .middleware.auth import AuthMiddleware
from .middleware.rate_limiter import RateLimitingMiddleware
from .middleware.tenant_resolver import TenantResolverMiddleware
from utils.logger import setup_logging
from business.config.loader import ConfigLoader
from database import db_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan manager for startup and shutdown events"""
    # Startup
    setup_logging()
    
    # Initialize database
    db_success = await db_manager.initialize_database()
    if not db_success:
        logging.error("Failed to initialize database")
        raise RuntimeError("Database initialization failed")
    
    await ConfigLoader.initialize()
    logging.info("Voice Engine API started successfully")
    
    yield
    
    # Shutdown
    logging.info("Voice Engine API shutting down")


app = FastAPI(
    title="Voice Engine API",
    description="Multi-tenant voice AI engine with domain-specific capabilities",
    version="1.0.0",
    lifespan=lifespan
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TenantResolverMiddleware)
app.add_middleware(AuthMiddleware)
app.add_middleware(RateLimitingMiddleware)

# Routes
app.include_router(conversation.router, prefix="/api/v1/conversation", tags=["conversation"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(health.router, prefix="/api/v1/health", tags=["health"])


@app.get("/")
async def root():
    return {"message": "Voice Engine API", "status": "healthy", "database": "initialized"}