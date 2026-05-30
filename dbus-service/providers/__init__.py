"""
ASR Provider abstraction layer.

Each provider implements the BaseASRProvider interface.
New providers can be added by:
1. Creating a new file in this directory
2. Implementing BaseASRProvider
3. Registering in the provider registry
"""

from .base import BaseASRProvider, ASRResult
from .registry import ProviderRegistry

__all__ = ['BaseASRProvider', 'ASRResult', 'ProviderRegistry']
