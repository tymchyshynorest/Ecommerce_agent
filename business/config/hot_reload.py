import logging
import asyncio
from typing import Dict, Any, Callable, List
from pathlib import Path
import yaml
import json
from watchfiles import watch, Change
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class HotReloadManager:
    """Manages hot reloading of configuration files"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.config_path = Path("config")
        self.watchers: Dict[str, List[Callable]] = {}
        self._is_watching = False
        self._watch_task = None
    
    async def start_watching(self):
        """Start watching configuration files for changes"""
        if self._is_watching:
            return
        
        self._is_watching = True
        self._watch_task = asyncio.create_task(self._watch_files())
        logger.info("Hot reload manager started")
    
    async def stop_watching(self):
        """Stop watching configuration files"""
        self._is_watching = False
        if self._watch_task:
            self._watch_task.cancel()
            try:
                await self._watch_task
            except asyncio.CancelledError:
                pass
        logger.info("Hot reload manager stopped")
    
    def register_callback(self, config_type: str, callback: Callable):
        """Register a callback for configuration changes"""
        if config_type not in self.watchers:
            self.watchers[config_type] = []
        self.watchers[config_type].append(callback)
        logger.debug(f"Registered callback for {config_type}")
    
    def unregister_callback(self, config_type: str, callback: Callable):
        """Unregister a callback"""
        if config_type in self.watchers and callback in self.watchers[config_type]:
            self.watchers[config_type].remove(callback)
            logger.debug(f"Unregistered callback for {config_type}")
    
    async def _watch_files(self):
        """Watch files for changes and trigger callbacks"""
        try:
            async for changes in watch(self.config_path, recursive=True):
                for change_type, file_path in changes:
                    if change_type in [Change.added, Change.modified]:
                        await self._handle_file_change(Path(file_path))
        except Exception as e:
            logger.error(f"File watching error: {str(e)}")
    
    async def _handle_file_change(self, file_path: Path):
        """Handle file change event"""
        try:
            # Determine configuration type from file path
            config_type = self._get_config_type(file_path)
            if not config_type:
                return
            
            # Load the updated configuration
            new_config = await self._load_config_file(file_path)
            if new_config is None:
                return
            
            # Trigger callbacks
            if config_type in self.watchers:
                for callback in self.watchers[config_type]:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(config_type, file_path.name, new_config)
                        else:
                            callback(config_type, file_path.name, new_config)
                    except Exception as e:
                        logger.error(f"Callback error for {config_type}: {str(e)}")
            
            logger.info(f"Hot reloaded {config_type} from {file_path.name}")
            
        except Exception as e:
            logger.error(f"Error handling file change {file_path}: {str(e)}")
    
    def _get_config_type(self, file_path: Path) -> str:
        """Determine configuration type from file path"""
        relative_path = file_path.relative_to(self.config_path)
        
        if "domains" in relative_path.parts:
            domain_name = file_path.stem.replace("domain_", "")
            return f"domain_{domain_name}"
        elif "api_configs" in relative_path.parts:
            api_name = file_path.stem.replace("api_", "")
            return f"api_{api_name}"
        elif "tools" in relative_path.parts:
            return f"tools_{file_path.stem}"
        elif "prompts" in relative_path.parts:
            return f"prompts_{file_path.stem}"
        else:
            return ""
    
    async def _load_config_file(self, file_path: Path) -> Any:
        """Load configuration file based on extension"""
        try:
            if file_path.suffix == '.json':
                with open(file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            elif file_path.suffix in ['.yaml', '.yml']:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return yaml.safe_load(f)
            else:
                return None
        except Exception as e:
            logger.error(f"Failed to load config file {file_path}: {str(e)}")
            return None
    
    async def trigger_reload(self, config_type: str, file_name: str):
        """Manually trigger reload of a specific configuration"""
        file_path = self.config_path / self._get_file_path(config_type, file_name)
        if file_path.exists():
            await self._handle_file_change(file_path)
    
    def _get_file_path(self, config_type: str, file_name: str) -> Path:
        """Get file path from config type and file name"""
        if config_type.startswith("domain_"):
            return Path("domains") / file_name
        elif config_type.startswith("api_"):
            return Path("api_configs") / file_name
        elif config_type.startswith("tools_"):
            return Path("tools") / file_name
        elif config_type.startswith("prompts_"):
            return Path("prompts") / file_name
        else:
            return Path(file_name)


# Global instance
hot_reload_manager = HotReloadManager()