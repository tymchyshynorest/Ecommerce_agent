import logging
import asyncio
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass
from enum import Enum
from data.stores.postgres_store import PostgresStore
from business.config.loader import ConfigLoader
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class WorkflowStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class WorkflowStep:
    name: str
    action: str
    parameters: Dict[str, Any]
    conditions: List[Dict[str, Any]]
    timeout: int = 30
    retry_attempts: int = 1


@dataclass
class WorkflowResult:
    workflow_id: str
    status: WorkflowStatus
    steps_completed: List[str]
    current_step: str
    output: Dict[str, Any]
    error: Optional[str] = None


class WorkflowEngine:
    """
    Configurable workflow engine for managing complex conversation flows
    and business processes across domains
    """
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self._workflows: Dict[str, Dict[str, Any]] = {}
        self._step_handlers: Dict[str, Callable] = {}
        self._initialized = False
        
        # Register core step handlers
        self._register_core_handlers()
    
    async def initialize(self):
        """Initialize workflow engine with configured workflows"""
        if self._initialized:
            return
        
        await self._load_workflow_configurations()
        self._initialized = True
        logger.info(f"Workflow engine initialized for tenant {self.tenant_id}")
    
    async def _load_workflow_configurations(self):
        """Load workflow configurations from database and domain configs"""
        try:
            # Load domain-specific workflows
            await self._load_domain_workflows()
            
            # Load custom workflows from database
            await self._load_custom_workflows()
            
            logger.info(f"Loaded {len(self._workflows)} workflows")
            
        except Exception as e:
            self.logger.error(f"Failed to load workflow configurations: {str(e)}")
            raise ServiceError(f"Workflow engine initialization failed: {str(e)}")
    
    async def _load_domain_workflows(self):
        """Load workflows from domain configurations"""
        try:
            # Get all supported domains for this tenant
            supported_domains = await self._get_tenant_domains()
            
            for domain in supported_domains:
                try:
                    domain_config = await ConfigLoader.get_domain_config(domain)
                    workflows = domain_config.get("workflows", {})
                    
                    for workflow_name, workflow_config in workflows.items():
                        workflow_id = f"{domain}_{workflow_name}"
                        self._workflows[workflow_id] = {
                            **workflow_config,
                            "domain": domain,
                            "source": "domain_config"
                        }
                        
                except Exception as e:
                    self.logger.warning(f"Failed to load workflows for domain {domain}: {str(e)}")
                    
        except Exception as e:
            self.logger.error(f"Failed to load domain workflows: {str(e)}")
    
    async def _load_custom_workflows(self):
        """Load custom workflows from database"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                result = await session.execute(
                    text("""
                        SELECT workflow_id, workflow_name, workflow_config, domain, 
                               is_active, version
                        FROM workflow_configs 
                        WHERE tenant_id = :tenant_id AND is_active = true
                    """),
                    {"tenant_id": self.tenant_id}
                )
                
                for row in result.fetchall():
                    self._workflows[row.workflow_id] = {
                        **row.workflow_config,
                        "domain": row.domain,
                        "source": "database",
                        "version": row.version
                    }
                    
        except Exception as e:
            self.logger.warning(f"Failed to load custom workflows from DB: {str(e)}")
    
    async def _get_tenant_domains(self) -> List[str]:
        """Get supported domains for tenant"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("SELECT supported_domains FROM tenants WHERE tenant_id = :tenant_id"),
                    {"tenant_id": self.tenant_id}
                )
                tenant = result.fetchone()
                return tenant.supported_domains if tenant else []
                
        except Exception as e:
            self.logger.error(f"Failed to get tenant domains: {str(e)}")
            return []
    
    def _register_core_handlers(self):
        """Register core workflow step handlers"""
        self._step_handlers = {
            "send_message": self._handle_send_message,
            "collect_input": self._handle_collect_input,
            "execute_tool": self._handle_execute_tool,
            "validate_data": self._handle_validate_data,
            "branch_condition": self._handle_branch_condition,
            "update_session": self._handle_update_session,
            "call_external_api": self._handle_call_external_api,
            "transform_data": self._handle_transform_data,
        }
    
    async def execute_workflow(self, workflow_id: str, session_id: str, 
                             initial_context: Dict[str, Any] = None) -> WorkflowResult:
        """Execute a workflow with given context"""
        try:
            await self.initialize()
            
            if workflow_id not in self._workflows:
                raise ServiceError(f"Workflow not found: {workflow_id}")
            
            workflow_config = self._workflows[workflow_id]
            steps = workflow_config.get("steps", [])
            
            context = initial_context or {}
            context.update({
                "workflow_id": workflow_id,
                "session_id": session_id,
                "tenant_id": self.tenant_id,
                "current_step_index": 0,
                "steps_completed": [],
                "workflow_output": {}
            })
            
            # Execute workflow steps
            result = await self._execute_workflow_steps(steps, context)
            
            return WorkflowResult(
                workflow_id=workflow_id,
                status=WorkflowStatus.COMPLETED if result["success"] else WorkflowStatus.FAILED,
                steps_completed=context["steps_completed"],
                current_step=steps[-1]["name"] if steps else "start",
                output=context["workflow_output"],
                error=result.get("error")
            )
            
        except Exception as e:
            self.logger.error(f"Workflow execution failed: {str(e)}")
            return WorkflowResult(
                workflow_id=workflow_id,
                status=WorkflowStatus.FAILED,
                steps_completed=[],
                current_step="start",
                output={},
                error=str(e)
            )
    
    async def _execute_workflow_steps(self, steps: List[Dict[str, Any]], context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute workflow steps sequentially"""
        current_index = context["current_step_index"]
        
        while current_index < len(steps):
            step_config = steps[current_index]
            step_name = step_config["name"]
            
            try:
                # Check step conditions
                if not await self._evaluate_step_conditions(step_config, context):
                    self.logger.info(f"Skipping step {step_name} - conditions not met")
                    current_index += 1
                    continue
                
                # Execute step
                step_result = await self._execute_workflow_step(step_config, context)
                
                if not step_result["success"]:
                    return {
                        "success": False,
                        "error": f"Step {step_name} failed: {step_result.get('error')}",
                        "failed_step": step_name
                    }
                
                # Update context with step output
                if step_result.get("output"):
                    context["workflow_output"].update(step_result["output"])
                
                # Record completed step
                context["steps_completed"].append(step_name)
                current_index += 1
                context["current_step_index"] = current_index
                
                # Handle branching
                if step_result.get("next_step"):
                    next_step_index = self._find_step_index(steps, step_result["next_step"])
                    if next_step_index >= 0:
                        current_index = next_step_index
                        context["current_step_index"] = current_index
                
            except Exception as e:
                self.logger.error(f"Step {step_name} execution failed: {str(e)}")
                return {
                    "success": False,
                    "error": f"Step {step_name} execution failed: {str(e)}",
                    "failed_step": step_name
                }
        
        return {"success": True}
    
    async def _execute_workflow_step(self, step_config: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single workflow step"""
        step_action = step_config["action"]
        step_parameters = step_config.get("parameters", {})
        timeout = step_config.get("timeout", 30)
        
        if step_action not in self._step_handlers:
            raise ServiceError(f"Unknown workflow action: {step_action}")
        
        handler = self._step_handlers[step_action]
        
        try:
            # Execute handler with timeout
            result = await asyncio.wait_for(
                handler(step_parameters, context),
                timeout=timeout
            )
            return result
            
        except asyncio.TimeoutError:
            error_msg = f"Workflow step timeout: {step_config['name']}"
            self.logger.error(error_msg)
            return {"success": False, "error": error_msg}
        except Exception as e:
            self.logger.error(f"Workflow step execution failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _evaluate_step_conditions(self, step_config: Dict[str, Any], context: Dict[str, Any]) -> bool:
        """Evaluate step execution conditions"""
        conditions = step_config.get("conditions", [])
        
        if not conditions:
            return True
        
        for condition in conditions:
            condition_type = condition.get("type")
            condition_value = condition.get("value")
            
            if not await self._evaluate_single_condition(condition_type, condition_value, context):
                return False
        
        return True
    
    async def _evaluate_single_condition(self, condition_type: str, condition_value: Any, context: Dict[str, Any]) -> bool:
        """Evaluate a single condition"""
        try:
            if condition_type == "session_has_data":
                return condition_value in context.get("session_data", {})
            
            elif condition_type == "workflow_has_output":
                return condition_value in context.get("workflow_output", {})
            
            elif condition_type == "domain_matches":
                session_domain = context.get("domain")
                return session_domain == condition_value
            
            elif condition_type == "intent_matches":
                current_intent = context.get("current_intent")
                return current_intent == condition_value
            
            elif condition_type == "custom_evaluation":
                # For custom conditions, expect a callable or complex logic
                return await self._evaluate_custom_condition(condition_value, context)
            
            else:
                self.logger.warning(f"Unknown condition type: {condition_type}")
                return True
                
        except Exception as e:
            self.logger.error(f"Condition evaluation failed: {str(e)}")
            return False
    
    async def _evaluate_custom_condition(self, condition_config: Dict[str, Any], context: Dict[str, Any]) -> bool:
        """Evaluate custom condition"""
        # This would be implemented based on your custom condition logic
        # For now, return True to allow execution
        return True
    
    def _find_step_index(self, steps: List[Dict[str, Any]], step_name: str) -> int:
        """Find index of step by name"""
        for i, step in enumerate(steps):
            if step["name"] == step_name:
                return i
        return -1
    
    # Core Step Handlers
    async def _handle_send_message(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle send message step"""
        try:
            message_template = parameters.get("message_template", "")
            message_data = parameters.get("message_data", {})
            
            # Render message template with data
            message = await self._render_template(message_template, {**context, **message_data})
            
            # In a real implementation, this would send the message via appropriate channel
            self.logger.info(f"Workflow message: {message}")
            
            return {
                "success": True,
                "output": {
                    "last_message": message
                }
            }
            
        except Exception as e:
            self.logger.error(f"Send message handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_collect_input(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle collect input step"""
        try:
            input_key = parameters.get("input_key")
            prompt = parameters.get("prompt", "Please provide input")
            validation_rules = parameters.get("validation_rules", {})
            
            # In a real implementation, this would collect input from user
            # For now, simulate input collection
            self.logger.info(f"Collecting input for {input_key}: {prompt}")
            
            # Simulate collected input (would come from user in real scenario)
            collected_input = parameters.get("mock_input", "user_provided_value")
            
            # Validate input if rules provided
            if validation_rules:
                validation_result = await self._validate_input(collected_input, validation_rules)
                if not validation_result["valid"]:
                    return {
                        "success": False,
                        "error": f"Input validation failed: {', '.join(validation_result['errors'])}"
                    }
            
            return {
                "success": True,
                "output": {
                    input_key: collected_input
                }
            }
            
        except Exception as e:
            self.logger.error(f"Collect input handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_execute_tool(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle execute tool step"""
        try:
            from orchestration.tool_registry import ToolRegistry
            
            tool_name = parameters.get("tool_name")
            tool_parameters = parameters.get("parameters", {})
            domain = context.get("domain", "general")
            
            if not tool_name:
                return {"success": False, "error": "Tool name not specified"}
            
            # Initialize tool registry and execute tool
            tool_registry = ToolRegistry(self.tenant_id)
            await tool_registry.initialize()
            
            tool_result = await tool_registry.execute_tool(tool_name, tool_parameters, domain)
            
            return {
                "success": tool_result.get("success", False),
                "output": {
                    f"tool_{tool_name}_result": tool_result
                },
                "error": tool_result.get("error")
            }
            
        except Exception as e:
            self.logger.error(f"Execute tool handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_validate_data(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle validate data step"""
        try:
            data_to_validate = parameters.get("data", {})
            validation_rules = parameters.get("rules", {})
            
            validation_result = await self._validate_data(data_to_validate, validation_rules)
            
            if not validation_result["valid"]:
                return {
                    "success": False,
                    "error": f"Data validation failed: {', '.join(validation_result['errors'])}",
                    "output": {
                        "validation_errors": validation_result["errors"]
                    }
                }
            
            return {
                "success": True,
                "output": {
                    "validation_passed": True
                }
            }
            
        except Exception as e:
            self.logger.error(f"Validate data handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_branch_condition(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle branch condition step"""
        try:
            condition = parameters.get("condition", {})
            true_branch = parameters.get("true_branch")
            false_branch = parameters.get("false_branch")
            
            condition_met = await self._evaluate_single_condition(
                condition.get("type"),
                condition.get("value"),
                context
            )
            
            next_step = true_branch if condition_met else false_branch
            
            return {
                "success": True,
                "next_step": next_step,
                "output": {
                    "branch_condition_met": condition_met,
                    "selected_branch": next_step
                }
            }
            
        except Exception as e:
            self.logger.error(f"Branch condition handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_update_session(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle update session step"""
        try:
            from business.managers.session_manager import SessionManager
            
            session_id = context.get("session_id")
            updates = parameters.get("updates", {})
            
            if not session_id:
                return {"success": False, "error": "Session ID not available in context"}
            
            session_manager = SessionManager()
            await session_manager.update_session_data(session_id, **updates)
            
            return {
                "success": True,
                "output": {
                    "session_updated": True
                }
            }
            
        except Exception as e:
            self.logger.error(f"Update session handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_call_external_api(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle call external API step"""
        try:
            from business.adapters.api_adapter import APIAdapter
            
            api_name = parameters.get("api_name")
            endpoint = parameters.get("endpoint")
            method = parameters.get("method", "GET")
            request_data = parameters.get("data", {})
            
            if not api_name or not endpoint:
                return {"success": False, "error": "API name and endpoint required"}
            
            api_adapter = APIAdapter(self.tenant_id)
            
            # Map method to adapter method
            method_mapping = {
                "GET": api_adapter.make_request,
                "POST": lambda url, **kwargs: api_adapter.make_request("POST", url, **kwargs),
                "PUT": lambda url, **kwargs: api_adapter.make_request("PUT", url, **kwargs),
                "DELETE": lambda url, **kwargs: api_adapter.make_request("DELETE", url, **kwargs)
            }
            
            if method not in method_mapping:
                return {"success": False, "error": f"Unsupported HTTP method: {method}"}
            
            # Get API configuration
            api_config = await ConfigLoader.get_api_config(api_name)
            base_url = api_config.get("base_url", "")
            full_url = f"{base_url}{endpoint}"
            
            # Make API request
            response = await method_mapping[method](
                full_url,
                json_data=request_data if method in ["POST", "PUT"] else None,
                api_name=api_name
            )
            
            return {
                "success": response.success,
                "output": {
                    f"api_{api_name}_response": response.data
                },
                "error": response.error
            }
            
        except Exception as e:
            self.logger.error(f"Call external API handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _handle_transform_data(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle transform data step"""
        try:
            input_data = parameters.get("input_data", {})
            transformation = parameters.get("transformation", {})
            output_key = parameters.get("output_key", "transformed_data")
            
            # Apply transformation
            transformed_data = await self._apply_transformation(input_data, transformation, context)
            
            return {
                "success": True,
                "output": {
                    output_key: transformed_data
                }
            }
            
        except Exception as e:
            self.logger.error(f"Transform data handler failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _render_template(self, template: str, data: Dict[str, Any]) -> str:
        """Render template with data"""
        try:
            # Simple template rendering - replace {key} with values
            rendered = template
            for key, value in data.items():
                placeholder = f"{{{key}}}"
                if placeholder in rendered:
                    rendered = rendered.replace(placeholder, str(value))
            return rendered
        except Exception as e:
            self.logger.error(f"Template rendering failed: {str(e)}")
            return template
    
    async def _validate_input(self, input_value: Any, rules: Dict[str, Any]) -> Dict[str, Any]:
        """Validate input against rules"""
        errors = []
        
        if rules.get("required") and not input_value:
            errors.append("Input is required")
        
        if rules.get("min_length") and len(str(input_value)) < rules["min_length"]:
            errors.append(f"Input must be at least {rules['min_length']} characters")
        
        if rules.get("max_length") and len(str(input_value)) > rules["max_length"]:
            errors.append(f"Input must be at most {rules['max_length']} characters")
        
        if rules.get("pattern"):
            import re
            if not re.match(rules["pattern"], str(input_value)):
                errors.append("Input format is invalid")
        
        return {"valid": len(errors) == 0, "errors": errors}
    
    async def _validate_data(self, data: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
        """Validate data against rules"""
        errors = []
        
        for field, field_rules in rules.items():
            if field_rules.get("required") and field not in data:
                errors.append(f"Field {field} is required")
                continue
            
            if field in data:
                field_value = data[field]
                field_errors = await self._validate_input(field_value, field_rules)
                errors.extend([f"{field}: {error}" for error in field_errors["errors"]])
        
        return {"valid": len(errors) == 0, "errors": errors}
    
    async def _apply_transformation(self, input_data: Any, transformation: Dict[str, Any], context: Dict[str, Any]) -> Any:
        """Apply data transformation"""
        transformation_type = transformation.get("type")
        
        if transformation_type == "map_values":
            mapping = transformation.get("mapping", {})
            return mapping.get(input_data, input_data)
        
        elif transformation_type == "extract_field":
            field_path = transformation.get("field_path", "")
            return self._get_nested_value(input_data, field_path)
        
        elif transformation_type == "format_string":
            template = transformation.get("template", "")
            return await self._render_template(template, {**context, "input": input_data})
        
        else:
            # Default: return input as-is
            return input_data
    
    def _get_nested_value(self, data: Any, path: str) -> Any:
        """Get nested value from dictionary using dot notation"""
        if not path:
            return data
        
        keys = path.split(".")
        current = data
        
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None
        
        return current
    
    async def get_available_workflows(self, domain: str = None) -> List[Dict[str, Any]]:
        """Get available workflows for domain"""
        await self.initialize()
        
        workflows = []
        for workflow_id, workflow_config in self._workflows.items():
            if domain and workflow_config.get("domain") != domain:
                continue
            
            workflows.append({
                "workflow_id": workflow_id,
                "name": workflow_config.get("name", workflow_id),
                "description": workflow_config.get("description", ""),
                "domain": workflow_config.get("domain"),
                "steps_count": len(workflow_config.get("steps", [])),
                "source": workflow_config.get("source")
            })
        
        return workflows
    
    async def create_custom_workflow(self, workflow_config: Dict[str, Any]) -> str:
        """Create a custom workflow"""
        try:
            workflow_id = workflow_config.get("workflow_id")
            if not workflow_id:
                workflow_id = f"custom_{len(self._workflows) + 1}"
            
            # Validate workflow configuration
            validation_result = await self._validate_workflow_config(workflow_config)
            if not validation_result["valid"]:
                raise ServiceError(f"Workflow validation failed: {', '.join(validation_result['errors'])}")
            
            # Store in database
            await self._store_workflow_in_db(workflow_id, workflow_config)
            
            # Add to in-memory cache
            self._workflows[workflow_id] = {
                **workflow_config,
                "source": "database",
                "version": "1.0.0"
            }
            
            return workflow_id
            
        except Exception as e:
            self.logger.error(f"Failed to create custom workflow: {str(e)}")
            raise ServiceError(f"Workflow creation failed: {str(e)}")
    
    async def _validate_workflow_config(self, workflow_config: Dict[str, Any]) -> Dict[str, Any]:
        """Validate workflow configuration"""
        errors = []
        
        if not workflow_config.get("name"):
            errors.append("Workflow name is required")
        
        if not workflow_config.get("steps") or not isinstance(workflow_config["steps"], list):
            errors.append("Workflow must have steps defined as a list")
        
        # Validate individual steps
        for i, step in enumerate(workflow_config.get("steps", [])):
            if not step.get("name"):
                errors.append(f"Step {i}: name is required")
            if not step.get("action"):
                errors.append(f"Step {i}: action is required")
            if step.get("action") not in self._step_handlers:
                errors.append(f"Step {i}: unknown action '{step.get('action')}'")
        
        return {"valid": len(errors) == 0, "errors": errors}
    
    async def _store_workflow_in_db(self, workflow_id: str, workflow_config: Dict[str, Any]):
        """Store workflow configuration in database"""
        try:
            postgres = await PostgresStore.get_instance()
            
            async with postgres.get_session() as session:
                from sqlalchemy import text
                
                await session.execute(
                    text("""
                        INSERT INTO workflow_configs 
                        (workflow_id, tenant_id, workflow_name, workflow_config, domain, is_active, version)
                        VALUES 
                        (:workflow_id, :tenant_id, :workflow_name, :workflow_config, :domain, true, '1.0.0')
                        ON CONFLICT (workflow_id) 
                        DO UPDATE SET 
                        workflow_name = EXCLUDED.workflow_name,
                        workflow_config = EXCLUDED.workflow_config,
                        domain = EXCLUDED.domain,
                        updated_at = NOW()
                    """),
                    {
                        "workflow_id": workflow_id,
                        "tenant_id": self.tenant_id,
                        "workflow_name": workflow_config.get("name", workflow_id),
                        "workflow_config": workflow_config,
                        "domain": workflow_config.get("domain", "general")
                    }
                )
                await session.commit()
                
        except Exception as e:
            self.logger.error(f"Failed to store workflow in DB: {str(e)}")
            raise ServiceError(f"Workflow storage failed: {str(e)}")