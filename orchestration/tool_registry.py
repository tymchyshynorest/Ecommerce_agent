import logging
from typing import Dict, Any, List, Callable, Optional
import inspect
import json
from data.stores.postgres_store import PostgresStore
from business.config.loader import ConfigLoader
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class ToolRegistry:
    """Registry for domain-specific tools with configuration-driven registration"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self.tools: Dict[str, Callable] = {}
        self._tool_configs: Dict[str, Dict[str, Any]] = {}
        self._initialized = False
    
    async def initialize(self):
        """Initialize tool registry with configured tools"""
        if self._initialized:
            return
        
        await self._load_tool_configurations()
        await self._register_configured_tools()
        
        self._initialized = True
        logger.info(f"Tool registry initialized with {len(self.tools)} tools")
    
    async def _load_tool_configurations(self):
        """Load tool configurations from database and config files"""
        try:
            # Load from configuration files
            await self._load_tool_configs_from_files()
            
            # Load from database
            await self._load_tool_configs_from_db()
            
        except Exception as e:
            self.logger.error(f"Failed to load tool configurations: {str(e)}")
            raise ServiceError(f"Tool registry initialization failed: {str(e)}")
    
    async def _load_tool_configs_from_files(self):
        """Load tool configurations from config files"""
        try:
            # Load search tools
            search_tools_config = await ConfigLoader.get_tools_config("search_tools")
            for tool_config in search_tools_config.get("tools", []):
                self._tool_configs[tool_config["tool_name"]] = tool_config
            
            # Load booking tools
            booking_tools_config = await ConfigLoader.get_tools_config("booking_tools")
            for tool_config in booking_tools_config.get("tools", []):
                self._tool_configs[tool_config["tool_name"]] = tool_config
            
            # Load payment tools
            payment_tools_config = await ConfigLoader.get_tools_config("payment_tools")
            for tool_config in payment_tools_config.get("tools", []):
                self._tool_configs[tool_config["tool_name"]] = tool_config
                
        except Exception as e:
            self.logger.warning(f"Failed to load tool configs from files: {str(e)}")
    
    async def _load_tool_configs_from_db(self):
        """Load tool configurations from database"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                result = await session.execute(
                    text("""
                        SELECT tool_name, tool_definition, parameters, returns,
                               required_permissions, domain_support, timeout
                        FROM tool_configs 
                        WHERE is_active = true
                    """)
                )
                
                for row in result.fetchall():
                    tool_config = {
                        "tool_name": row.tool_name,
                        "description": row.tool_definition.get("description", ""),
                        "parameters": row.parameters,
                        "returns": row.returns,
                        "required_permissions": row.required_permissions,
                        "domain_support": row.domain_support,
                        "timeout": row.timeout
                    }
                    self._tool_configs[row.tool_name] = tool_config
                    
        except Exception as e:
            self.logger.warning(f"Failed to load tool configs from DB: {str(e)}")
    
    async def _register_configured_tools(self):
        """Register tools based on configurations"""
        # Register core tools that are always available
        self._register_core_tools()
        
        # Register domain-specific tools based on configuration
        for tool_name, tool_config in self._tool_configs.items():
            if await self._should_register_tool(tool_config):
                await self._register_configured_tool(tool_name, tool_config)
    
    def _register_core_tools(self):
        """Register core tools available to all domains"""
        # These are fundamental tools that don't require external configuration
        core_tools = {
            "search_properties": self.search_properties,
            "get_property_details": self.get_property_details,
            "schedule_viewing": self.schedule_viewing,
            "calculate_mortgage": self.calculate_mortgage,
        }
        
        for tool_name, tool_func in core_tools.items():
            self.register_tool(tool_name, tool_func)
    
    async def _should_register_tool(self, tool_config: Dict[str, Any]) -> bool:
        """Check if tool should be registered for this tenant"""
        try:
            # Check domain support
            domain_support = tool_config.get("domain_support", [])
            if not domain_support:
                return True
            
            # Check if tenant has access to any of the supported domains
            postgres = await PostgresStore.get_instance()
            async with postgres.get_session() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("SELECT supported_domains FROM tenants WHERE tenant_id = :tenant_id"),
                    {"tenant_id": self.tenant_id}
                )
                tenant = result.fetchone()
                if tenant and tenant.supported_domains:
                    tenant_domains = set(tenant.supported_domains)
                    tool_domains = set(domain_support)
                    return bool(tenant_domains.intersection(tool_domains))
            
            return False
            
        except Exception as e:
            self.logger.error(f"Tool registration check failed: {str(e)}")
            return False
    
    async def _register_configured_tool(self, tool_name: str, tool_config: Dict[str, Any]):
        """Register a configured tool"""
        try:
            # For now, we're using the core tool implementations
            # In a more advanced implementation, you could dynamically create tools
            # based on the configuration
            if tool_name in self.tools:
                return  # Already registered
            
            # Map configured tools to existing implementations
            tool_mapping = {
                "search_restaurants": self.search_restaurants,
                "place_order": self.place_order,
                "search_nhs_services": self.search_nhs_services,
                "book_appointment": self.book_appointment,
                "process_payment": self.process_payment,
                "check_affordability": self.check_affordability,
                "calculate_delivery_fee": self.calculate_delivery_fee,
            }
            
            if tool_name in tool_mapping:
                self.register_tool(tool_name, tool_mapping[tool_name])
            else:
                self.logger.warning("No implementation found for configured")