import logging
import logging.config
import json
import sys
import os
from typing import Dict, Any, Optional
from pythonjsonlogger import jsonlogger
from datetime import datetime


class JSONLogFormatter(jsonlogger.JsonFormatter):
    """Custom JSON log formatter with structured logging"""
    
    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]):
        """Add custom fields to log record"""
        super().add_fields(log_record, record, message_dict)
        
        # Add timestamp
        log_record['timestamp'] = datetime.utcnow().isoformat()
        
        # Add log level
        log_record['level'] = record.levelname
        
        # Add module and function information
        log_record['module'] = record.module
        log_record['function'] = record.funcName
        
        # Add process and thread information
        log_record['process_id'] = record.process
        log_record['thread_id'] = record.thread
        
        # Remove default fields we don't need
        log_record.pop('message', None)
        log_record.pop('asctime', None)


def setup_logging(level: str = "INFO", config_file: Optional[str] = None):
    """
    Setup structured JSON logging for the application
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        config_file: Optional path to logging configuration file
    """
    if config_file and os.path.exists(config_file):
        # Load logging configuration from file
        with open(config_file, 'r') as f:
            config = json.load(f)
        logging.config.dictConfig(config)
    else:
        # Default configuration
        log_level = getattr(logging, level.upper(), logging.INFO)
        
        # Create JSON formatter
        formatter = JSONLogFormatter(
            '%(timestamp)s %(level)s %(module)s %(function)s %(message)s'
        )
        
        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(log_level)
        
        # Remove existing handlers
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
        
        # Add console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)
        
        # Add file handler in production
        if os.getenv('ENVIRONMENT') == 'production':
            file_handler = logging.FileHandler('/var/log/voice-engine/app.log')
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """
    Get logger with given name
    
    Args:
        name: Logger name (usually __name__)
        
    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


class ContextLogger:
    """
    Logger wrapper that adds context to all log messages
    """
    
    def __init__(self, name: str, default_context: Optional[Dict[str, Any]] = None):
        self.logger = get_logger(name)
        self.default_context = default_context or {}
    
    def _merge_context(self, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Merge default context with provided extra context"""
        context = self.default_context.copy()
        if extra:
            context.update(extra)
        return context
    
    def debug(self, msg: str, extra: Optional[Dict[str, Any]] = None):
        """Log debug message with context"""
        self.logger.debug(msg, extra=self._merge_context(extra))
    
    def info(self, msg: str, extra: Optional[Dict[str, Any]] = None):
        """Log info message with context"""
        self.logger.info(msg, extra=self._merge_context(extra))
    
    def warning(self, msg: str, extra: Optional[Dict[str, Any]] = None):
        """Log warning message with context"""
        self.logger.warning(msg, extra=self._merge_context(extra))
    
    def error(self, msg: str, extra: Optional[Dict[str, Any]] = None):
        """Log error message with context"""
        self.logger.error(msg, extra=self._merge_context(extra))
    
    def critical(self, msg: str, extra: Optional[Dict[str, Any]] = None):
        """Log critical message with context"""
        self.logger.critical(msg, extra=self._merge_context(extra))
    
    def exception(self, msg: str, extra: Optional[Dict[str, Any]] = None):
        """Log exception with context and stack trace"""
        self.logger.exception(msg, extra=self._merge_context(extra))


# Module-level logger for utils
logger = ContextLogger(__name__)


def log_execution_time(func):
    """
    Decorator to log function execution time
    
    Args:
        func: Function to wrap
        
    Returns:
        Wrapped function with execution time logging
    """
    import time
    from functools import wraps
    
    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = await func(*args, **kwargs)
            return result
        finally:
            execution_time = time.time() - start_time
            logger.info(f"Function {func.__name__} executed", extra={
                "execution_time_ms": round(execution_time * 1000, 2),
                "function": func.__name__,
                "module": func.__module__
            })
    
    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = func(*args, **kwargs)
            return result
        finally:
            execution_time = time.time() - start_time
            logger.info(f"Function {func.__name__} executed", extra={
                "execution_time_ms": round(execution_time * 1000, 2),
                "function": func.__name__,
                "module": func.__module__
            })
    
    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    else:
        return sync_wrapper