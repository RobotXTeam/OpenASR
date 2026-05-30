"""
Provider registry for ASR backends.

New providers are registered here. The registry handles discovery,
instantiation, and switching between providers.
"""

import importlib
import logging
from typing import Optional

from .base import BaseASRProvider

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """Registry for ASR provider backends."""

    # Provider module paths - add new providers here
    _PROVIDER_MODULES = {
        'faster-whisper': 'providers.faster_whisper_provider',
        'whisper': 'providers.whisper_provider',
        'whisper-cpp': 'providers.whisper_cpp_provider',
        'vosk': 'providers.vosk_provider',
    }

    def __init__(self):
        self._providers: dict[str, type[BaseASRProvider]] = {}
        self._instances: dict[str, BaseASRProvider] = {}
        self._current_provider: Optional[str] = None
        self._discover_providers()

    def _discover_providers(self):
        """Discover and load available provider classes."""
        for name, module_path in self._PROVIDER_MODULES.items():
            try:
                module = importlib.import_module(module_path)
                provider_class = getattr(module, 'PROVIDER_CLASS', None)
                if provider_class and issubclass(provider_class, BaseASRProvider):
                    self._providers[name] = provider_class
                    logger.info(f"Discovered ASR provider: {name}")
                else:
                    logger.warning(f"Provider {name} has no valid PROVIDER_CLASS")
            except ImportError as e:
                logger.debug(f"Provider {name} not available: {e}")
            except Exception as e:
                logger.warning(f"Error loading provider {name}: {e}")

    @property
    def available_providers(self) -> list[str]:
        """List names of all available (loadable) providers."""
        return list(self._providers.keys())

    @property
    def current_provider_name(self) -> Optional[str]:
        return self._current_provider

    @property
    def current_provider(self) -> Optional[BaseASRProvider]:
        if self._current_provider:
            return self._instances.get(self._current_provider)
        return None

    def get_provider(self, name: str) -> Optional[BaseASRProvider]:
        """Get or create a provider instance by name."""
        if name not in self._providers:
            logger.error(f"Unknown provider: {name}")
            return None

        if name not in self._instances:
            try:
                self._instances[name] = self._providers[name]()
                logger.info(f"Created instance of provider: {name}")
            except Exception as e:
                logger.error(f"Failed to create provider {name}: {e}")
                return None

        return self._instances[name]

    def set_current_provider(self, name: str, model_name: Optional[str] = None) -> tuple[bool, str]:
        """
        Set the active provider, initializing it if needed.

        Returns:
            (success, message) tuple.
        """
        if name not in self._providers:
            return False, f"Unknown provider: {name}. Available: {self.available_providers}"

        provider = self.get_provider(name)
        if provider is None:
            return False, f"Failed to load provider: {name}"

        if not provider.is_ready():
            logger.info(f"Initializing provider {name} with model={model_name}")
            if not provider.initialize(model_name=model_name):
                return False, f"Failed to initialize provider: {name}"

        self._current_provider = name
        return True, f"Switched to provider: {name} (model: {provider.current_model})"

    def cleanup_all(self):
        """Cleanup all provider instances."""
        for name, instance in self._instances.items():
            try:
                instance.cleanup()
                logger.info(f"Cleaned up provider: {name}")
            except Exception as e:
                logger.warning(f"Error cleaning up provider {name}: {e}")
        self._instances.clear()
        self._current_provider = None
