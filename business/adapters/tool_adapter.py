import logging
import inspect
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass
from utils.error_handler import ServiceError
from orchestration.tool_registry import ToolRegistry
from business.adapters.api_adapter import APIAdapter


logger = logging.getLogger(__name__)


@dataclass
class ToolExecutionResult:
    """Standardized tool execution result"""
    success: bool
    output: Optional[Any] = None
    error: Optional[str] = None
    execution_time_ms: int = 0
    tool_name: str = ""
    metadata: Optional[Dict[str, Any]] = None


class ToolAdapter:
    """
    Adapter that bridges between the tool registry and external APIs.
    Provides a unified interface for tool execution with monitoring and transformation.
    """
    
    def __init__(self, tenant_id: str, session_id: str):
        self.tenant_id = tenant_id
        self.session_id = session_id
        self.logger = logging.getLogger(__name__)
        self.tool_registry = ToolRegistry(tenant_id)
        self.api_adapter = APIAdapter(tenant_id)
        
        # Register API-based tools
        self._register_api_tools()
    
    def _register_api_tools(self):
        """Register tools that use external APIs"""
        self.tool_registry.register_tool("search_rightmove_properties", self.search_rightmove_properties)
        self.tool_registry.register_tool("get_rightmove_property_details", self.get_rightmove_property_details)
        self.tool_registry.register_tool("schedule_rightmove_viewing", self.schedule_rightmove_viewing)
        self.tool_registry.register_tool("search_uber_eats_restaurants", self.search_uber_eats_restaurants)
        self.tool_registry.register_tool("place_uber_eats_order", self.place_uber_eats_order)
        self.tool_registry.register_tool("get_nhs_health_advice", self.get_nhs_health_advice)
    
    async def execute_tool(self, tool_name: str, parameters: Dict[str, Any], 
                          domain: str) -> ToolExecutionResult:
        """Execute a tool with monitoring and error handling"""
        import time
        start_time = time.time()
        
        try:
            self.logger.info(f"Executing tool: {tool_name} for domain: {domain}")
            
            # Validate tool exists
            if tool_name not in self.tool_registry.tools:
                return ToolExecutionResult(
                    success=False,
                    error=f"Tool not found: {tool_name}",
                    tool_name=tool_name
                )
            
            # Validate parameters based on tool signature
            validation_result = await self._validate_parameters(tool_name, parameters)
            if not validation_result["valid"]:
                return ToolExecutionResult(
                    success=False,
                    error=f"Parameter validation failed: {validation_result['error']}",
                    tool_name=tool_name
                )
            
            # Execute the tool
            tool_func = self.tool_registry.tools[tool_name]
            
            if inspect.iscoroutinefunction(tool_func):
                output = await tool_func(**parameters)
            else:
                output = tool_func(**parameters)
            
            execution_time = int((time.time() - start_time) * 1000)
            
            # Log successful execution
            self.logger.info(f"Tool {tool_name} executed successfully in {execution_time}ms")
            
            return ToolExecutionResult(
                success=True,
                output=output,
                execution_time_ms=execution_time,
                tool_name=tool_name,
                metadata={
                    "domain": domain,
                    "session_id": self.session_id,
                    "parameters_used": parameters
                }
            )
            
        except Exception as e:
            execution_time = int((time.time() - start_time) * 1000)
            error_msg = f"Tool execution failed: {str(e)}"
            self.logger.error(f"{error_msg} for tool {tool_name}")
            
            return ToolExecutionResult(
                success=False,
                error=error_msg,
                execution_time_ms=execution_time,
                tool_name=tool_name
            )
    
    async def execute_tools_batch(self, tool_calls: List[Dict[str, Any]], 
                                 domain: str) -> List[ToolExecutionResult]:
        """Execute multiple tools in batch"""
        import asyncio
        
        tasks = []
        for tool_call in tool_calls:
            tool_name = tool_call.get("tool_name")
            parameters = tool_call.get("parameters", {})
            
            task = self.execute_tool(tool_name, parameters, domain)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle exceptions from gather
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                final_results.append(ToolExecutionResult(
                    success=False,
                    error=f"Batch execution failed: {str(result)}",
                    tool_name=tool_calls[i].get("tool_name", "unknown")
                ))
            else:
                final_results.append(result)
        
        return final_results
    
    async def get_available_tools(self, domain: str) -> List[Dict[str, Any]]:
        """Get list of available tools for a domain with metadata"""
        domain_tools = []
        
        for tool_name, tool_func in self.tool_registry.tools.items():
            tool_info = await self._get_tool_info(tool_name, tool_func, domain)
            if tool_info:
                domain_tools.append(tool_info)
        
        return domain_tools
    
    async def search_rightmove_properties(self, location: str, min_price: Optional[int] = None,
                                        max_price: Optional[int] = None, bedrooms: Optional[int] = None,
                                        property_type: Optional[str] = None) -> Dict[str, Any]:
        """Search properties using Rightmove API"""
        search_params = {
            "location": location,
            "min_price": min_price,
            "max_price": max_price,
            "min_bedrooms": bedrooms,
            "max_bedrooms": bedrooms,
            "property_type": property_type
        }
        
        # Remove None values
        search_params = {k: v for k, v in search_params.items() if v is not None}
        
        api_response = await self.api_adapter.get_rightmove_properties(search_params)
        
        if api_response.success:
            return {
                "source": "rightmove_api",
                "search_parameters": search_params,
                "results": api_response.data
            }
        else:
            # Fallback to database search if API fails
            self.logger.warning(f"Rightmove API failed, falling back to database search: {api_response.error}")
            return await self.tool_registry.search_properties(
                location=location,
                price_min=min_price,
                price_max=max_price,
                bedrooms=bedrooms,
                property_type=property_type
            )
    
    async def get_rightmove_property_details(self, property_id: str) -> Dict[str, Any]:
        """Get property details using Rightmove API"""
        api_response = await self.api_adapter.get_rightmove_property_details(property_id)
        
        if api_response.success:
            return {
                "source": "rightmove_api",
                "property_details": api_response.data
            }
        else:
            # Fallback to database
            self.logger.warning(f"Rightmove details API failed, falling back to database: {api_response.error}")
            return await self.tool_registry.get_property_details(property_id)
    
    async def schedule_rightmove_viewing(self, property_id: str, viewing_date: str, 
                                       viewing_time: str, user_name: str, 
                                       user_email: str, user_phone: Optional[str] = None) -> Dict[str, Any]:
        """Schedule viewing using Rightmove API"""
        viewing_data = {
            "property_id": property_id,
            "viewing_date": viewing_date,
            "viewing_time": viewing_time,
            "user_name": user_name,
            "user_email": user_email,
            "user_phone": user_phone
        }
        
        api_response = await self.api_adapter.schedule_rightmove_viewing(viewing_data)
        
        if api_response.success:
            return {
                "source": "rightmove_api",
                "scheduling_result": api_response.data
            }
        else:
            # Fallback to database
            self.logger.warning(f"Rightmove scheduling API failed, falling back to database: {api_response.error}")
            return await self.tool_registry.schedule_viewing(
                property_id=property_id,
                viewing_date=viewing_date,
                viewing_time=viewing_time,
                user_name=user_name,
                user_email=user_email,
                user_phone=user_phone
            )
    
    async def search_uber_eats_restaurants(self, location: str, cuisine: Optional[str] = None,
                                          price_range: Optional[str] = None) -> Dict[str, Any]:
        """Search restaurants using Uber Eats API"""
        api_response = await self.api_adapter.get_uber_eats_restaurants(location, cuisine)
        
        if api_response.success:
            return {
                "source": "uber_eats_api",
                "search_location": location,
                "results": api_response.data
            }
        else:
            # Fallback to mock data
            self.logger.warning(f"Uber Eats API failed, using mock data: {api_response.error}")
            return await self.tool_registry.search_restaurants(
                location=location,
                cuisine=cuisine,
                price_range=price_range
            )
    
    async def place_uber_eats_order(self, restaurant_id: str, items: List[Dict], 
                                   delivery_address: str, payment_method: str = "card") -> Dict[str, Any]:
        """Place order using Uber Eats API"""
        order_data = {
            "restaurant_id": restaurant_id,
            "items": items,
            "delivery_address": delivery_address,
            "payment_method": payment_method
        }
        
        api_response = await self.api_adapter.place_uber_eats_order(order_data)
        
        if api_response.success:
            return {
                "source": "uber_eats_api",
                "order_result": api_response.data
            }
        else:
            # Fallback to mock
            self.logger.warning(f"Uber Eats order API failed, using mock: {api_response.error}")
            return await self.tool_registry.place_order(
                restaurant_id=restaurant_id,
                items=items,
                delivery_address=delivery_address
            )
    
    async def get_nhs_health_advice(self, symptoms: List[str], age: int, 
                                   gender: Optional[str] = None) -> Dict[str, Any]:
        """Get health advice using NHS API"""
        api_response = await self.api_adapter.get_nhs_health_advice(symptoms, age)
        
        if api_response.success:
            return {
                "source": "nhs_api",
                "health_advice": api_response.data
            }
        else:
            # Fallback to basic advice
            self.logger.warning(f"NHS API failed, providing basic advice: {api_response.error}")
            return {
                "source": "fallback",
                "advice": "Based on your symptoms, we recommend consulting with a healthcare professional.",
                "recommended_actions": [
                    "Rest and stay hydrated",
                    "Monitor your symptoms",
                    "Contact NHS 111 if symptoms worsen",
                    "Consult with your GP for persistent symptoms"
                ],
                "emergency_indicators": [
                    "Difficulty breathing",
                    "Severe pain",
                    "High fever that doesn't improve",
                    "Confusion or disorientation"
                ]
            }
    
    async def _validate_parameters(self, tool_name: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Validate tool parameters against function signature"""
        try:
            tool_func = self.tool_registry.tools[tool_name]
            sig = inspect.signature(tool_func)
            
            # Check required parameters
            for param_name, param in sig.parameters.items():
                if (param.default == inspect.Parameter.empty and 
                    param_name not in parameters and 
                    param.kind != param.VAR_KEYWORD):
                    return {
                        "valid": False,
                        "error": f"Missing required parameter: {param_name}"
                    }
            
            # Check for unknown parameters
            allowed_params = set(sig.parameters.keys())
            provided_params = set(parameters.keys())
            unknown_params = provided_params - allowed_params
            
            if unknown_params and not any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values()):
                return {
                    "valid": False,
                    "error": f"Unknown parameters: {', '.join(unknown_params)}"
                }
            
            return {"valid": True}
            
        except Exception as e:
            return {
                "valid": False,
                "error": f"Parameter validation error: {str(e)}"
            }
    
    async def _get_tool_info(self, tool_name: str, tool_func: Callable, domain: str) -> Optional[Dict[str, Any]]:
        """Get metadata about a tool"""
        try:
            sig = inspect.signature(tool_func)
            
            # Basic tool information
            tool_info = {
                "name": tool_name,
                "description": tool_func.__doc__ or "No description available",
                "parameters": {},
                "domain_support": [],
                "is_async": inspect.iscoroutinefunction(tool_func)
            }
            
            # Extract parameter information
            for param_name, param in sig.parameters.items():
                param_info = {
                    "type": str(param.annotation) if param.annotation != inspect.Parameter.empty else "any",
                    "required": param.default == inspect.Parameter.empty,
                    "default": param.default if param.default != inspect.Parameter.empty else None
                }
                tool_info["parameters"][param_name] = param_info
            
            # Determine domain support based on tool name and patterns
            if any(keyword in tool_name for keyword in ["property", "rightmove", "mortgage", "viewing"]):
                tool_info["domain_support"].append("real_estate")
            
            if any(keyword in tool_name for keyword in ["restaurant", "eats", "order", "food"]):
                tool_info["domain_support"].append("food_delivery")
            
            if any(keyword in tool_name for keyword in ["health", "nhs", "symptom", "advice"]):
                tool_info["domain_support"].append("healthcare")
            
            # If no specific domain detected, support all
            if not tool_info["domain_support"]:
                tool_info["domain_support"] = ["real_estate", "food_delivery", "healthcare"]
            
            return tool_info
            
        except Exception as e:
            self.logger.error(f"Failed to get tool info for {tool_name}: {str(e)}")
            return None
    
    async def close(self):
        """Clean up resources"""
        await self.api_adapter.close()