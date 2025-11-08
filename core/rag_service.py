import logging
from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, PointStruct, VectorParams, Distance
from sentence_transformers import SentenceTransformer
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class RAGService:
    """Retrieval-Augmented Generation Service"""
    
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
            raise ServiceError(f"RAG service initialization failed: {str(e)}")
    
    async def retrieve_relevant_context(self, query: str, domain: str, limit: int = 3) -> List[Dict[str, Any]]:
        """Retrieve relevant context for a query"""
        try:
            # Encode query
            query_vector = self.encoder.encode(query).tolist()
            
            # Search with domain filter
            search_result = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_vector,
                query_filter=Filter(
                    must=[
                        {"key": "domain", "match": {"value": domain}}
                    ]
                ),
                limit=limit
            )
            
            contexts = []
            for result in search_result:
                contexts.append({
                    "content": result.payload.get("content", ""),
                    "source": result.payload.get("source", ""),
                    "score": result.score,
                    "metadata": result.payload.get("metadata", {})
                })
            
            self.logger.info(f"Retrieved {len(contexts)} context documents for domain {domain}")
            return contexts
            
        except Exception as e:
            self.logger.error(f"Context retrieval failed: {str(e)}")
            raise ServiceError(f"Context retrieval failed: {str(e)}")
    
    async def add_documents(self, documents: List[Dict[str, Any]]):
        """Add documents to the vector store"""
        try:
            points = []
            for doc in documents:
                vector = self.encoder.encode(doc["content"]).tolist()
                point = PointStruct(
                    id=doc["id"],
                    vector=vector,
                    payload={
                        "content": doc["content"],
                        "domain": doc.get("domain", "general"),
                        "source": doc.get("source", "unknown"),
                        "metadata": doc.get("metadata", {})
                    }
                )
                points.append(point)
            
            self.client.upsert(
                collection_name=self.collection_name,
                points=points
            )
            
            self.logger.info(f"Added {len(documents)} documents to vector store")
            
        except Exception as e:
            self.logger.error(f"Document addition failed: {str(e)}")
            raise ServiceError(f"Document addition failed: {str(e)}")
    
    async def search_similar(self, query: str, domain: str, score_threshold: float = 0.7) -> List[Dict[str, Any]]:
        """Search for similar documents with score threshold"""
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
                limit=5
            )
            
            results = []
            for result in search_result:
                if result.score >= score_threshold:
                    results.append({
                        "content": result.payload.get("content", ""),
                        "source": result.payload.get("source", ""),
                        "score": result.score,
                        "metadata": result.payload.get("metadata", {})
                    })
            
            return results
            
        except Exception as e:
            self.logger.error(f"Similarity search failed: {str(e)}")
            raise ServiceError(f"Similarity search failed: {str(e)}")