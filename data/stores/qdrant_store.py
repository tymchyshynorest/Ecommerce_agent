import logging
import os
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class QdrantStore:
    """Qdrant vector store"""
    
    _instance = None
    _client = None
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._initialize_client()
    
    @classmethod
    async def get_instance(cls):
        """Get singleton instance"""
        if cls._instance is None:
            cls._instance = QdrantStore()
            await cls._instance.initialize()
        return cls._instance
    
    def _initialize_client(self):
        """Initialize Qdrant client"""
        try:
            qdrant_url = os.getenv("QDRANT_URL", "http://localhost:6333")
            self._client = QdrantClient(url=qdrant_url)
            
        except Exception as e:
            self.logger.error(f"Failed to initialize Qdrant client: {str(e)}")
            raise ServiceError(f"Qdrant initialization failed: {str(e)}")
    
    async def initialize(self):
        """Test Qdrant connection"""
        try:
            self._client.get_collections()
            self.logger.info("Qdrant connection established")
        except Exception as e:
            self.logger.error(f"Qdrant connection test failed: {str(e)}")
            raise ServiceError(f"Qdrant connection failed: {str(e)}")
    
    async def health_check(self) -> str:
        """Check Qdrant health"""
        try:
            self._client.get_collections()
            return "healthy"
        except Exception as e:
            self.logger.error(f"Qdrant health check failed: {str(e)}")
            return "unhealthy"
    
    def get_client(self) -> QdrantClient:
        """Get Qdrant client instance"""
        return self._client