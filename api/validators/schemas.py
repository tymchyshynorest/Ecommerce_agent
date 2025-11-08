from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any, List
from enum import Enum


class DomainType(str, Enum):
    REAL_ESTATE = "real_estate"
    FOOD_DELIVERY = "food_delivery"
    HEALTHCARE = "healthcare"


class ConversationRequest(BaseModel):
    """Request model for starting a conversation"""
    input_text: str = Field(..., min_length=1, max_length=1000)
    domain: DomainType
    user_id: Optional[str] = Field(None, max_length=50)
    session_id: Optional[str] = Field(None, max_length=36)
    context: Optional[Dict[str, Any]] = Field(default_factory=dict)


class ConversationResponse(BaseModel):
    """Response model for conversation"""
    session_id: str
    response: str
    audio_output: Optional[bytes] = None
    should_continue: bool = True
    suggested_actions: Optional[List[str]] = Field(default_factory=list)


class VoiceInput(BaseModel):
    """Voice input model"""
    audio_data: bytes
    content_type: str = Field(default="audio/wav")
    language: str = Field(default="en-US")


class VoiceOutput(BaseModel):
    """Voice output model"""
    audio_data: bytes
    content_type: str = Field(default="audio/wav")
    duration_ms: int


class SessionCreateRequest(BaseModel):
    """Request model for creating a session"""
    domain: DomainType
    user_id: Optional[str] = Field(None, max_length=50)
    initial_context: Optional[Dict[str, Any]] = Field(default_factory=dict)


class SessionResponse(BaseModel):
    """Response model for session"""
    session_id: str
    status: str
    created_at: str
    current_step: Optional[str] = None
    extracted_data: Dict[str, Any] = Field(default_factory=dict)


class ToolExecutionRequest(BaseModel):
    """Request model for tool execution"""
    tool_name: str = Field(..., min_length=1, max_length=100)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    domain: DomainType


class ToolExecutionResponse(BaseModel):
    """Response model for tool execution"""
    success: bool
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    execution_time_ms: int


class HealthResponse(BaseModel):
    """Health check response model"""
    status: str
    checks: Dict[str, str]
    timestamp: str
    version: str = "1.0.0"


class ErrorResponse(BaseModel):
    """Error response model"""
    error: str
    message: str
    details: Optional[Dict[str, Any]] = None
    request_id: Optional[str] = None