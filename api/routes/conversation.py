from fastapi import APIRouter, Depends, HTTPException, status
from typing import Optional

from api.validators.schemas import (
    ConversationRequest, 
    ConversationResponse,
    VoiceInput,
    VoiceOutput
)
from orchestration.pipeline_orchestrator import PipelineOrchestrator
from business.managers.session_manager import SessionManager
from api.middleware.auth import get_current_tenant


router = APIRouter()


@router.post("/start", response_model=ConversationResponse)
async def start_conversation(
    request: ConversationRequest,
    tenant_id: str = Depends(get_current_tenant)
):
    """Start a new conversation session"""
    try:
        session_manager = SessionManager()
        session = await session_manager.create_session(
            tenant_id=tenant_id,
            domain=request.domain,
            user_id=request.user_id
        )
        
        orchestrator = PipelineOrchestrator(tenant_id, session.session_id)
        response = await orchestrator.process_input(request.input_text)
        
        return ConversationResponse(
            session_id=session.session_id,
            response=response.text,
            audio_output=response.audio_data,
            should_continue=True
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start conversation: {str(e)}"
        )


@router.post("/voice-input", response_model=ConversationResponse)
async def process_voice_input(
    voice_input: VoiceInput,
    session_id: str,
    tenant_id: str = Depends(get_current_tenant)
):
    """Process voice input and return voice response"""
    try:
        orchestrator = PipelineOrchestrator(tenant_id, session_id)
        response = await orchestrator.process_voice_input(voice_input.audio_data)
        
        return ConversationResponse(
            session_id=session_id,
            response=response.text,
            audio_output=response.audio_data,
            should_continue=response.should_continue
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process voice input: {str(e)}"
        )