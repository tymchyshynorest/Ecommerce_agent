import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
import json
from datetime import datetime, timedelta


class TestRealEstateE2E:
    """End-to-end tests for real estate domain functionality"""
    
    @pytest.fixture
    async def test_client(self):
        """Create test client with mocked dependencies"""
        from api.gateway import app
        from data.stores.postgres_store import PostgresStore
        from data.stores.redis_store import RedisStore
        
        # Mock database connections
        with patch.object(PostgresStore, 'get_instance') as mock_postgres, \
             patch.object(RedisStore, 'get_instance') as mock_redis:
            
            # Setup mock database session
            mock_session = AsyncMock()
            mock_postgres.return_value.get_session.return_value.__aenter__.return_value = mock_session
            
            # Setup mock Redis
            mock_redis_instance = AsyncMock()
            mock_redis.return_value = mock_redis_instance
            
            client = TestClient(app)
            yield client
    
    @pytest.fixture
    def sample_property_data(self):
        """Sample property data for testing"""
        return {
            "property_id": "RM001",
            "address": "25 Park Lane, London",
            "postcode": "W1K 7AA",
            "price": 2500000,
            "property_type": "Flat",
            "bedrooms": 2,
            "bathrooms": 2,
            "description": "Stunning two-bedroom apartment in Mayfair"
        }
    
    @pytest.fixture
    def sample_session_data(self):
        """Sample session data for testing"""
        return {
            "session_id": "test_session_123",
            "tenant_id": "rightmove_demo",
            "user_id": "test_user_456",
            "domain": "real_estate",
            "status": "active"
        }
    
    @pytest.mark.asyncio
    async def test_property_search_workflow(self, test_client, sample_property_data, sample_session_data):
        """Test complete property search workflow"""
        # Mock database responses
        mock_session = AsyncMock()
        
        # Mock session creation
        with patch('business.managers.session_manager.SessionManager.create_session') as mock_create_session, \
             patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('orchestration.pipeline_orchestrator.PipelineOrchestrator.process_input') as mock_process:
            
            # Setup session manager mocks
            mock_create_session.return_value = type('Session', (), sample_session_data)()
            mock_get_session.return_value = type('Session', (), sample_session_data)()
            
            # Mock pipeline processing
            mock_process.return_value = type('PipelineResponse', (), {
                "text": "I found 3 properties matching your criteria in London.",
                "audio_data": b"mock_audio",
                "should_continue": True
            })()
            
            # Execute property search request
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Find 2-bedroom flats in London under £1 million",
                "domain": "real_estate",
                "user_id": "test_user_456"
            }
            
            response = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_data
            )
            
            # Verify response
            assert response.status_code == 200
            response_data = response.json()
            
            assert response_data["session_id"] == "test_session_123"
            assert "properties" in response_data["response"].lower() or "found" in response_data["response"].lower()
            assert response_data["should_continue"] is True
            
            # Verify session was created
            mock_create_session.assert_called_once_with(
                tenant_id="rightmove_demo",
                domain="real_estate",
                user_id="test_user_456"
            )
    
    @pytest.mark.asyncio
    async def test_property_details_retrieval(self, test_client, sample_property_data):
        """Test property details retrieval workflow"""
        with patch('orchestration.tool_registry.ToolRegistry.execute_tool') as mock_tool, \
             patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session:
            
            # Mock tool execution for property details
            mock_tool.return_value = {
                "success": True,
                "result": sample_property_data
            }
            
            # Mock session retrieval
            mock_get_session.return_value = type('Session', (), {
                "session_id": "test_session_123",
                "tenant_id": "rightmove_demo",
                "domain": "real_estate"
            })()
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Show me details for property RM001",
                "session_id": "test_session_123"
            }
            
            response = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_data
            )
            
            assert response.status_code == 200
            response_data = response.json()
            
            # Verify property details are included in response
            assert "RM001" in response_data["response"] or "Park Lane" in response_data["response"]
    
    @pytest.mark.asyncio
    async def test_viewing_scheduling_workflow(self, test_client):
        """Test property viewing scheduling workflow"""
        with patch('orchestration.tool_registry.ToolRegistry.execute_tool') as mock_tool, \
             patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('business.managers.session_manager.SessionManager.update_session_conversation') as mock_update:
            
            # Mock tool execution for scheduling
            mock_tool.return_value = {
                "success": True,
                "result": {
                    "viewing_id": "view_12345",
                    "scheduled_time": "2024-01-15 14:00:00",
                    "confirmation_sent": True
                }
            }
            
            # Mock session
            mock_get_session.return_value = type('Session', (), {
                "session_id": "test_session_123",
                "tenant_id": "rightmove_demo",
                "domain": "real_estate"
            })()
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Schedule a viewing for RM001 next Monday at 2 PM",
                "session_id": "test_session_123"
            }
            
            response = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_data
            )
            
            assert response.status_code == 200
            response_data = response.json()
            
            # Verify scheduling confirmation
            assert "scheduled" in response_data["response"].lower() or "confirmation" in response_data["response"].lower()
            
            # Verify session was updated
            mock_update.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_mortgage_calculation_workflow(self, test_client):
        """Test mortgage calculation workflow"""
        with patch('orchestration.tool_registry.ToolRegistry.execute_tool') as mock_tool, \
             patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session:
            
            # Mock mortgage calculation
            mock_tool.return_value = {
                "success": True,
                "result": {
                    "monthly_payment": 1250.50,
                    "total_interest": 150000,
                    "total_repayment": 400000
                }
            }
            
            mock_get_session.return_value = type('Session', (), {
                "session_id": "test_session_123",
                "tenant_id": "rightmove_demo",
                "domain": "real_estate"
            })()
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Calculate mortgage for £300,000 property with £50,000 deposit",
                "session_id": "test_session_123"
            }
            
            response = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_data
            )
            
            assert response.status_code == 200
            response_data = response.json()
            
            # Verify mortgage calculation result
            assert "payment" in response_data["response"].lower() or "mortgage" in response_data["response"].lower()
    
    @pytest.mark.asyncio
    async def test_error_handling_in_workflow(self, test_client):
        """Test error handling during workflow execution"""
        with patch('orchestration.pipeline_orchestrator.PipelineOrchestrator.process_input') as mock_process, \
             patch('business.managers.session_manager.SessionManager.create_session') as mock_create_session:
            
            # Mock session creation
            mock_create_session.return_value = type('Session', (), {
                "session_id": "test_session_123",
                "tenant_id": "rightmove_demo",
                "user_id": "test_user_456",
                "domain": "real_estate",
                "status": "active"
            })()
            
            # Mock pipeline failure
            mock_process.side_effect = Exception("Pipeline processing failed")
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            request_data = {
                "input_text": "Find properties in London",
                "domain": "real_estate",
                "user_id": "test_user_456"
            }
            
            response = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_data
            )
            
            # Should return error response but not crash
            assert response.status_code == 500
            error_data = response.json()
            assert "error" in error_data
    
    @pytest.mark.asyncio
    async def test_session_persistence_across_requests(self, test_client):
        """Test that session state persists across multiple requests"""
        session_id = None
        
        with patch('business.managers.session_manager.SessionManager.create_session') as mock_create_session, \
             patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('orchestration.pipeline_orchestrator.PipelineOrchestrator.process_input') as mock_process:
            
            # Mock session creation for first request
            def create_session_side_effect(tenant_id, domain, user_id):
                session_obj = type('Session', (), {
                    "session_id": "persistent_session_123",
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "domain": domain,
                    "status": "active"
                })()
                return session_obj
            
            mock_create_session.side_effect = create_session_side_effect
            
            # Mock session retrieval for subsequent requests
            mock_get_session.return_value = type('Session', (), {
                "session_id": "persistent_session_123",
                "tenant_id": "rightmove_demo",
                "domain": "real_estate",
                "status": "active"
            })()
            
            # Mock pipeline processing
            mock_process.return_value = type('PipelineResponse', (), {
                "text": "Processing your request",
                "should_continue": True
            })()
            
            headers = {"Authorization": "Bearer rm_demo_12345"}
            
            # First request - create session
            request_1 = {
                "input_text": "Find flats in London",
                "domain": "real_estate",
                "user_id": "test_user_456"
            }
            
            response_1 = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_1
            )
            
            assert response_1.status_code == 200
            session_id = response_1.json()["session_id"]
            
            # Second request - use existing session
            request_2 = {
                "input_text": "Show me more details",
                "session_id": session_id
            }
            
            response_2 = test_client.post(
                "/api/v1/conversation/start",
                headers=headers,
                json=request_2
            )
            
            assert response_2.status_code == 200
            assert response_2.json()["session_id"] == session_id
            
            # Verify session was retrieved, not created again
            mock_get_session.assert_called_with(session_id)