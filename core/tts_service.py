import logging
import os
from typing import Optional
import httpx
from openai import AsyncOpenAI
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class TTSService:
    """Text-to-Speech Service"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self.client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    async def synthesize_speech(self, text: str, voice: str = "alloy", 
                              speed: float = 1.0) -> bytes:
        """Convert text to speech audio using OpenAI TTS"""
        try:
            self.logger.info(f"Synthesizing speech for tenant {self.tenant_id}")
            
            # Use OpenAI TTS API
            response = await self.client.audio.speech.create(
                model="tts-1",
                voice=voice,
                input=text,
                speed=speed
            )
            
            audio_data = await response.read()
            self.logger.info(f"TTS synthesis completed: {len(audio_data)} bytes")
            return audio_data
            
        except Exception as e:
            self.logger.error(f"TTS synthesis failed: {str(e)}")
            # Fallback to mock for development if no API key
            if not os.getenv("OPENAI_API_KEY"):
                self.logger.warning("Using mock TTS - set OPENAI_API_KEY for real synthesis")
                return b"mock_audio_data_placeholder"
            raise ServiceError(f"Text-to-speech synthesis failed: {str(e)}")
    
    async def get_available_voices(self) -> list:
        """Get available TTS voices"""
        return [
            {"id": "alloy", "name": "Alloy", "description": "Balanced voice"},
            {"id": "echo", "name": "Echo", "description": "Warm voice"},
            {"id": "fable", "name": "Fable", "description": "Expressive voice"},
            {"id": "onyx", "name": "Onyx", "description": "Deep voice"},
            {"id": "nova", "name": "Nova", "description": "Bright voice"},
            {"id": "shimmer", "name": "Shimmer", "description": "Soft voice"}
        ]