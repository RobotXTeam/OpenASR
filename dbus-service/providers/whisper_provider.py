"""
OpenAI Whisper ASR Provider (stub).

Placeholder for the original OpenAI Whisper implementation.
Requires torch + whisper package.

Install: pip3 install openai-whisper
"""

import logging
from typing import Optional

from .base import BaseASRProvider, ASRResult

logger = logging.getLogger(__name__)


class WhisperProvider(BaseASRProvider):
    """OpenAI Whisper provider (requires PyTorch)."""

    def __init__(self):
        self._model = None
        self._model_name = None

    @property
    def name(self) -> str:
        return 'whisper'

    @property
    def display_name(self) -> str:
        return 'OpenAI Whisper'

    @property
    def available_models(self) -> list[str]:
        return ['tiny', 'base', 'small', 'medium', 'large', 'large-v2', 'large-v3']

    @property
    def current_model(self) -> str:
        return self._model_name or ''

    def initialize(self, model_name: Optional[str] = None, **kwargs) -> bool:
        try:
            import whisper
        except ImportError:
            logger.error("openai-whisper not installed. Run: pip3 install openai-whisper")
            return False

        model = model_name or 'small'
        try:
            self._model = whisper.load_model(model)
            self._model_name = model
            logger.info(f"Loaded OpenAI Whisper model: {model}")
            return True
        except Exception as e:
            logger.error(f"Failed to load whisper model: {e}")
            return False

    def transcribe(self, audio_data: bytes, sample_rate: int = 16000,
                   language: Optional[str] = None) -> ASRResult:
        if not self.is_ready():
            return ASRResult(text='', error="Provider not initialized")

        import time
        start = time.time()
        try:
            import numpy as np
            import whisper

            audio = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            options = {}
            if language:
                options['language'] = language

            result = self._model.transcribe(audio, **options)
            elapsed = time.time() - start

            return ASRResult(
                text=result['text'].strip(),
                language=result.get('language', 'unknown'),
                duration_seconds=len(audio) / sample_rate,
                processing_time_seconds=elapsed,
            )
        except Exception as e:
            return ASRResult(text='', error=str(e))

    def is_ready(self) -> bool:
        return self._model is not None

    def cleanup(self) -> None:
        if self._model:
            del self._model
            self._model = None
            self._model_name = None


PROVIDER_CLASS = WhisperProvider
