import logging
from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, PointStruct, VectorParams, Distance
from sentence_transformers import SentenceTransformer
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class VectorRepository:
    """Repository for vector store operations"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self.client = QdrantClient("localhost", port=6333)
        self.encoder = SentenceTransformer('all-MiniLM-L6-v2')
        self.collection_name = f"documents_{tenant_id}"
        self._initialize_collection()
    
    def _initialize_collection(self):
        """Initialize Qdrant collection if it doesn't exist"""
        try:
            collections = self.client.get_collections().collections
            collection_names = [collection.name for collection in collections]
            
            if self.collection_name not in collection_names:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=384,  # all-MiniLM-L6-v2 vector size
                        distance=Distance.COSINE
                    )
                )
                self.logger.info(f"Created Qdrant collection: {self.collection_name}")
                
        except Exception as e:
            self.logger.error(f"Failed to initialize Qdrant collection: {str(e)}")
            raise ServiceError(f"Vector store initialization failed: {str(e)}")
    
    async def search_similar(self, query: str, domain: str, limit: int = 5, 
                           score_threshold: float = 0.7) -> List[Dict[str, Any]]:
        """Search for similar documents"""
        try:
            query_vector = self.encoder.encode(query).tolist()
            
            search_result = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_vector,
                query_filter=Filter(
                    must=[
                        {"key": "domain", "match": {"value": domain}}
                    ]
                ),
                score_threshold=score_threshold,
                limit=limit
            )
            
            results = []
            for result in search_result:
                if result.score >= score_threshold:
                    results.append({
                        "id": result.id,
                        "content": result.payload.get("content", ""),
                        "source": result.payload.get("source", ""),
                        "domain": result.payload.get("domain", ""),
                        "score": result.score,
                        "metadata": result.payload.get("metadata", {})
                    })
            
            self.logger.info(f"Vector search found {len(results)} results for domain {domain}")
            return results
            
        except Exception as e:
            self.logger.error(f"Vector search failed: {str(e)}")
            raise ServiceError(f"Vector search failed: {str(e)}")
    
    async def add_documents(self, documents: List[Dict[str, Any]]) -> bool:
        """Add documents to vector store"""
        try:
            points = []
            for doc in documents:
                if "content" not in doc:
                    continue
                    
                vector = self.encoder.encode(doc["content"]).tolist()
                point = PointStruct(
                    id=doc.get("id", hash(doc["content"])),
                    vector=vector,
                    payload={
                        "content": doc["content"],
                        "domain": doc.get("domain", "general"),
                        "source": doc.get("source", "unknown"),
                        "metadata": doc.get("metadata", {})
                    }
                )
                points.append(point)
            
            if points:
                self.client.upsert(
                    collection_name=self.collection_name,
                    points=points
                )
                self.logger.info(f"Added {len(points)} documents to vector store")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Document addition failed: {str(e)}")
            raise ServiceError(f"Document addition failed: {str(e)}")
    
    async def delete_documents(self, document_ids: List[str]) -> bool:
        """Delete documents from vector store"""
        try:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=document_ids
            )
            self.logger.info(f"Deleted {len(document_ids)} documents from vector store")
            return True
            
        except Exception as e:
            self.logger.error(f"Document deletion failed: {str(e)}")
            raise ServiceError(f"Document deletion failed: {str(e)}")
    
    async def get_collection_info(self) -> Dict[str, Any]:
        """Get information about the vector collection"""
        try:
            collection_info = self.client.get_collection(self.collection_name)
            
            # Get approximate count
            count_result = self.client.count(
                collection_name=self.collection_name,
                exact=False
            )
            
            return {
                "collection_name": self.collection_name,
                "tenant_id": self.tenant_id,
                "vectors_count": count_result.count,
                "status": collection_info.status,
                "vectors_config": {
                    "size": collection_info.config.params.vectors.size,
                    "distance": str(collection_info.config.params.vectors.distance)
                }
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get collection info: {str(e)}")
            raise ServiceError(f"Collection info retrieval failed: {str(e)}")
    
    async def health_check(self) -> str:
        """Check vector store health"""
        try:
            self.client.get_collections()
            return "healthy"
        except Exception as e:
            self.logger.error(f"Vector store health check failed: {str(e)}")
            return "unhealthy"