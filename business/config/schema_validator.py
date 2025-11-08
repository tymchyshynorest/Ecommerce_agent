import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, ValidationError, validator
from enum import Enum
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class DomainType(str, Enum):
    REAL_ESTATE = "real_estate"
    FOOD_DELIVERY = "food_delivery"
    HEALTHCARE = "healthcare"


class DomainConfigSchema(BaseModel):
    """Schema for domain configuration validation"""
    domain: DomainType
    description: str
    system_prompt: str
    supported_intents: List[str]
    business_rules: Dict[str, Any]
    api_integrations: Optional[Dict[str, Any]] = None
    conversation_flow: Optional[Dict[str, Any]] = None
    
    @validator('supported_intents')
    def validate_intents(cls, v):
        if not v:
            raise ValueError('supported_intents cannot be empty')
        return v
    
    @validator('system_prompt')
    def validate_system_prompt(cls, v):
        if len(v) < 10:
            raise ValueError('system_prompt must be at least 10 characters')
        return v


class APIConfigSchema(BaseModel):
    """Schema for API configuration validation"""
    api_name: str
    base_url: str
    endpoints: Dict[str, str]
    authentication: Dict[str, Any]
    rate_limits: Optional[Dict[str, int]] = None
    timeout: Optional[int] = 30
    retry_attempts: Optional[int] = 3
    
    @validator('base_url')
    def validate_base_url(cls, v):
        if not v.startswith(('http://', 'https://')):
            raise ValueError('base_url must start with http:// or https://')
        return v
    
    @validator('timeout')
    def validate_timeout(cls, v):
        if v <= 0:
            raise ValueError('timeout must be positive')
        return v


class ToolConfigSchema(BaseModel):
    """Schema for tool configuration validation"""
    tool_name: str
    description: str
    parameters: Dict[str, Any]
    returns: Dict[str, Any]
    required_permissions: List[str]
    domain_support: List[DomainType]
    
    @validator('domain_support')
    def validate_domain_support(cls, v):
        if not v:
            raise ValueError('domain_support cannot be empty')
        return v


class ToolsConfigSchema(BaseModel):
    """Schema for tools configuration file validation"""
    tools: List[ToolConfigSchema]
    version: str = "1.0.0"


class PromptConfigSchema(BaseModel):
    """Schema for prompt configuration validation"""
    system_prompts: Dict[str, Dict[str, str]]
    response_templates: Dict[str, Dict[str, str]]
    fallback_responses: Dict[str, str]
    
    @validator('system_prompts')
    def validate_system_prompts(cls, v):
        if not v:
            raise ValueError('system_prompts cannot be empty')
        return v


class ConfigValidator:
    """Validates configuration files against schemas"""
    
    @staticmethod
    async def validate_domain_config(config: Dict[str, Any]):
        """Validate domain configuration"""
        try:
            DomainConfigSchema(**config)
            logger.debug("Domain configuration validated successfully")
        except ValidationError as e:
            logger.error(f"Domain configuration validation failed: {e}")
            raise ServiceError(f"Invalid domain configuration: {e}")
    
    @staticmethod
    async def validate_api_config(config: Dict[str, Any]):
        """Validate API configuration"""
        try:
            APIConfigSchema(**config)
            logger.debug("API configuration validated successfully")
        except ValidationError as e:
            logger.error(f"API configuration validation failed: {e}")
            raise ServiceError(f"Invalid API configuration: {e}")
    
    @staticmethod
    async def validate_tools_config(config: Dict[str, Any]):
        """Validate tools configuration"""
        try:
            ToolsConfigSchema(**config)
            logger.debug("Tools configuration validated successfully")
        except ValidationError as e:
            logger.error(f"Tools configuration validation failed: {e}")
            raise ServiceError(f"Invalid tools configuration: {e}")
    
    @staticmethod
    async def validate_prompts_config(config: Dict[str, Any]):
        """Validate prompts configuration"""
        try:
            PromptConfigSchema(**config)
            logger.debug("Prompts configuration validated successfully")
        except ValidationError as e:
            logger.error(f"Prompts configuration validation failed: {e}")
            raise ServiceError(f"Invalid prompts configuration: {e}")
    
    @staticmethod
    async def validate_business_rules(rules: Dict[str, Any], domain: DomainType):
        """Validate domain-specific business rules"""
        try:
            if domain == DomainType.REAL_ESTATE:
                await ConfigValidator._validate_real_estate_rules(rules)
            elif domain == DomainType.FOOD_DELIVERY:
                await ConfigValidator._validate_food_delivery_rules(rules)
            elif domain == DomainType.HEALTHCARE:
                await ConfigValidator._validate_healthcare_rules(rules)
            
            logger.debug(f"Business rules validated for domain: {domain}")
            
        except Exception as e:
            logger.error(f"Business rules validation failed for {domain}: {e}")
            raise ServiceError(f"Invalid business rules for {domain}: {e}")
    
    @staticmethod
    async def _validate_real_estate_rules(rules: Dict[str, Any]):
        """Validate real estate business rules"""
        required_fields = ["price_range", "property_types", "location_validation"]
        
        for field in required_fields:
            if field not in rules:
                raise ValueError(f"Missing required field: {field}")
        
        price_range = rules.get("price_range", {})
        if "min" not in price_range or "max" not in price_range:
            raise ValueError("price_range must contain min and max values")
        
        if price_range["min"] >= price_range["max"]:
            raise ValueError("price_range min must be less than max")
    
    @staticmethod
    async def _validate_food_delivery_rules(rules: Dict[str, Any]):
        """Validate food delivery business rules"""
        required_fields = ["delivery_areas", "order_limits", "payment_methods"]
        
        for field in required_fields:
            if field not in rules:
                raise ValueError(f"Missing required field: {field}")
    
    @staticmethod
    async def _validate_healthcare_rules(rules: Dict[str, Any]):
        """Validate healthcare business rules"""
        required_fields = ["privacy_compliance", "emergency_protocols", "disclaimer"]
        
        for field in required_fields:
            if field not in rules:
                raise ValueError(f"Missing required field: {field}")
        
        if not rules.get("privacy_compliance", {}).get("hipaa_compliant", False):
            raise ValueError("Healthcare rules must be HIPAA compliant")