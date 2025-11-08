from sqlalchemy import Column, String, DateTime, Text, JSON, Integer, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func


Base = declarative_base()


class DomainConfig(Base):
    """Domain configuration model"""
    __tablename__ = "domain_configs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    domain_name = Column(String(50), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    description = Column(Text)
    
    # Configuration data
    config_data = Column(JSON, nullable=False)
    business_rules = Column(JSON, default=dict)
    validation_rules = Column(JSON, default=dict)
    
    # System prompts and templates
    system_prompts = Column(JSON, default=dict)
    response_templates = Column(JSON, default=dict)
    
    # Feature flags
    is_active = Column(Boolean, default=True)
    supports_voice = Column(Boolean, default=True)
    supports_text = Column(Boolean, default=True)
    
    # Versioning
    version = Column(String(20), default="1.0.0")
    config_hash = Column(String(64))  # For change detection
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_loaded = Column(DateTime(timezone=True))
    
    def to_dict(self) -> dict:
        """Convert domain config to dictionary"""
        return {
            "id": self.id,
            "domain_name": self.domain_name,
            "display_name": self.display_name,
            "description": self.description,
            "config_data": self.config_data,
            "business_rules": self.business_rules,
            "validation_rules": self.validation_rules,
            "system_prompts": self.system_prompts,
            "response_templates": self.response_templates,
            "is_active": self.is_active,
            "supports_voice": self.supports_voice,
            "supports_text": self.supports_text,
            "version": self.version,
            "config_hash": self.config_hash,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_loaded": self.last_loaded.isoformat() if self.last_loaded else None
        }
    
    def get_system_prompt(self, intent: str = "default") -> str:
        """Get system prompt for specific intent"""
        prompts = self.system_prompts or {}
        return prompts.get(intent, prompts.get("default", ""))
    
    def get_response_template(self, template_type: str) -> str:
        """Get response template"""
        templates = self.response_templates or {}
        return templates.get(template_type, "")
    
    def validate_business_rules(self, data: dict) -> dict:
        """Validate data against business rules"""
        validation_errors = []
        rules = self.validation_rules or {}
        
        # Check required fields
        required_fields = rules.get("required_fields", [])
        for field in required_fields:
            if field not in data or data[field] is None:
                validation_errors.append(f"Missing required field: {field}")
        
        # Validate price range if applicable
        if "price" in data and "price_range" in rules:
            price_range = rules["price_range"]
            price = data["price"]
            if price < price_range.get("min", 0):
                validation_errors.append(f"Price {price} below minimum {price_range['min']}")
            if price > price_range.get("max", float('inf')):
                validation_errors.append(f"Price {price} above maximum {price_range['max']}")
        
        # Validate numeric ranges
        numeric_rules = rules.get("numeric_ranges", {})
        for field, range_config in numeric_rules.items():
            if field in data and isinstance(data[field], (int, float)):
                value = data[field]
                if "min" in range_config and value < range_config["min"]:
                    validation_errors.append(f"{field} {value} below minimum {range_config['min']}")
                if "max" in range_config and value > range_config["max"]:
                    validation_errors.append(f"{field} {value} above maximum {range_config['max']}")
        
        return {
            "valid": len(validation_errors) == 0,
            "errors": validation_errors
        }
    
    def update_config_hash(self):
        """Update configuration hash for change detection"""
        import hashlib
        import json
        
        config_string = json.dumps(self.config_data, sort_keys=True)
        self.config_hash = hashlib.sha256(config_string.encode()).hexdigest()


class APIConfig(Base):
    """API configuration model"""
    __tablename__ = "api_configs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    api_name = Column(String(50), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    description = Column(Text)
    
    # API connection details
    base_url = Column(String(500), nullable=False)
    endpoints = Column(JSON, nullable=False)
    authentication = Column(JSON, nullable=False)
    
    # Rate limiting and performance
    rate_limits = Column(JSON, default=dict)
    timeout = Column(Integer, default=30)
    retry_attempts = Column(Integer, default=3)
    
    # Request/response configuration
    default_headers = Column(JSON, default=dict)
    default_parameters = Column(JSON, default=dict)
    response_mapping = Column(JSON, default=dict)
    
    # Error handling
    error_handling = Column(JSON, default=dict)
    fallback_strategy = Column(String(50), default="none")  # none, mock, database
    
    # Status and versioning
    is_active = Column(Boolean, default=True)
    version = Column(String(20), default="1.0.0")
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_used = Column(DateTime(timezone=True))
    
    def to_dict(self) -> dict:
        """Convert API config to dictionary"""
        return {
            "id": self.id,
            "api_name": self.api_name,
            "display_name": self.display_name,
            "description": self.description,
            "base_url": self.base_url,
            "endpoints": self.endpoints,
            "authentication": self.authentication,
            "rate_limits": self.rate_limits,
            "timeout": self.timeout,
            "retry_attempts": self.retry_attempts,
            "default_headers": self.default_headers,
            "default_parameters": self.default_parameters,
            "response_mapping": self.response_mapping,
            "error_handling": self.error_handling,
            "fallback_strategy": self.fallback_strategy,
            "is_active": self.is_active,
            "version": self.version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_used": self.last_used.isoformat() if self.last_used else None
        }
    
    def get_endpoint_url(self, endpoint_name: str, **path_params) -> str:
        """Get full URL for an endpoint with path parameters"""
        endpoints = self.endpoints or {}
        endpoint_template = endpoints.get(endpoint_name)
        
        if not endpoint_template:
            raise ValueError(f"Endpoint not found: {endpoint_name}")
        
        # Replace path parameters
        url = endpoint_template
        for param, value in path_params.items():
            url = url.replace(f"{{{param}}}", str(value))
        
        return f"{self.base_url}{url}"
    
    def get_headers(self) -> dict:
        """Get request headers with authentication"""
        headers = self.default_headers.copy() if self.default_headers else {}
        
        # Add authentication headers
        auth_config = self.authentication or {}
        auth_type = auth_config.get("type")
        
        if auth_type == "bearer_token":
            token = auth_config.get("token")
            if token:
                headers["Authorization"] = f"Bearer {token}"
        elif auth_type == "api_key":
            api_key = auth_config.get("api_key")
            header_name = auth_config.get("header_name", "X-API-Key")
            if api_key:
                headers[header_name] = api_key
        
        return headers
    
    def get_rate_limit_info(self) -> dict:
        """Get rate limit information"""
        return self.rate_limits or {}


class ToolConfig(Base):
    """Tool configuration model"""
    __tablename__ = "tool_configs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    tool_name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(200), nullable=False)
    description = Column(Text)
    
    # Tool definition
    tool_definition = Column(JSON, nullable=False)
    parameters = Column(JSON, nullable=False)
    returns = Column(JSON, nullable=False)
    
    # Permissions and domains
    required_permissions = Column(JSON, default=list)
    domain_support = Column(JSON, default=list)
    
    # Execution configuration
    timeout = Column(Integer, default=30)
    retry_attempts = Column(Integer, default=1)
    requires_approval = Column(Boolean, default=False)
    
    # Status and versioning
    is_active = Column(Boolean, default=True)
    version = Column(String(20), default="1.0.0")
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_used = Column(DateTime(timezone=True))
    
    def to_dict(self) -> dict:
        """Convert tool config to dictionary"""
        return {
            "id": self.id,
            "tool_name": self.tool_name,
            "display_name": self.display_name,
            "description": self.description,
            "tool_definition": self.tool_definition,
            "parameters": self.parameters,
            "returns": self.returns,
            "required_permissions": self.required_permissions,
            "domain_support": self.domain_support,
            "timeout": self.timeout,
            "retry_attempts": self.retry_attempts,
            "requires_approval": self.requires_approval,
            "is_active": self.is_active,
            "version": self.version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_used": self.last_used.isoformat() if self.last_used else None
        }
    
    def validate_parameters(self, provided_params: dict) -> dict:
        """Validate tool parameters"""
        validation_errors = []
        param_definitions = self.parameters or {}
        
        # Check required parameters
        for param_name, param_config in param_definitions.items():
            if param_config.get("required", False) and param_name not in provided_params:
                validation_errors.append(f"Missing required parameter: {param_name}")
        
        # Validate parameter types
        for param_name, param_value in provided_params.items():
            if param_name in param_definitions:
                param_config = param_definitions[param_name]
                expected_type = param_config.get("type")
                
                if expected_type and not self._check_type(param_value, expected_type):
                    validation_errors.append(
                        f"Parameter {param_name} has wrong type. Expected {expected_type}, got {type(param_value).__name__}"
                    )
        
        return {
            "valid": len(validation_errors) == 0,
            "errors": validation_errors
        }
    
    def _check_type(self, value, expected_type: str) -> bool:
        """Check if value matches expected type"""
        type_mapping = {
            "string": str,
            "number": (int, float),
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict
        }
        
        expected_python_type = type_mapping.get(expected_type)
        if not expected_python_type:
            return True  # Unknown type, skip validation
        
        if isinstance(expected_python_type, tuple):
            return isinstance(value, expected_python_type)
        else:
            return isinstance(value, expected_python_type)
    
    def get_parameter_schema(self) -> dict:
        """Get parameter schema for tool validation"""
        return {
            "type": "object",
            "properties": {
                name: {
                    "type": config.get("type", "string"),
                    "description": config.get("description", ""),
                    "required": config.get("required", False)
                }
                for name, config in (self.parameters or {}).items()
            },
            "required": [
                name for name, config in (self.parameters or {}).items()
                if config.get("required", False)
            ]
        }