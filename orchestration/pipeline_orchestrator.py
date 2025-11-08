import logging
from typing import Dict, Any
from dataclasses import dataclass
from business.config.loader import ConfigLoader
from core.stt_service import STTService
from core.tts_service import TTSService
from core.nlp_service import NLPService
from core.rag_service import RAGService
from core.moderation_service import ModerationService
from orchestration.intent_router import IntentRouter
from orchestration.tool_registry import ToolRegistry
from business.managers.session_manager import SessionManager
from utils.error_handler import PipelineError


@dataclass
class PipelineResponse:
    text: str
    audio_data: bytes = None
    should_continue: bool = True
    metadata: Dict[str, Any] = None


class PipelineOrchestrator:
    """Main pipeline orchestrator for voice processing with configurable flow"""
    
    def __init__(self, tenant_id: str, session_id: str):
        self.tenant_id = tenant_id
        self.session_id = session_id
        self.logger = logging.getLogger(__name__)
        
        # Initialize services
        self.stt_service = STTService(tenant_id)
        self.tts_service = TTSService(tenant_id)
        self.nlp_service = NLPService(tenant_id)
        self.rag_service = RAGService(tenant_id)
        self.moderation_service = ModerationService(tenant_id)
        self.intent_router = IntentRouter(tenant_id)
        self.tool_registry = ToolRegistry(tenant_id)
        self.session_manager = SessionManager()
        
        # Load pipeline configuration
        self._pipeline_config = None
    
    async def _get_pipeline_config(self) -> Dict[str, Any]:
        """Get pipeline configuration"""
        if self._pipeline_config is None:
            try:
                # Try to get pipeline config from domain configuration
                session = await self.session_manager.get_session(self.session_id)
                domain_config = await ConfigLoader.get_domain_config(session.domain)
                self._pipeline_config = domain_config.get("pipeline_config", {})
            except Exception as e:
                self.logger.warning(f"Failed to load pipeline config, using defaults: {str(e)}")
                self._pipeline_config = self._get_default_pipeline_config()
        
        return self._pipeline_config
    
    def _get_default_pipeline_config(self) -> Dict[str, Any]:
        """Get default pipeline configuration"""
        return {
            "steps": [
                "moderation_check",
                "nlp_processing", 
                "rag_enhancement",
                "tool_execution",
                "response_generation",
                "tts_synthesis"
            ],
            "moderation_required": True,
            "rag_threshold": 0.7,
            "max_tool_execution_time": 30,
            "fallback_strategy": "basic_response"
        }
    
    async def process_voice_input(self, audio_data: bytes) -> PipelineResponse:
        """Process voice input through configurable pipeline"""
        try:
            pipeline_config = await self._get_pipeline_config()
            
            # Step 1: Speech to Text
            text_input = await self.stt_service.transcribe_audio(audio_data)
            self.logger.info(f"Transcribed text: {text_input}")
            
            # Step 2: Process through text pipeline
            return await self.process_input(text_input)
            
        except Exception as e:
            self.logger.error(f"Voice processing pipeline failed: {str(e)}")
            raise PipelineError(f"Voice processing failed: {str(e)}")
    
    async def process_input(self, text_input: str) -> PipelineResponse:
        """Process text input through configurable pipeline"""
        try:
            pipeline_config = await self._get_pipeline_config()
            steps = pipeline_config.get("steps", [])
            
            context = {
                "input_text": text_input,
                "pipeline_results": {},
                "metadata": {}
            }
            
            # Execute pipeline steps
            for step in steps:
                step_method = getattr(self, f"_execute_{step}", None)
                if step_method:
                    await step_method(context)
                else:
                    self.logger.warning(f"Unknown pipeline step: {step}")
            
            # Generate final response
            final_response = await self._generate_final_response(context)
            
            # Update session
            await self._update_session_context(context, final_response)
            
            return PipelineResponse(
                text=final_response,
                audio_data=context.get("audio_output"),
                should_continue=context.get("should_continue", True),
                metadata=context.get("metadata", {})
            )
            
        except Exception as e:
            self.logger.error(f"Text processing pipeline failed: {str(e)}")
            raise PipelineError(f"Text processing failed: {str(e)}")
    
    async def _execute_moderation_check(self, context: Dict[str, Any]):
        """Execute moderation check step"""
        try:
            pipeline_config = await self._get_pipeline_config()
            if not pipeline_config.get("moderation_required", True):
                context["moderation_result"] = {"is_approved": True}
                return
            
            text_input = context["input_text"]
            moderation_result = await self.moderation_service.check_content(text_input)
            context["moderation_result"] = moderation_result
            
            if not moderation_result.is_approved:
                context["should_continue"] = False
                # Get moderation response from configuration
                response_template = await ConfigLoader.get_response_template(
                    "common", "moderation_rejection"
                )
                context["pipeline_results"]["final_response"] = (
                    response_template or "I'm sorry, I cannot process that request."
                )
                
        except Exception as e:
            self.logger.error(f"Moderation check failed: {str(e)}")
            # Fail open - allow processing to continue
            context["moderation_result"] = {"is_approved": True}
    
    async def _execute_nlp_processing(self, context: Dict[str, Any]):
        """Execute NLP processing step"""
        try:
            if not context.get("should_continue", True):
                return
            
            text_input = context["input_text"]
            session = await self.session_manager.get_session(self.session_id)
            domain = session.domain
            
            # Get NLP processing configuration
            nlp_config = await self._get_nlp_processing_config(domain)
            
            nlp_result = await self.nlp_service.process_intent(
                text_input, 
                domain,
                nlp_config
            )
            context["nlp_result"] = nlp_result
            context["metadata"]["intent"] = nlp_result.get("intent")
            context["metadata"]["entities"] = nlp_result.get("entities", {})
            
        except Exception as e:
            self.logger.error(f"NLP processing failed: {str(e)}")
            # Fallback to basic intent routing
            await self._fallback_nlp_processing(context)
    
    async def _get_nlp_processing_config(self, domain: str) -> Dict[str, Any]:
        """Get NLP processing configuration for domain"""
        try:
            domain_config = await ConfigLoader.get_domain_config(domain)
            return domain_config.get("nlp_processing", {})
        except Exception as e:
            self.logger.warning(f"Failed to get NLP config, using defaults: {str(e)}")
            return {"use_intent_router": True, "confidence_threshold": 0.7}
    
    async def _fallback_nlp_processing(self, context: Dict[str, Any]):
        """Fallback NLP processing when main service fails"""
        try:
            text_input = context["input_text"]
            session = await self.session_manager.get_session(self.session_id)
            domain = session.domain
            
            # Use intent router as fallback
            session_context = await self.session_manager.get_session_context(self.session_id)
            intent_result = await self.intent_router.route_intent(
                text_input, domain, session_context
            )
            
            context["nlp_result"] = {
                "intent": intent_result.intent,
                "entities": intent_result.entities,
                "confidence": intent_result.confidence,
                "response": ""  # Will be generated later
            }
            
        except Exception as e:
            self.logger.error(f"Fallback NLP processing also failed: {str(e)}")
            context["nlp_result"] = {
                "intent": "general_query",
                "entities": {},
                "confidence": 0.5,
                "response": ""
            }
    
    async def _execute_rag_enhancement(self, context: Dict[str, Any]):
        """Execute RAG enhancement step"""
        try:
            if not context.get("should_continue", True):
                return
            
            nlp_result = context.get("nlp_result", {})
            pipeline_config = await self._get_pipeline_config()
            
            # Check if RAG enhancement is needed
            if not self._requires_rag_enhancement(nlp_result, pipeline_config):
                return
            
            text_input = context["input_text"]
            session = await self.session_manager.get_session(self.session_id)
            domain = session.domain
            
            rag_threshold = pipeline_config.get("rag_threshold", 0.7)
            rag_context = await self.rag_service.retrieve_relevant_context(
                text_input, domain, score_threshold=rag_threshold
            )
            
            context["rag_context"] = rag_context
            context["metadata"]["rag_documents_retrieved"] = len(rag_context)
            
        except Exception as e:
            self.logger.error(f"RAG enhancement failed: {str(e)}")
            context["rag_context"] = []
    
    def _requires_rag_enhancement(self, nlp_result: Dict[str, Any], pipeline_config: Dict[str, Any]) -> bool:
        """Determine if RAG enhancement is needed"""
        intent = nlp_result.get("intent", "")
        rag_intents = pipeline_config.get("rag_intents", [
            "information_query", "search", "research", "property_search"
        ])
        
        return intent in rag_intents
    
    async def _execute_tool_execution(self, context: Dict[str, Any]):
        """Execute tool execution step"""
        try:
            if not context.get("should_continue", True):
                return
            
            nlp_result = context.get("nlp_result", {})
            tool_calls = nlp_result.get("tool_calls", [])
            
            if not tool_calls:
                return
            
            session = await self.session_manager.get_session(self.session_id)
            domain = session.domain
            
            # Execute tools
            tool_results = await self._execute_tools(tool_calls, domain)
            context["tool_results"] = tool_results
            context["metadata"]["tools_executed"] = len(tool_results)
            
        except Exception as e:
            self.logger.error(f"Tool execution failed: {str(e)}")
            context["tool_results"] = []
    
    async def _execute_tools(self, tool_calls: list, domain: str) -> list:
        """Execute tool calls with timeout"""
        import asyncio
        
        results = []
        for tool_call in tool_calls:
            try:
                tool_name = tool_call.function.name
                tool_args = tool_call.function.arguments
                
                pipeline_config = await self._get_pipeline_config()
                timeout = pipeline_config.get("max_tool_execution_time", 30)
                
                # Execute tool with timeout
                result = await asyncio.wait_for(
                    self.tool_registry.execute_tool(tool_name, tool_args, domain),
                    timeout=timeout
                )
                results.append({"tool": tool_name, "result": result})
                
            except asyncio.TimeoutError:
                self.logger.error(f"Tool execution timeout for {tool_name}")
                results.append({"tool": tool_name, "error": "Execution timeout"})
            except Exception as e:
                self.logger.error(f"Tool execution failed for {tool_name}: {str(e)}")
                results.append({"tool": tool_name, "error": str(e)})
        
        return results
    
    async def _execute_response_generation(self, context: Dict[str, Any]):
        """Execute response generation step"""
        try:
            if not context.get("should_continue", True):
                return
            
            # Generate response based on pipeline results
            response = await self._generate_response_from_context(context)
            context["pipeline_results"]["final_response"] = response
            
        except Exception as e:
            self.logger.error(f"Response generation failed: {str(e)}")
            context["pipeline_results"]["final_response"] = await self._get_fallback_response()
    
    async def _execute_tts_synthesis(self, context: Dict[str, Any]):
        """Execute TTS synthesis step"""
        try:
            if not context.get("should_continue", True):
                return
            
            final_response = context["pipeline_results"].get("final_response")
            if not final_response:
                return
            
            # Get TTS configuration
            tts_config = await self._get_tts_config()
            audio_output = await self.tts_service.synthesize_speech(
                final_response,
                voice=tts_config.get("voice", "alloy"),
                speed=tts_config.get("speed", 1.0)
            )
            
            context["audio_output"] = audio_output
            
        except Exception as e:
            self.logger.error(f"TTS synthesis failed: {str(e)}")
            # Continue without audio output
    
    async def _get_tts_config(self) -> Dict[str, Any]:
        """Get TTS configuration"""
        try:
            # Try to get TTS config from tenant settings
            postgres = await PostgresStore.get_instance()
            async with postgres.get_session() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("SELECT features FROM tenants WHERE tenant_id = :tenant_id"),
                    {"tenant_id": self.tenant_id}
                )
                tenant = result.fetchone()
                if tenant and tenant.features:
                    return tenant.features.get("tts", {})
        except Exception as e:
            self.logger.warning(f"Failed to get TTS config: {str(e)}")
        
        return {"voice": "alloy", "speed": 1.0}
    
    async def _generate_final_response(self, context: Dict[str, Any]) -> str:
        """Generate final response from pipeline context"""
        return context["pipeline_results"].get("final_response", await self._get_fallback_response())
    
    async def _generate_response_from_context(self, context: Dict[str, Any]) -> str:
        """Generate response based on pipeline context"""
        nlp_result = context.get("nlp_result", {})
        tool_results = context.get("tool_results", [])
        rag_context = context.get("rag_context", [])
        
        # Use NLP response if available
        if nlp_result.get("response"):
            base_response = nlp_result["response"]
        else:
            base_response = await self._get_base_response(nlp_result.get("intent", "general_query"))
        
        # Enhance response with tool results and RAG context
        enhanced_response = await self._enhance_response(
            base_response, tool_results, rag_context, nlp_result
        )
        
        return enhanced_response
    
    async def _get_base_response(self, intent: str) -> str:
        """Get base response for intent"""
        try:
            session = await self.session_manager.get_session(self.session_id)
            domain = session.domain
            
            response_template = await ConfigLoader.get_response_template(domain, intent)
            if response_template:
                return response_template
            
            # Fallback to general response
            return await ConfigLoader.get_response_template("common", "processing")
            
        except Exception as e:
            self.logger.error(f"Failed to get base response: {str(e)}")
            return "I'll help you with that."
    
    async def _enhance_response(self, base_response: str, tool_results: list, 
                              rag_context: list, nlp_result: Dict[str, Any]) -> str:
        """Enhance response with additional context"""
        # This would be implemented based on your specific enhancement logic
        # For now, return the base response
        return base_response
    
    async def _get_fallback_response(self) -> str:
        """Get fallback response"""
        try:
            return await ConfigLoader.get_response_template("common", "error")
        except Exception as e:
            self.logger.error(f"Failed to get fallback response: {str(e)}")
            return "I apologize, but I'm having trouble processing your request right now. Please try again."
    
    async def _update_session_context(self, context: Dict[str, Any], final_response: str):
        """Update session with conversation context"""
        try:
            await self.session_manager.update_session_conversation(
                self.session_id,
                context["input_text"],
                final_response,
                user_intent=context.get("metadata", {}).get("intent"),
                system_intent=context.get("nlp_result", {}).get("intent"),
                tools_used=[result.get("tool") for result in context.get("tool_results", [])]
            )
            
            # Update extracted data if available
            entities = context.get("metadata", {}).get("entities", {})
            if entities:
                await self.session_manager.update_session_data(
                    self.session_id,
                    extracted_data=entities
                )
                
        except Exception as e:
            self.logger.error(f"Failed to update session context: {str(e)}")
    
    async def close(self):
        """Clean up resources"""
        await self.stt_service.close()
        await self.tts_service.close()