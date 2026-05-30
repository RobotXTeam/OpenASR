"""
Vosk ASR Provider (stub).

Offline speech recognition toolkit. Lightweight, supports many languages.
Install: pip3 install vosk
Download models from: https://alphacephei.com/vosk/models
"""

import logging
from typing import Optional
from .base import BaseASRProvider, ASRResult

logger = logging.getLogger(__name__)


class VoskProvider(BaseASRProvider):
    def __init__(self):
        self._model = None
        self._model_name = None

    @property
    def name(self) -> str: return 'vosk'
    @property
    def display_name(self) -> str: return 'Vosk'
    @property
    def available_models(self) -> list[str]:
        return ['vosk-model-small-cn-0.22', 'vosk-model-cn-0.22', 'vosk-model-small-en-us-0.15']
    @property
    def current_model(self) -> str: return self._model_name or ''

    def initialize(self, model_name: Optional[str] = None, **kwargs) -> bool:
        try:
            from vosk import Model
        except ImportError:
            logger.error("vosk not installed. Run: pip3 install vosk")
            return False
        import os
        model_path = model_name or os.path.expanduser('~/.local/share/speech2text/models/vosk-model-small-cn-0.22')
        try:
            self._model = Model(model_path)
            self._model_name = os.path.basename(model_path)
            return True
        except Exception as e:
            logger.error(f"Failed to load vosk model: {e}")
            return False

    def transcribe(self, audio_data: bytes, sample_rate: int = 16000, language: Optional[str] = None) -> ASRResult:
        if not self.is_ready():
            return ASRResult(text='', error="Provider not initialized")
        import time, json
        from vosk import KaldiRecognizer
        start = time.time()
        try:
            rec = KaldiRecognizer(self._model, sample_rate)
            rec.AcceptWaveform(audio_data)
            result = json.loads(rec.FinalResult())
            return ASRResult(text=result.get('text', ''), processing_time_seconds=time.time()-start)
        except Exception as e:
            return ASRResult(text='', error=str(e))

    def is_ready(self) -> bool: return self._model is not None
    def cleanup(self) -> None:
        if self._model: del self._model; self._model = None; self._model_name = None

PROVIDER_CLASS = VoskProvider
