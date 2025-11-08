import logging
import os
from typing import Optional
import httpx
from openai import AsyncOpenAI
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


class STTService:
    """Speech-to-Text Service"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self.client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    async def transcribe_audio(self, audio_data: bytes, language: str = "en") -> str:
        """Transcribe audio data to text using OpenAI Whisper"""
        try:
            self.logger.info(f"Transcribing audio for tenant {self.tenant_id}")
            
            # Use OpenAI Whisper for transcription
            transcription = await self.client.audio.transcriptions.create(
                model="whisper-1",
                file=("audio.wav", audio_data),
                language=language,
                response_format="text"
            )
            
            self.logger.info(f"Transcription completed: {transcription[:100]}...")
            return transcription
            
        except Exception as e:
            self.logger.error(f"STT transcription failed: {str(e)}")
            # Fallback to mock for development if no API key
            if not os.getenv("OPENAI_API_KEY"):
                self.logger.warning("Using mock transcription - set OPENAI_API_KEY for real transcription")
                return "This is a mock transcription of the audio input. Please set OPENAI_API_KEY for real transcription."
            raise ServiceError(f"Speech-to-text conversion failed: {str(e)}")