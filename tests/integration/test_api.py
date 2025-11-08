import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
import json


class TestAPIIntegration:
    """Integration tests for API endpoints and data flow"""
    
    @pytest.fixture
    async def api_client(self):
        """Create API test client with integrated components"""
        from api.gateway import app
        
        with patch('data.stores.postgres_store.PostgresStore.get_instance') as mock_postgres, \
             patch('data.stores.redis_store.RedisStore.get_instance') as mock_redis, \
             patch('business.config.loader.ConfigLoader.initialize') as mock_config:
            
            # Setup mock database
            mock_session = AsyncMock()
            mock_postgres.return_value.get_session.return_value.__aenter__.return_value = mock_session
            
            # Setup mock Redis
            mock_redis_instance = AsyncMock()
            mock_redis.return_value = mock_redis_instance
            
            # Mock config initialization
            mock_config.return_value = None
            
            client = TestClient(app)
            yield client
    
    @pytest.mark.asyncio
    async def test_health_endpoint_integration(self, api_client):
        """Test health endpoint with service integrations"""
        with patch('data.stores.postgres_store.PostgresStore.health_check') as mock_pg_health, \
             patch('data.stores.redis_store.RedisStore.health_check') as mock_redis_health, \
             patch('data.stores.qdrant_store.QdrantStore.health_check') as mock_qdrant_health:
            
            # Mock health checks
            mock_pg_health.return_value = "healthy"
            mock_redis_health.return_value = "healthy"
            mock_qdrant_health.return_value = "healthy"
            
            response = api_client.get("/api/v1/health/detailed")
            
            assert response.status_code == 200
            health_data = response.json()
            
            assert health_data["status"] == "healthy"
            assert health_data["checks"]["api"] == "healthy"
            assert health_data["checks"]["postgres"] == "healthy"
            assert health_data["checks"]["redis"] == "healthy"
            assert health_data["checks"]["qdrant"] == "healthy"
    
    @pytest.mark.asyncio
    async def test_conversation_flow_integration(self, api_client):
        """Test complete conversation flow integration"""
        with patch('business.managers.session_manager.SessionManager.create_session') as mock_create_session, \
             patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('orchestration.pipeline_orchestrator.PipelineOrchestrator.process_input') as mock_process, \
             patch('orchestration.pipeline_orchestrator.PipelineOrchestrator.__init__') as mock_init:
            
            # Mock pipeline orchestrator initialization
            mock_init.return_value = None
            
            # Mock session management
            mock_session_obj = type('Session', (), {
                "session_id": "test_session_789",
                "tenant_id": "rightmove_demo", 
                "user_id": "test_user_123",
                "domain": "real_estate",
                "status": "active"
            })()
            mock_create_session.return_value = mock_session_obj
            mock_get_session.return_value = mock_session_obj
            
            # Mock pipeline processing
            mock_process.return_value = type('PipelineResponse', (), {
                "text": "I found several properties matching your criteria.",
                "audio_data": b"mock_audio_data",
                "should_continue": True
            })()
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Looking for 2-bedroom flats in Manchester",
                "domain": "real_estate",
                "user_id": "test_user_123"
            }
            
            response = api_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_data
            )
            
            assert response.status_code == 200
            response_data = response.json()
            
            # Verify response structure
            assert "session_id" in response_data
            assert "response" in response_data
            assert "should_continue" in response_data
            
            # Verify service interactions
            mock_create_session.assert_called_once()
            mock_process.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_authentication_integration(self, api_client):
        """Test API authentication integration"""
        with patch('api.middleware.auth.validate_api_key') as mock_auth:
            
            # Test successful authentication
            mock_auth.return_value = "rightmove_demo"
            
            headers = {"Authorization": "Bearer valid_api_key"}
            response = api_client.get("/api/v1/health", headers=headers)
            
            assert response.status_code == 200
            mock_auth.assert_called_once()
            
            # Test failed authentication
            mock_auth.side_effect = Exception("Invalid API key")
            
            response = api_client.get("/api/v1/health", headers=headers)
            
            assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_rate_limiting_integration(self, api_client):
        """Test rate limiting integration"""
        with patch('api.middleware.rate_limiter.RateLimitingMiddleware.check_rate_limit') as mock_rate_limit:
            
            # Test within rate limit
            mock_rate_limit.return_value = True
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            response = api_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json={"input_text": "Test message", "domain": "real_estate"}
            )
            
            assert response.status_code == 200
            
            # Test exceeded rate limit
            mock_rate_limit.return_value = False
            
            response = api_client.post(
                "/api/v1/conversation/start", 
                headers=headers,
                json={"input_text": "Test message", "domain": "real_estate"}
            )
            
            assert response.status_code == 429
    
    @pytest.mark.asyncio
    async def test_error_handling_integration(self, api_client):
        """Test error handling across service boundaries"""
        with patch('business.managers.session_manager.SessionManager.create_session') as mock_create_session:
            
            # Mock service failure
            mock_create_session.side_effect = Exception("Database connection failed")
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Test message",
                "domain": "real_estate", 
                "user_id": "test_user_123"
            }
            
            response = api_client.post(
                "/api/v1/conversation/start",
                headers=headers, 
                json=request_data
            )
            
            # Should handle error gracefully
            assert response.status_code == 500
            error_data = response.json()
            assert "error" in error_data
    
    @pytest.mark.asyncio
    async def test_admin_endpoints_integration(self, api_client):
        """Test admin API endpoints integration"""
        with patch('api.middleware.auth.validate_api_key') as mock_auth, \
             patch('business.managers.tenant_manager.TenantManager.get_all_active_tenants') as mock_tenants, \
             patch('business.managers.analytics_manager.AnalyticsManager.get_tenant_analytics') as mock_analytics:
            
            # Mock authentication and data
            mock_auth.return_value = "rightmove_demo"
            mock_tenants.return_value = [
                {
                    "tenant_id": "rightmove_demo",
                    "name": "Rightmove Demo",
                    "primary_domain": "real_estate",
                    "is_active": True
                }
            ]
            mock_analytics.return_value = type('Analytics', (), {
                "total_sessions": 150,
                "active_sessions": 25,
                "average_session_duration": 120.5,
                "popular_domains": {"real_estate": 150},
                "tool_usage": {"search_properties": 100},
                "error_rate": 0.02
            })()
            
            headers = {"Authorization": "Bearer admin_key"}
            
            # Test tenants endpoint
            response = api_client.get("/api/v1/admin/tenants", headers=headers)
            assert response.status_code == 200
            tenants_data = response.json()
            assert len(tenants_data) == 1
            assert tenants_data[0]["tenant_id"] == "rightmove_demo"
            
            # Test analytics endpoint
            response = api_client.get("/api/v1/admin/sessions/stats", headers=headers)
            assert response.status_code == 200
            analytics_data = response.json()
            assert "total_sessions" in analytics_data
            assert "active_sessions" in analytics_data
    
    @pytest.mark.asyncio
    async def test_voice_processing_integration(self, api_client):
        """Test voice input processing integration"""
        with patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('orchestration.pipeline_orchestrator.PipelineOrchestrator.process_voice_input') as mock_voice_process:
            
            # Mock session and voice processing
            mock_get_session.return_value = type('Session', (), {
                "session_id": "voice_session_123",
                "tenant_id": "rightmove_demo",
                "domain": "real_estate"
            })()
            
            mock_voice_process.return_value = type('PipelineResponse', (), {
                "text": "I understood your voice message about property search.",
                "audio_data": b"response_audio_data", 
                "should_continue": True
            })()
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "audio_data": "mock_audio_data_base64",  # In real test, this would be actual audio data
                "session_id": "voice_session_123"
            }
            
            response = api_client.post(
                "/api/v1/conversation/voice-input",
                headers=headers,
                json=request_data
            )
            
            assert response.status_code == 200
            response_data = response.json()
            
            assert "response" in response_data
            assert "audio_output" in response_data
            mock_voice_process.assert_called_once()