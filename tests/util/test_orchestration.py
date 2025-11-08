import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime


class TestOrchestrationUnit:
    """Unit tests for orchestration layer components"""
    
    @pytest.fixture
    def mock_tenant_id(self):
        return "test_tenant_123"
    
    @pytest.fixture
    def mock_session_id(self):
        return "test_session_456"
    
    @pytest.mark.asyncio
    async def test_intent_router_initialization(self, mock_tenant_id):
        """Test intent router initialization and configuration loading"""
        from orchestration.intent_router import IntentRouter
        
        with patch('business.config.loader.ConfigLoader.get_domain_config') as mock_domain_config:
            # Mock domain configuration
            mock_domain_config.return_value = {
                "intent_patterns": {
                    "property_search": ["find", "search", "looking for"],
                    "property_details": ["details", "information about"]
                },
                "supported_intents": ["property_search", "property_details", "general_query"]
            }
            
            router = IntentRouter(mock_tenant_id)
            intent_patterns = await router._get_domain_intent_patterns("real_estate")
            
            assert "property_search" in intent_patterns
            assert "property_details" in intent_patterns
            mock_domain_config.assert_called_once_with("real_estate")
    
    @pytest.mark.asyncio
    async def test_intent_routing_logic(self, mock_tenant_id):
        """Test intent routing with various input patterns"""
        from orchestration.intent_router import IntentRouter
        
        router = IntentRouter(mock_tenant_id)
        
        # Mock domain configuration
        with patch.object(router, '_get_domain_intent_patterns') as mock_patterns, \
             patch.object(router, '_get_domain_intents') as mock_intents:
            
            mock_patterns.return_value = {
                "property_search": ["find", "search", "looking for", "properties"],
                "property_details": ["details", "information", "tell me about"],
                "schedule_viewing": ["viewing", "schedule", "visit"]
            }
            mock_intents.return_value = ["property_search", "property_details", "schedule_viewing", "general_query"]
            
            # Test property search intent
            result = await router.route_intent(
                "I want to find a 2-bedroom flat in London",
                "real_estate",
                {}
            )
            
            assert result.intent == "property_search"
            assert result.confidence > 0.5
            assert "location" in result.entities
            
            # Test property details intent
            result = await router.route_intent(
                "Can you show me details about property RM001?",
                "real_estate", 
                {}
            )
            
            assert result.intent == "property_details"
            assert "property_id" in result.entities
    
    @pytest.mark.asyncio
    async def test_tool_registry_operation(self, mock_tenant_id):
        """Test tool registry tool registration and execution"""
        from orchestration.tool_registry import ToolRegistry
        
        with patch('business.config.loader.ConfigLoader.get_tools_config') as mock_tools_config, \
             patch('data.stores.postgres_store.PostgresStore.get_instance') as mock_postgres:
            
            # Mock tools configuration
            mock_tools_config.return_value = {
                "tools": [
                    {
                        "tool_name": "search_properties",
                        "description": "Search for properties",
                        "parameters": {
                            "location": {"type": "string", "required": True},
                            "bedrooms": {"type": "integer", "required": False}
                        },
                        "domain_support": ["real_estate"]
                    }
                ]
            }
            
            # Mock database
            mock_session = AsyncMock()
            mock_postgres.return_value.get_session.return_value.__aenter__.return_value = mock_session
            
            registry = ToolRegistry(mock_tenant_id)
            await registry.initialize()
            
            # Test tool execution
            tool_result = await registry.execute_tool(
                "search_properties",
                '{"location": "London", "bedrooms": 2}',
                "real_estate"
            )
            
            assert "success" in tool_result
            assert "result" in tool_result
    
    @pytest.mark.asyncio
    async def test_pipeline_orchestrator_flow(self, mock_tenant_id, mock_session_id):
        """Test pipeline orchestrator execution flow"""
        from orchestration.pipeline_orchestrator import PipelineOrchestrator
        
        with patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('core.moderation_service.ModerationService.check_content') as mock_moderation, \
             patch('core.nlp_service.NLPService.process_intent') as mock_nlp, \
             patch('core.rag_service.RAGService.retrieve_relevant_context') as mock_rag, \
             patch('core.tts_service.TTSService.synthesize_speech') as mock_tts:
            
            # Mock session
            mock_get_session.return_value = type('Session', (), {
                "session_id": mock_session_id,
                "tenant_id": mock_tenant_id,
                "domain": "real_estate"
            })()
            
            # Mock service responses
            mock_moderation.return_value = type('ModerationResult', (), {
                "is_approved": True,
                "flags": [],
                "confidence": 0.9
            })()
            
            mock_nlp.return_value = {
                "intent": "property_search",
                "entities": {"location": "London", "bedrooms": 2},
                "confidence": 0.85,
                "tool_calls": [],
                "response": "I'll help you find properties in London."
            }
            
            mock_rag.return_value = []
            mock_tts.return_value = b"audio_data"
            
            orchestrator = PipelineOrchestrator(mock_tenant_id, mock_session_id)
            response = await orchestrator.process_input("Find 2-bedroom flats in London")
            
            assert response.text is not None
            assert response.should_continue is True
            
            # Verify service calls
            mock_moderation.assert_called_once()
            mock_nlp.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_workflow_engine_execution(self, mock_tenant_id):
        """Test workflow engine step execution and state management"""
        from orchestration.workflow_engine import WorkflowEngine
        
        engine = WorkflowEngine(mock_tenant_id)
        
        # Mock workflow configuration
        with patch.object(engine, '_load_workflow_configurations') as mock_load, \
             patch.object(engine, '_get_tenant_domains') as mock_domains:
            
            mock_load.return_value = None
            mock_domains.return_value = ["real_estate"]
            
            await engine.initialize()
            
            # Test workflow execution
            test_workflow = {
                "name": "Test Property Search",
                "steps": [
                    {
                        "name": "validate_input",
                        "action": "validate_data",
                        "parameters": {
                            "data": {"location": "London"},
                            "rules": {"location": {"required": True}}
                        }
                    },
                    {
                        "name": "execute_search",
                        "action": "execute_tool", 
                        "parameters": {
                            "tool_name": "search_properties",
                            "parameters": {"location": "London"}
                        }
                    }
                ]
            }
            
            # Mock the workflows dictionary directly
            engine._workflows["test_workflow"] = test_workflow
            
            with patch('orchestration.tool_registry.ToolRegistry.execute_tool') as mock_tool:
                mock_tool.return_value = {"success": True, "result": []}
                
                result = await engine.execute_workflow(
                    "test_workflow",
                    "test_session_123",
                    {"domain": "real_estate"}
                )
                
                assert result.status.value == "completed"
                assert len(result.steps_completed) == 2
                mock_tool.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_error_handling_in_orchestration(self, mock_tenant_id):
        """Test error handling in orchestration components"""
        from orchestration.intent_router import IntentRouter
        from utils.error_handler import ServiceError
        
        router = IntentRouter(mock_tenant_id)
        
        # Test fallback when domain config fails
        with patch('business.config.loader.ConfigLoader.get_domain_config') as mock_domain_config:
            mock_domain_config.side_effect = Exception("Config loading failed")
            
            result = await router.route_intent(
                "Find properties in London",
                "real_estate",
                {}
            )
            
            # Should return fallback intent
            assert result.intent == "general_query"
            assert result.confidence == 0.5
    
    @pytest.mark.asyncio
    async def test_performance_metrics_tracking(self, mock_tenant_id, mock_session_id):
        """Test performance metrics in orchestration layer"""
        from orchestration.pipeline_orchestrator import PipelineOrchestrator
        import time
        
        with patch('business.managers.session_manager.SessionManager.get_session') as mock_get_session, \
             patch('core.moderation_service.ModerationService.check_content') as mock_moderation, \
             patch('core.nlp_service.NLPService.process_intent') as mock_nlp, \
             patch('business.managers.analytics_manager.AnalyticsManager.track_conversation_turn') as mock_analytics:
            
            mock_get_session.return_value = type('Session', (), {
                "session_id": mock_session_id,
                "tenant_id": mock_tenant_id,
                "domain": "real_estate"
            })()
            
            mock_moderation.return_value = type('ModerationResult', (), {"is_approved": True})()
            mock_nlp.return_value = {
                "intent": "general_query",
                "entities": {},
                "response": "Test response"
            }
            
            orchestrator = PipelineOrchestrator(mock_tenant_id, mock_session_id)
            start_time = time.time()
            
            await orchestrator.process_input("Test message")
            
            # Verify analytics tracking was called
            mock_analytics.assert_called_once()
            
            # Performance check - should complete within reasonable time
            execution_time = time.time() - start_time
            assert execution_time < 5.0  # Should complete within 5 seconds