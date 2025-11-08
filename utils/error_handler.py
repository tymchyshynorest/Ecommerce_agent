import logging
import traceback
from typing import Optional, Dict, Any, Type
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
import uuid
from datetime import datetime


logger = logging.getLogger(__name__)


class ServiceError(Exception):
    """Base exception for service layer errors"""
    
    def __init__(self, 
                 message: str, 
                 code: str = "SERVICE_ERROR",
                 details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        self.message = message
        self.code = code
        self.details = details or {}
        self.original_error = original_error
        self.error_id = str(uuid.uuid4())
        self.timestamp = datetime.utcnow().isoformat()
        
        # Log the error
        self._log_error()
        
        super().__init__(self.message)
    
    def _log_error(self):
        """Log error with context"""
        log_context = {
            "error_id": self.error_id,
            "code": self.code,
            "details": self.details,
            "timestamp": self.timestamp
        }
        
        if self.original_error:
            log_context["original_error"] = str(self.original_error)
            logger.error(f"{self.code}: {self.message}", extra=log_context, exc_info=True)
        else:
            logger.error(f"{self.code}: {self.message}", extra=log_context)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert error to dictionary for API response"""
        error_response = {
            "error": self.code,
            "message": self.message,
            "error_id": self.error_id,
            "timestamp": self.timestamp
        }
        
        # Include details if present
        if self.details:
            error_response["details"] = self.details
        
        return error_response


class DatabaseError(ServiceError):
    """Database operation errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "DATABASE_ERROR", details, original_error)


class ValidationError(ServiceError):
    """Data validation errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "VALIDATION_ERROR", details, original_error)


class AuthenticationError(ServiceError):
    """Authentication and authorization errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "AUTHENTICATION_ERROR", details, original_error)


class ConfigurationError(ServiceError):
    """Configuration related errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "CONFIGURATION_ERROR", details, original_error)


class ExternalServiceError(ServiceError):
    """External service integration errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "EXTERNAL_SERVICE_ERROR", details, original_error)


class ResourceNotFoundError(ServiceError):
    """Resource not found errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "RESOURCE_NOT_FOUND", details, original_error)


class RateLimitError(ServiceError):
    """Rate limiting errors"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None,
                 original_error: Optional[Exception] = None):
        super().__init__(message, "RATE_LIMIT_EXCEEDED", details, original_error)


async def global_exception_handler(request, exc: Exception) -> JSONResponse:
    """
    Global exception handler for the application
    
    Args:
        request: FastAPI request object
        exc: Exception that was raised
        
    Returns:
        JSONResponse with error details
    """
    # Generate error ID for tracking
    error_id = str(uuid.uuid4())
    
    # Handle ServiceError exceptions
    if isinstance(exc, ServiceError):
        logger.warning(f"Service error handled: {exc.code}", extra={
            "error_id": error_id,
            "error_code": exc.code,
            "details": exc.details
        })
        
        # Map service errors to appropriate HTTP status codes
        status_code = _map_error_to_status_code(exc)
        
        return JSONResponse(
            status_code=status_code,
            content=exc.to_dict()
        )
    
    # Handle HTTP exceptions from FastAPI
    elif isinstance(exc, HTTPException):
        logger.warning(f"HTTP exception: {exc.status_code} - {exc.detail}", extra={
            "error_id": error_id,
            "status_code": exc.status_code
        })
        
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "HTTP_ERROR",
                "message": str(exc.detail),
                "error_id": error_id,
                "timestamp": datetime.utcnow().isoformat()
            }
        )
    
    # Handle unexpected exceptions
    else:
        # Log full stack trace for unexpected errors
        logger.error(f"Unexpected error: {str(exc)}", extra={
            "error_id": error_id,
            "stack_trace": traceback.format_exc()
        }, exc_info=True)
        
        # Don't expose internal details in production
        error_message = "An unexpected error occurred"
        
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "INTERNAL_ERROR",
                "message": error_message,
                "error_id": error_id,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


def _map_error_to_status_code(error: ServiceError) -> int:
    """
    Map service error to appropriate HTTP status code
    
    Args:
        error: ServiceError instance
        
    Returns:
        HTTP status code
    """
    error_mapping = {
        "VALIDATION_ERROR": status.HTTP_400_BAD_REQUEST,
        "AUTHENTICATION_ERROR": status.HTTP_401_UNAUTHORIZED,
        "RESOURCE_NOT_FOUND": status.HTTP_404_NOT_FOUND,
        "RATE_LIMIT_EXCEEDED": status.HTTP_429_TOO_MANY_REQUESTS,
        "DATABASE_ERROR": status.HTTP_503_SERVICE_UNAVAILABLE,
        "EXTERNAL_SERVICE_ERROR": status.HTTP_502_BAD_GATEWAY,
        "CONFIGURATION_ERROR": status.HTTP_500_INTERNAL_SERVER_ERROR,
    }
    
    return error_mapping.get(error.code, status.HTTP_500_INTERNAL_SERVER_ERROR)


def handle_async_errors(func):
    """
    Decorator to handle errors in async functions
    
    Args:
        func: Async function to wrap
        
    Returns:
        Wrapped function with error handling
    """
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except ServiceError:
            # Re-raise ServiceError to be handled by global handler
            raise
        except Exception as e:
            # Wrap unexpected errors in ServiceError
            raise ServiceError(
                message="Operation failed",
                code="UNEXPECTED_ERROR",
                original_error=e
            )
    
    return wrapper


class ErrorContext:
    """
    Context manager for error handling with additional context
    """
    
    def __init__(self, operation: str, context: Optional[Dict[str, Any]] = None):
        self.operation = operation
        self.context = context or {}
        self.error_id = str(uuid.uuid4())
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val is not None:
            # Log error with context
            log_context = {
                "error_id": self.error_id,
                "operation": self.operation,
                "context": self.context
            }
            
            if isinstance(exc_val, ServiceError):
                logger.error(f"Error in {self.operation}", extra=log_context)
            else:
                logger.error(f"Unexpected error in {self.operation}", 
                           extra=log_context, exc_info=True)
        
        # Don't suppress exceptions
        return False


async def safe_execute_async(operation: str, coroutine, 
                           context: Optional[Dict[str, Any]] = None,
                           default_return: Any = None):
    """
    Safely execute an async coroutine with error handling
    
    Args:
        operation: Description of the operation for logging
        coroutine: Async coroutine to execute
        context: Additional context for error logging
        default_return: Value to return if operation fails
        
    Returns:
        Result of coroutine or default_return on error
    """
    try:
        return await coroutine
    except Exception as e:
        error_id = str(uuid.uuid4())
        logger.error(f"Failed to execute {operation}", extra={
            "error_id": error_id,
            "context": context or {},
            "error": str(e)
        }, exc_info=True)
        
        return default_return