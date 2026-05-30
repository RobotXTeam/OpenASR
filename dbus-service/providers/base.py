"""
Base ASR Provider interface.

All ASR providers must inherit from BaseASRProvider and implement
the required methods. This ensures a consistent interface for the
D-Bus service regardless of the underlying ASR engine.
"""

import abc
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ASRResult:
    """Result from an ASR transcription."""
    text: str
    language: str = "unknown"
    duration_seconds: float = 0.0
    processing_time_seconds: float = 0.0
    confidence: float = 0.0
    segments: list = field(default_factory=list)
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        return self.error is None and len(self.text.strip()) > 0


class BaseASRProvider(abc.ABC):
    """
    Abstract base class for ASR providers.

    To add a new provider:
    1. Create a new file in the providers/ directory
    2. Inherit from BaseASRProvider
    3. Implement all abstract methods
    4. Register in registry.py
    """

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Unique provider name (e.g., 'faster-whisper', 'vosk', 'whisper-cpp')."""
        ...

    @property
    @abc.abstractmethod
    def display_name(self) -> str:
        """Human-readable provider name."""
        ...

    @property
    @abc.abstractmethod
    def available_models(self) -> list[str]:
        """List of available model names for this provider."""
        ...

    @property
    @abc.abstractmethod
    def current_model(self) -> str:
        """Currently loaded model name."""
        ...

    @abc.abstractmethod
    def initialize(self, model_name: Optional[str] = None, **kwargs) -> bool:
        """
        Initialize the provider and load the specified model.

        Args:
            model_name: Model to load. If None, use default/recommended model.
            **kwargs: Provider-specific configuration.

        Returns:
            True if initialization succeeded, False otherwise.
        """
        ...

    @abc.abstractmethod
    def transcribe(self, audio_data: bytes, sample_rate: int = 16000,
                   language: Optional[str] = None) -> ASRResult:
        """
        Transcribe audio data to text.

        Args:
            audio_data: Raw PCM audio bytes (16-bit signed, mono).
            sample_rate: Audio sample rate in Hz.
            language: Hint for language detection. None for auto-detect.

        Returns:
            ASRResult with transcription or error.
        """
        ...

    @abc.abstractmethod
    def is_ready(self) -> bool:
        """Check if the provider is initialized and ready to transcribe."""
        ...

    @abc.abstractmethod
    def cleanup(self) -> None:
        """Release resources (unload model, free memory)."""
        ...

    def switch_model(self, model_name: str) -> bool:
        """
        Switch to a different model. Default implementation re-initializes.

        Args:
            model_name: Name of the model to switch to.

        Returns:
            True if switch succeeded.
        """
        self.cleanup()
        return self.initialize(model_name=model_name)

    def get_info(self) -> dict:
        """Get provider information for diagnostics."""
        return {
            'name': self.name,
            'display_name': self.display_name,
            'current_model': self.current_model,
            'available_models': self.available_models,
            'is_ready': self.is_ready(),
        }
