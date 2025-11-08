import logging
import json
import yaml
from typing import Dict, Any, Optional
from pathlib import Path
from business.config.hot_reload import hot_reload_manager
from business.config.schema_validator import ConfigValidator
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class ConfigLoader:
    """Configuration loader with hot reload support and validation"""
    
    _configs: Dict[str, Any] = {}
    _initialized = False
    
    @classmethod
    async def initialize(cls):
        """Initialize configuration loader"""
        if cls._initialized:
            return
        
        await cls.load_all_configs()
        
        # Start hot reloading
        await hot_reload_manager.start_watching()
        hot_reload_manager.register_callback("domain", cls._handle_config_change)
        hot_reload_manager.register_callback("api", cls._handle_config_change)
        hot_reload_manager.register_callback("tools", cls._handle_config_change)
        hot_reload_manager.register_callback("prompts", cls._handle_config_change)
        
        cls._initialized = True
        logger.info("Configuration loader initialized with hot reload")
    
    @classmethod
    async def load_all_configs(cls):
        """Load all configuration files"""
        config_path = Path("config")
        
        try:
            # Load domain configurations
            domains_path = config_path / "domains"
            if domains_path.exists():
                for domain_file in domains_path.glob("*.json"):
                    domain_name = domain_file.stem.replace("domain_", "")
                    config_key = f"domain_{domain_name}"
                    cls._configs[config_key] = await cls.load_json_config(domain_file)
                    logger.debug(f"Loaded domain config: {domain_name}")
            
            # Load API configurations
            api_path = config_path / "api_configs"
            if api_path.exists():
                for api_file in api_path.glob("*.json"):
                    api_name = api_file.stem.replace("api_", "")
                    config_key = f"api_{api_name}"
                    cls._configs[config_key] = await cls.load_json_config(api_file)
                    logger.debug(f"Loaded API config: {api_name}")
            
            # Load tool configurations
            tools_path = config_path / "tools"
            if tools_path.exists():
                for tool_file in tools_path.glob("*.json"):
                    tool_name = tool_file.stem
                    config_key = f"tools_{tool_name}"
                    cls._configs[config_key] = await cls.load_json_config(tool_file)
                    logger.debug(f"Loaded tools config: {tool_name}")
            
            # Load prompt configurations
            prompts_path = config_path / "prompts"
            if prompts_path.exists():
                for prompt_file in prompts_path.glob("*.yaml"):
                    prompt_name = prompt_file.stem
                    config_key = f"prompts_{prompt_name}"
                    cls._configs[config_key] = await cls.load_yaml_config(prompt_file)
                    logger.debug(f"Loaded prompts config: {prompt_name}")
            
            # Validate all configurations
            await cls._validate_all_configs()
            
            logger.info(f"Loaded {len(cls._configs)} configuration sets")
            
        except Exception as e:
            logger.error(f"Failed to load configurations: {str(e)}")
            raise ServiceError(f"Configuration loading failed: {str(e)}")
    
    @classmethod
    async def load_json_config(cls, file_path: Path) -> Dict[str, Any]:
        """Load JSON configuration file with validation"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # Validate based on file type
            if "domains" in str(file_path):
                await ConfigValidator.validate_domain_config(config)
            elif "api_configs" in str(file_path):
                await ConfigValidator.validate_api_config(config)
            elif "tools" in str(file_path):
                await ConfigValidator.validate_tools_config(config)
            
            return config
            
        except Exception as e:
            logger.error(f"Failed to load JSON config {file_path}: {str(e)}")
            raise ServiceError(f"Config load failed: {file_path}")
    
    @classmethod
    async def load_yaml_config(cls, file_path: Path) -> Dict[str, Any]:
        """Load YAML configuration file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            
            # Validate prompt configurations
            if "prompts" in str(file_path):
                await ConfigValidator.validate_prompts_config(config)
            
            return config
            
        except Exception as e:
            logger.error(f"Failed to load YAML config {file_path}: {str(e)}")
            raise ServiceError(f"Config load failed: {file_path}")
    
    @classmethod
    async def get_domain_config(cls, domain: str) -> Dict[str, Any]:
        """Get domain configuration"""
        config_key = f"domain_{domain}"
        if config_key not in cls._configs:
            raise ServiceError(f"Domain configuration not found: {domain}")
        return cls._configs[config_key].copy()
    
    @classmethod
    async def get_api_config(cls, api_name: str) -> Dict[str, Any]:
        """Get API configuration"""
        config_key = f"api_{api_name}"
        if config_key not in cls._configs:
            raise ServiceError(f"API configuration not found: {api_name}")
        return cls._configs[config_key].copy()
    
    @classmethod
    async def get_tools_config(cls, tool_set: str) -> Dict[str, Any]:
        """Get tools configuration"""
        config_key = f"tools_{tool_set}"
        if config_key not in cls._configs:
            raise ServiceError(f"Tools configuration not found: {tool_set}")
        return cls._configs[config_key].copy()
    
    @classmethod
    async def get_prompts_config(cls, prompt_set: str) -> Dict[str, Any]:
        """Get prompts configuration"""
        config_key = f"prompts_{prompt_set}"
        if config_key not in cls._configs:
            raise ServiceError(f"Prompts configuration not found: {prompt_set}")
        return cls._configs[config_key].copy()
    
    @classmethod
    async def get_system_prompt(cls, domain: str, intent: str = "default") -> str:
        """Get system prompt for domain and intent"""
        try:
            prompts_config = await cls.get_prompts_config("system_prompts")
            domain_prompts = prompts_config.get(domain, {})
            return domain_prompts.get(intent, domain_prompts.get("default", ""))
        except ServiceError:
            # Fallback to domain config
            domain_config = await cls.get_domain_config(domain)
            return domain_config.get("system_prompt", "You are a helpful assistant.")
    
    @classmethod
    async def get_response_template(cls, domain: str, template_type: str) -> str:
        """Get response template for domain and type"""
        try:
            templates_config = await cls.get_prompts_config("response_templates")
            domain_templates = templates_config.get(domain, {})
            return domain_templates.get(template_type, "")
        except ServiceError:
            return ""
    
    @classmethod
    async def _handle_config_change(cls, config_type: str, file_name: str, new_config: Any):
        """Handle configuration file changes"""
        try:
            config_key = f"{config_type}_{file_name.split('.')[0]}"
            
            # Validate the new configuration
            if config_type == "domain":
                await ConfigValidator.validate_domain_config(new_config)
            elif config_type == "api":
                await ConfigValidator.validate_api_config(new_config)
            elif config_type == "tools":
                await ConfigValidator.validate_tools_config(new_config)
            elif config_type == "prompts":
                await ConfigValidator.validate_prompts_config(new_config)
            
            # Update the configuration
            cls._configs[config_key] = new_config
            logger.info(f"Hot reloaded configuration: {config_key}")
            
        except Exception as e:
            logger.error(f"Failed to reload configuration {config_type}/{file_name}: {str(e)}")
    
    @classmethod
    async def _validate_all_configs(cls):
        """Validate all loaded configurations"""
        for config_key, config in cls._configs.items():
            try:
                if config_key.startswith("domain_"):
                    await ConfigValidator.validate_domain_config(config)
                elif config_key.startswith("api_"):
                    await ConfigValidator.validate_api_config(config)
                elif config_key.startswith("tools_"):
                    await ConfigValidator.validate_tools_config(config)
                elif config_key.startswith("prompts_"):
                    await ConfigValidator.validate_prompts_config(config)
            except Exception as e:
                logger.warning(f"Validation warning for {config_key}: {str(e)}")
    
    @classmethod
    def get_loaded_configs(cls) -> Dict[str, Any]:
        """Get all loaded configurations (for debugging)"""
        return cls._configs.copy()