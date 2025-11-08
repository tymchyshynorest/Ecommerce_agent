import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
import json


class TestServicesUnit:
    """Unit tests for core services"""
    
    @pytest.fixture
    def mock_tenant_id(self):
        return "test_tenant_123"
    
    @pytest.mark.asyncio
    async def test_stt_service_operation(self, mock_tenant_id):
        """Test speech-to-text service functionality"""
        from core.stt_service import STTService
        
        with patch('openai.AsyncOpenAI') as mock_openai:
            # Mock OpenAI client
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            
            # Mock transcription response
            mock_client.audio.transcriptions.create.return_value = "This is a test transcription"
            
            service = STTService(mock_tenant_id)
            audio_data = b"fake_audio_data"
            
            transcription = await service.transcribe_audio(audio_data)
            
            assert transcription == "This is a test transcription"
            mock_client.audio.transcriptions.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_tts_service_operation(self, mock_tenant_id):
        """Test text-to-speech service functionality"""
        from core.tts_service import TTSService
        
        with patch('openai.AsyncOpenAI') as mock_openai:
            # Mock OpenAI client
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            
            # Mock audio response
            mock_audio_response = AsyncMock()
            mock_audio_response.read.return_value = b"fake_audio_data"
            mock_client.audio.speech.create.return_value = mock_audio_response
            
            service = TTSService(mock_tenant_id)
            text = "This is a test message"
            
            audio_data = await service.synthesize_speech(text)
            
            assert audio_data == b"fake_audio_data"
            mock_client.audio.speech.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_nlp_service_intent_processing(self, mock_tenant_id):
        """Test NLP service intent processing"""
        from core.nlp_service import NLPService
        
        with patch('openai.AsyncOpenAI') as mock_openai, \
             patch('business.config.loader.ConfigLoader.get_domain_config') as mock_domain_config:
            
            # Mock OpenAI client
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            
            # Mock domain configuration
            mock_domain_config.return_value = {
                "system_prompt": "You are a real estate assistant.",
                "supported_intents": ["property_search", "property_details"]
            }
            
            # Mock chat completion response
            mock_response = MagicMock()
            mock_response.choices[0].message.content = "I'll help you find properties."
            mock_response.choices[0].message.tool_calls = None
            mock_client.chat.completions.create.return_value = mock_response
            
            service = NLPService(mock_tenant_id)
            text = "Find properties in London"
            domain = "real_estate"
            
            result = await service.process_intent(text, domain)
            
            assert "response" in result
            assert "intent" in result
            assert "entities" in result
            
            mock_client.chat.completions.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_rag_service_context_retrieval(self, mock_tenant_id):
        """Test RAG service context retrieval"""
        from core.rag_service import RAGService
        
        with patch('qdrant_client.QdrantClient') as mock_qdrant, \
             patch('sentence_transformers.SentenceTransformer') as mock_encoder:
            
            # Mock Qdrant client
            mock_client = MagicMock()
            mock_qdrant.return_value = mock_client
            
            # Mock encoder
            mock_encoder_instance = MagicMock()
            mock_encoder.return_value = mock_encoder_instance
            mock_encoder_instance.encode.return_value = [0.1, 0.2, 0.3]  # Mock vector
            
            # Mock search results
            mock_search_result = MagicMock()
            mock_search_result.score = 0.8
            mock_search_result.payload = {
                "content": "Property information",
                "source": "property_db",
                "domain": "real_estate"
            }
            mock_client.search.return_value = [mock_search_result]
            
            service = RAGService(mock_tenant_id)
            query = "2-bedroom flats in London"
            domain = "real_estate"
            
            contexts = await service.retrieve_relevant_context(query, domain)
            
            assert len(contexts) == 1
            assert contexts[0]["content"] == "Property information"
            assert contexts[0]["score"] == 0.8
            
            mock_client.search.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_moderation_service_content_check(self, mock_tenant_id):
        """Test moderation service content checking"""
        from core.moderation_service import ModerationService
        
        with patch('openai.AsyncOpenAI') as mock_openai:
            # Mock OpenAI client
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            
            # Mock moderation response
            mock_moderation_result = MagicMock()
            mock_moderation_result.flagged = False
            mock_moderation_result.categories = MagicMock()
            mock_moderation_result.category_scores = MagicMock()
            mock_client.moderations.create.return_value = MagicMock(results=[mock_moderation_result])
            
            service = ModerationService(mock_tenant_id)
            text = "This is a safe message"
            
            result = await service.check_content(text)
            
            assert result.is_approved is True
            assert len(result.flags) == 0
            mock_client.moderations.create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_service_error_handling(self, mock_tenant_id):
        """Test service error handling and fallbacks"""
        from core.stt_service import STTService
        from utils.error_handler import ServiceError
        
        service = STTService(mock_tenant_id)
        
        # Test service failure with fallback
        with patch('openai.AsyncOpenAI') as mock_openai:
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            mock_client.audio.transcriptions.create.side_effect = Exception("API failure")
            
            # Should raise ServiceError
            with pytest.raises(ServiceError):
                await service.transcribe_audio(b"fake_audio")
    
    @pytest.mark.asyncio
    async def test_service_configuration_loading(self, mock_tenant_id):
        """Test service configuration loading"""
        from core.nlp_service import NLPService
        
        with patch('business.config.loader.ConfigLoader.get_domain_config') as mock_domain_config:
            # Mock domain configuration
            mock_domain_config.return_value = {
                "system_prompt": "Custom system prompt",
                "supported_intents": ["search", "details"],
                "response_templates": {
                    "search": "I'll help you search for properties."
                }
            }
            
            service = NLPService(mock_tenant_id)
            
            # The service should use the configured system prompt
            # This is tested indirectly through the process_intent method
            assert service.tenant_id == mock_tenant_id
    
    @pytest.mark.asyncio
    async def test_service_resource_management(self, mock_tenant_id):
        """Test service resource cleanup"""
        from core.stt_service import STTService
        
        service = STTService(mock_tenant_id)
        
        # Mock client creation
        with patch('openai.AsyncOpenAI') as mock_openai:
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            
            # Use service
            await service.transcribe_audio(b"test_audio")
            
            # Test cleanup
            await service.close()
            
            # Verify client was closed if applicable
            # (OpenAI client doesn't have close in this context, but other clients might)
    
    @pytest.mark.asyncio
    async def test_service_performance(self, mock_tenant_id):
        """Test service performance characteristics"""
        from core.nlp_service import NLPService
        import time
        
        with patch('openai.AsyncOpenAI') as mock_openai, \
             patch('business.config.loader.ConfigLoader.get_domain_config') as mock_domain_config:
            
            mock_client = AsyncMock()
            mock_openai.return_value = mock_client
            
            mock_domain_config.return_value = {
                "system_prompt": "Test prompt",
                "supported_intents": ["test_intent"]
            }
            
            # Mock fast response
            mock_response = MagicMock()
            mock_response.choices[0].message.content = "Quick response"
            mock_response.choices[0].message.tool_calls = None
            mock_client.chat.completions.create.return_value = mock_response
            
            service = NLPService(mock_tenant_id)
            start_time = time.time()
            
            await service.process_intent("Test message", "real_estate")
            
            execution_time = time.time() - start_time
            # Should complete quickly (adjust threshold as needed)
            assert execution_time < 2.0