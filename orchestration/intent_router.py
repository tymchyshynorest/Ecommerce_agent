import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from data.stores.postgres_store import PostgresStore
from business.config.loader import ConfigLoader
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


@dataclass
class IntentResult:
    intent: str
    confidence: float
    entities: Dict[str, Any]
    required_slots: List[str]
    next_step: str


class IntentRouter:
    """Route user intents to appropriate handlers using database-driven patterns"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self._intent_cache: Dict[str, Dict[str, Any]] = {}
    
    async def route_intent(self, text: str, domain: str, session_context: Dict[str, Any]) -> IntentResult:
        """Route user input to appropriate intent using domain-specific patterns"""
        try:
            # Get domain-specific intent patterns
            intent_patterns = await self._get_domain_intent_patterns(domain)
            
            # Analyze text against patterns
            intent_result = await self._analyze_intent(text, domain, intent_patterns, session_context)
            
            self.logger.info(f"Routed intent: {intent_result.intent} (confidence: {intent_result.confidence})")
            return intent_result
            
        except Exception as e:
            self.logger.error(f"Intent routing failed: {str(e)}")
            # Fallback to general query from configuration
            return await self._get_fallback_intent()
    
    async def _get_domain_intent_patterns(self, domain: str) -> Dict[str, Any]:
        """Get intent patterns for domain from configuration"""
        try:
            cache_key = f"{self.tenant_id}_{domain}"
            if cache_key in self._intent_cache:
                return self._intent_cache[cache_key]
            
            # Get domain configuration
            domain_config = await ConfigLoader.get_domain_config(domain)
            intent_patterns = domain_config.get("intent_patterns", {})
            
            # If no patterns in domain config, try business rules
            if not intent_patterns:
                intent_patterns = await self._get_intent_patterns_from_db(domain)
            
            self._intent_cache[cache_key] = intent_patterns
            return intent_patterns
            
        except Exception as e:
            self.logger.error(f"Failed to get intent patterns for {domain}: {str(e)}")
            return {}
    
    async def _get_intent_patterns_from_db(self, domain: str) -> Dict[str, Any]:
        """Get intent patterns from database"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                result = await session.execute(
                    text("""
                        SELECT business_rules->'intent_patterns' as intent_patterns
                        FROM tenants 
                        WHERE tenant_id = :tenant_id
                    """),
                    {"tenant_id": self.tenant_id}
                )
                
                tenant_data = result.fetchone()
                if not tenant_data:
                    return {}
                
                business_rules = tenant_data.intent_patterns or {}
                return business_rules.get(domain, {})
                
        except Exception as e:
            self.logger.error(f"Failed to get intent patterns from DB: {str(e)}")
            return {}
    
    async def _analyze_intent(self, text: str, domain: str, intent_patterns: Dict[str, Any], 
                            context: Dict[str, Any]) -> IntentResult:
        """Analyze text to determine intent using configurable patterns"""
        text_lower = text.lower()
        
        # Get domain-specific intents and their patterns
        domain_intents = await self._get_domain_intents(domain)
        
        # Score each intent based on pattern matching
        intent_scores = await self._score_intents(text_lower, domain_intents, intent_patterns)
        
        # Get the highest scoring intent
        if intent_scores:
            best_intent = max(intent_scores, key=lambda x: x["score"])
            if best_intent["score"] > 0.3:  # Minimum confidence threshold
                entities = await self._extract_entities(text, domain, best_intent["name"], context)
                required_slots = await self._get_required_slots(domain, best_intent["name"], entities)
                next_step = await self._get_next_step(domain, best_intent["name"])
                
                return IntentResult(
                    intent=best_intent["name"],
                    confidence=best_intent["score"],
                    entities=entities,
                    required_slots=required_slots,
                    next_step=next_step
                )
        
        # Fallback to general query
        return await self._get_fallback_intent()
    
    async def _get_domain_intents(self, domain: str) -> List[str]:
        """Get supported intents for domain"""
        try:
            domain_config = await ConfigLoader.get_domain_config(domain)
            return domain_config.get("supported_intents", [])
        except Exception as e:
            self.logger.error(f"Failed to get domain intents: {str(e)}")
            return ["general_query"]
    
    async def _score_intents(self, text_lower: str, domain_intents: List[str], 
                           intent_patterns: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Score intents based on pattern matching"""
        scores = []
        
        for intent in domain_intents:
            patterns = intent_patterns.get(intent, [])
            score = self._calculate_intent_score(text_lower, patterns)
            
            if score > 0:
                scores.append({
                    "name": intent,
                    "score": score,
                    "patterns_matched": len([p for p in patterns if p in text_lower])
                })
        
        return scores
    
    def _calculate_intent_score(self, text: str, patterns: List[str]) -> float:
        """Calculate intent score based on pattern matches"""
        if not patterns:
            return 0.0
        
        matches = 0
        for pattern in patterns:
            if pattern.lower() in text:
                matches += 1
        
        return matches / len(patterns)
    
    async def _extract_entities(self, text: str, domain: str, intent: str, 
                              context: Dict[str, Any]) -> Dict[str, Any]:
        """Extract entities from text based on domain and intent"""
        try:
            # Get entity extraction configuration
            entity_config = await self._get_entity_extraction_config(domain, intent)
            
            entities = {}
            
            # Extract entities based on configuration
            for entity_name, extraction_config in entity_config.items():
                extractor = getattr(self, f"_extract_{entity_name}", None)
                if extractor:
                    entity_value = extractor(text, extraction_config, context)
                    if entity_value:
                        entities[entity_name] = entity_value
            
            return entities
            
        except Exception as e:
            self.logger.error(f"Entity extraction failed: {str(e)}")
            return {}
    
    async def _get_entity_extraction_config(self, domain: str, intent: str) -> Dict[str, Any]:
        """Get entity extraction configuration"""
        try:
            domain_config = await ConfigLoader.get_domain_config(domain)
            entity_configs = domain_config.get("entity_extraction", {})
            return entity_configs.get(intent, {})
        except Exception as e:
            self.logger.error(f"Failed to get entity extraction config: {str(e)}")
            return {}
    
    def _extract_location(self, text: str, config: Dict[str, Any], context: Dict[str, Any]) -> Optional[str]:
        """Extract location entity"""
        try:
            # Get supported locations from config
            supported_locations = config.get("supported_locations", [])
            
            text_lower = text.lower()
            for location in supported_locations:
                if location.lower() in text_lower:
                    return location.capitalize()
            
            return None
        except Exception as e:
            self.logger.error(f"Location extraction failed: {str(e)}")
            return None
    
    def _extract_price_range(self, text: str, config: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Extract price range entities"""
        try:
            import re
            
            price_pattern = config.get("price_pattern", r'£?(\d+)(?:\s*(?:-|to)\s*£?(\d+))?\s*(k|thousand|million|m)?')
            matches = re.findall(price_pattern, text, re.IGNORECASE)
            
            entities = {}
            if matches:
                min_price, max_price, unit = matches[0]
                
                if min_price:
                    price_value = self._convert_price_value(int(min_price), unit)
                    entities["price_min"] = price_value
                
                if max_price:
                    price_value = self._convert_price_value(int(max_price), unit)
                    entities["price_max"] = price_value
            
            return entities
            
        except Exception as e:
            self.logger.error(f"Price range extraction failed: {str(e)}")
            return {}
    
    def _extract_bedrooms(self, text: str, config: Dict[str, Any], context: Dict[str, Any]) -> Optional[int]:
        """Extract bedrooms entity"""
        try:
            import re
            
            bedroom_pattern = config.get("bedroom_pattern", r'(\d+)\s*(?:bed|bedroom|bedrooms)')
            bedroom_match = re.search(bedroom_pattern, text.lower())
            
            if bedroom_match:
                return int(bedroom_match.group(1))
            
            return None
            
        except Exception as e:
            self.logger.error(f"Bedrooms extraction failed: {str(e)}")
            return None
    
    def _extract_property_id(self, text: str, config: Dict[str, Any], context: Dict[str, Any]) -> Optional[str]:
        """Extract property ID entity"""
        try:
            import re
            
            property_id_pattern = config.get("property_id_pattern", r'[A-Z]{2}\d+')
            match = re.search(property_id_pattern, text.upper())
            
            return match.group(0) if match else None
            
        except Exception as e:
            self.logger.error(f"Property ID extraction failed: {str(e)}")
            return None
    
    def _convert_price_value(self, value: int, unit: str) -> int:
        """Convert price value based on unit"""
        unit = unit.lower() if unit else ""
        
        if unit in ['k', 'thousand']:
            return value * 1000
        elif unit in ['million', 'm']:
            return value * 1000000
        else:
            return value
    
    async def _get_required_slots(self, domain: str, intent: str, current_entities: Dict[str, Any]) -> List[str]:
        """Get required slots for intent that are not yet filled"""
        try:
            domain_config = await ConfigLoader.get_domain_config(domain)
            intent_config = domain_config.get("intent_configurations", {}).get(intent, {})
            required_slots = intent_config.get("required_slots", [])
            
            return [slot for slot in required_slots if slot not in current_entities]
            
        except Exception as e:
            self.logger.error(f"Failed to get required slots: {str(e)}")
            return []
    
    async def _get_next_step(self, domain: str, intent: str) -> str:
        """Get next step for intent"""
        try:
            domain_config = await ConfigLoader.get_domain_config(domain)
            intent_config = domain_config.get("intent_configurations", {}).get(intent, {})
            return intent_config.get("next_step", "respond")
            
        except Exception as e:
            self.logger.error(f"Failed to get next step: {str(e)}")
            return "respond"
    
    async def _get_fallback_intent(self) -> IntentResult:
        """Get fallback intent configuration"""
        try:
            # Try to get fallback configuration from prompts
            prompts_config = await ConfigLoader.get_prompts_config("system_prompts")
            fallback_config = prompts_config.get("fallback", {})
            
            return IntentResult(
                intent=fallback_config.get("intent", "general_query"),
                confidence=fallback_config.get("confidence", 0.5),
                entities={},
                required_slots=[],
                next_step=fallback_config.get("next_step", "respond")
            )
            
        except Exception as e:
            self.logger.error(f"Failed to get fallback intent: {str(e)}")
            return IntentResult(
                intent="general_query",
                confidence=0.5,
                entities={},
                required_slots=[],
                next_step="respond"
            )