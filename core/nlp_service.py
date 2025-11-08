import logging
from typing import Dict, Any, List
from openai import AsyncOpenAI
from utils.error_handler import ServiceError
from business.config.loader import ConfigLoader


class NLPService:
    """Natural Language Processing Service"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self.client = AsyncOpenAI()  # Assumes API key is in environment
    
    async def process_intent(self, text: str, domain: str) -> Dict[str, Any]:
        """Process user input to detect intent and entities"""
        try:
            domain_config = await ConfigLoader.get_domain_config(domain)
            system_prompt = domain_config.get("system_prompt", "You are a helpful assistant.")
            
            response = await self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text}
                ],
                tools=await self._get_available_tools(domain),
                tool_choice="auto"
            )
            
            message = response.choices[0].message
            return {
                "intent": self._extract_intent(message),
                "entities": self._extract_entities(message),
                "tool_calls": message.tool_calls or [],
                "response": message.content
            }
            
        except Exception as e:
            self.logger.error(f"NLP processing failed: {str(e)}")
            raise ServiceError(f"Natural language processing failed: {str(e)}")
    
    async def _get_available_tools(self, domain: str) -> List[Dict]:
        """Get available tools for the domain"""
        tools_config = await ConfigLoader.get_tools_config(domain)
        return tools_config.get("tools", [])
    
    def _extract_intent(self, message) -> str:
        """Extract intent from NLP response"""
        # Implement intent extraction logic
        return "general_query"
    
    def _extract_entities(self, message) -> Dict[str, Any]:
        """Extract entities from NLP response"""
        # Implement entity extraction logic
        return {}