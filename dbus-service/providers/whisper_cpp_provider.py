"""
whisper.cpp ASR Provider (stub).

Placeholder for whisper.cpp Python bindings.
Install: pip3 install pywhispercpp
"""

import logging
from typing import Optional
from .base import BaseASRProvider, ASRResult

logger = logging.getLogger(__name__)


class WhisperCppProvider(BaseASRProvider):
    def __init__(self):
        self._model = None
        self._model_name = None

    @property
    def name(self) -> str: return 'whisper-cpp'
    @property
    def display_name(self) -> str: return 'whisper.cpp'
    @property
    def available_models(self) -> list[str]:
        return ['tiny', 'base', 'small', 'medium', 'large-v3']
    @property
    def current_model(self) -> str: return self._model_name or ''

    def initialize(self, model_name: Optional[str] = None, **kwargs) -> bool:
        try:
            import pywhispercpp.model as pwcpp_model
        except ImportError:
            logger.error("pywhispercpp not installed. Run: pip3 install pywhispercpp")
            return False
        model = model_name or 'small'
        try:
            self._model = pwcpp_model.Model(model)
            self._model_name = model
            return True
        except Exception as e:
            logger.error(f"Failed to load whisper.cpp model: {e}")
            return False

    def transcribe(self, audio_data: bytes, sample_rate: int = 16000, language: Optional[str] = None) -> ASRResult:
        if not self.is_ready():
            return ASRResult(text='', error="Provider not initialized")
        import time, numpy as np
        start = time.time()
        try:
            audio = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            segments = self._model.transcribe(audio, language=language or 'zh')
            text = ' '.join(s.text.strip() for s in segments)
            return ASRResult(text=text, language=language or 'zh', processing_time_seconds=time.time()-start)
        except Exception as e:
            return ASRResult(text='', error=str(e))

    def is_ready(self) -> bool: return self._model is not None
    def cleanup(self) -> None:
        if self._model: del self._model; self._model = None; self._model_name = None

PROVIDER_CLASS = WhisperCppProvider
