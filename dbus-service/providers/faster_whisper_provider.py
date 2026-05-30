"""
Faster-Whisper ASR Provider.

Uses ctranslate2 for fast CPU inference. Supports quantized models
for reduced memory usage. This is the default recommended provider.
"""

import logging
import time
import io
import struct
from typing import Optional

from .base import BaseASRProvider, ASRResult

logger = logging.getLogger(__name__)

# Recommended models in order of quality/speed tradeoff
RECOMMENDED_MODELS = [
    'large-v3',      # Best quality, ~3GB VRAM/RAM
    'medium',         # Good quality, ~1.5GB
    'small',          # Decent quality, ~500MB
    'base',           # Fast, ~150MB
    'tiny',           # Fastest, ~75MB
]

# Default model - balanced for CPU usage
DEFAULT_MODEL = 'small'

# Language hints for Chinese
CHINESE_LANGUAGE_HINT = 'zh'


class FasterWhisperProvider(BaseASRProvider):
    """Faster-Whisper provider using ctranslate2."""

    def __init__(self):
        self._model = None
        self._model_name = None
        self._device = 'cpu'
        self._compute_type = 'int8'  # int8 quantization for CPU
        self._beam_size = 5

    @property
    def name(self) -> str:
        return 'faster-whisper'

    @property
    def display_name(self) -> str:
        return 'Faster-Whisper (CTranslate2)'

    @property
    def available_models(self) -> list[str]:
        return RECOMMENDED_MODELS.copy()

    @property
    def current_model(self) -> str:
        return self._model_name or ''

    def initialize(self, model_name: Optional[str] = None, **kwargs) -> bool:
        """Initialize faster-whisper with the specified model."""
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            logger.error("faster-whisper not installed. Run: pip3 install faster-whisper")
            return False

        model = model_name or DEFAULT_MODEL
        device = kwargs.get('device', self._device)
        compute_type = kwargs.get('compute_type', self._compute_type)

        # Auto-detect GPU availability
        if device == 'auto':
            try:
                import ctranslate2
                if ctranslate2.get_cuda_device_count() > 0:
                    device = 'cuda'
                    compute_type = 'float16'
                else:
                    device = 'cpu'
                    compute_type = 'int8'
            except Exception:
                device = 'cpu'
                compute_type = 'int8'

        logger.info(f"Loading Faster-Whisper model: {model} (device={device}, compute={compute_type})")
        start_time = time.time()

        try:
            self._model = WhisperModel(
                model,
                device=device,
                compute_type=compute_type,
            )
            self._model_name = model
            self._device = device
            self._compute_type = compute_type

            elapsed = time.time() - start_time
            logger.info(f"Model loaded in {elapsed:.1f}s: {model} on {device}")
            return True

        except Exception as e:
            logger.error(f"Failed to load model {model}: {e}")
            self._model = None
            self._model_name = None
            return False

    def transcribe(self, audio_data: bytes, sample_rate: int = 16000,
                   language: Optional[str] = None) -> ASRResult:
        """Transcribe audio using faster-whisper."""
        if not self.is_ready():
            return ASRResult(text='', error="Provider not initialized")

        start_time = time.time()

        try:
            import numpy as np

            # Convert raw PCM bytes to float32 array
            # Input is 16-bit signed PCM, mono
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0

            if len(audio_array) == 0:
                return ASRResult(text='', error="Empty audio data")

            # Transcribe
            lang = language or CHINESE_LANGUAGE_HINT
            segments, info = self._model.transcribe(
                audio_array,
                beam_size=self._beam_size,
                language=lang,
                vad_filter=True,  # Filter out silence
                vad_parameters=dict(
                    min_silence_duration_ms=500,
                    speech_pad_ms=200,
                ),
            )

            # Collect segments
            segment_list = []
            text_parts = []
            for segment in segments:
                text_parts.append(segment.text.strip())
                segment_list.append({
                    'start': segment.start,
                    'end': segment.end,
                    'text': segment.text.strip(),
                    'avg_logprob': segment.avg_logprob,
                    'no_speech_prob': segment.no_speech_prob,
                })

            full_text = ' '.join(text_parts)
            processing_time = time.time() - start_time
            duration = info.duration if hasattr(info, 'duration') else len(audio_array) / sample_rate

            logger.info(f"Transcribed {duration:.1f}s audio in {processing_time:.2f}s: '{full_text[:80]}...'")

            return ASRResult(
                text=full_text,
                language=info.language if hasattr(info, 'language') else lang,
                duration_seconds=duration,
                processing_time_seconds=processing_time,
                confidence=info.language_probability if hasattr(info, 'language_probability') else 0.0,
                segments=segment_list,
            )

        except Exception as e:
            logger.error(f"Transcription failed: {e}", exc_info=True)
            return ASRResult(text='', error=str(e))

    def is_ready(self) -> bool:
        return self._model is not None

    def cleanup(self) -> None:
        """Release model resources."""
        if self._model is not None:
            del self._model
            self._model = None
            self._model_name = None
            logger.info("Faster-Whisper model released")

            # Try to free GPU memory if applicable
            try:
                import gc
                gc.collect()
            except Exception:
                pass


# Export the provider class for the registry
PROVIDER_CLASS = FasterWhisperProvider
