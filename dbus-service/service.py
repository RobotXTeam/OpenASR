#!/usr/bin/python3.10
"""
Speech2Text D-Bus Service

Main service that:
- Exposes org.speech2text.Service on D-Bus session bus
- Manages audio recording lifecycle
- Delegates transcription to the active ASR provider
- Emits signals for state changes, results, and errors

Uses system Python 3.10 for gi/dbus bindings.
"""

import os
import sys
import signal
import logging
import threading
import time
from typing import Optional

# HuggingFace mirror for China network
os.environ.setdefault('HF_ENDPOINT', 'https://hf-mirror.com')

# D-Bus and GLib imports (system Python 3.10)
import dbus
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib

# Local imports
from audio_recorder import AudioRecorder
from text_injector import TextInjector
from providers import ProviderRegistry

# ---- Logging ----
LOG_DIR = os.path.expanduser('~/.local/share/speech2text/logs')
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, 'service.log')),
        logging.StreamHandler(sys.stderr),
    ]
)
logger = logging.getLogger('speech2text')

# ---- D-Bus constants ----
BUS_NAME = 'org.speech2text.Service'
OBJECT_PATH = '/org/speech2text/Service'
INTERFACE_NAME = 'org.speech2text.Service'

# ---- Service version ----
VERSION = '1.0.0'


class StateMachine:
    """Simple state machine for the service."""

    VALID_STATES = {'idle', 'recording', 'transcribing', 'error'}

    def __init__(self, on_change=None):
        self._state = 'idle'
        self._on_change = on_change
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    def transition(self, new_state: str) -> bool:
        with self._lock:
            old = self._state
            if new_state not in self.VALID_STATES:
                logger.error(f"Invalid state: {new_state}")
                return False
            if old == new_state:
                return True
            self._state = new_state
            logger.info(f"State: {old} -> {new_state}")
            if self._on_change:
                try:
                    self._on_change(old, new_state)
                except Exception as e:
                    logger.error(f"State change callback error: {e}")
            return True


class Speech2TextService(dbus.service.Object):
    """D-Bus service for Speech2Text."""

    def __init__(self, bus_name):
        super().__init__(bus_name, OBJECT_PATH)

        # State machine
        self._state = StateMachine(on_change=self._emit_state_changed)

        # Audio recorder
        self._recorder = AudioRecorder()
        if not self._recorder.is_available:
            logger.error("No audio backend available!")
        self._text_injector = TextInjector()

        # ASR provider registry
        self._registry = ProviderRegistry()

        # Auto-select default provider
        self._init_default_provider()

        # Transcription thread
        self._transcribe_thread = None
        self._cancel_transcription = False

        logger.info(f"Speech2Text Service v{VERSION} started")
        logger.info(f"Available providers: {self._registry.available_providers}")

    def _init_default_provider(self):
        """Initialize the default ASR provider."""
        providers = self._registry.available_providers
        if not providers:
            logger.error("No ASR providers available!")
            return

        # Prefer faster-whisper
        default = 'faster-whisper' if 'faster-whisper' in providers else providers[0]
        success, msg = self._registry.set_current_provider(default)
        if success:
            logger.info(f"Default provider: {msg}")
        else:
            logger.warning(f"Could not set default provider: {msg}")

    # ==================== D-Bus Methods ====================

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='bs')
    def ToggleRecording(self):
        """Toggle recording state."""
        state = self._state.state
        if state == 'idle':
            return self._do_start_recording()
        elif state == 'recording':
            return self._do_stop_recording()
        elif state == 'transcribing':
            return False, "Already transcribing, please wait"
        elif state == 'error':
            self._state.transition('idle')
            return self._do_start_recording()
        return False, f"Unknown state: {state}"

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='bs')
    def StartRecording(self):
        """Start recording."""
        if self._state.state != 'idle':
            return False, f"Cannot start: state is {self._state.state}"
        return self._do_start_recording()

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='bs')
    def StopRecording(self):
        """Stop recording and transcribe."""
        if self._state.state != 'recording':
            return False, f"Cannot stop: state is {self._state.state}"
        return self._do_stop_recording()

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='b')
    def CancelRecording(self):
        """Cancel recording without transcribing."""
        if self._state.state == 'recording':
            self._recorder.stop()
            self._state.transition('idle')
            return True
        if self._state.state == 'transcribing':
            self._cancel_transcription = True
            self._state.transition('idle')
            return True
        return False

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='s')
    def GetState(self):
        """Get current state."""
        return self._state.state

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='as')
    def ListProviders(self):
        """List available ASR providers."""
        return self._registry.available_providers

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='s')
    def GetProvider(self):
        """Get current provider name."""
        p = self._registry.current_provider
        return p.name if p else 'none'

    @dbus.service.method(INTERFACE_NAME, in_signature='s', out_signature='bs')
    def SetProvider(self, provider_name):
        """Switch ASR provider."""
        return self._registry.set_current_provider(provider_name)

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='as')
    def ListModels(self):
        """List models for current provider."""
        p = self._registry.current_provider
        return p.available_models if p else []

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='s')
    def GetModel(self):
        """Get current model name."""
        p = self._registry.current_provider
        return p.current_model if p else 'none'

    @dbus.service.method(INTERFACE_NAME, in_signature='s', out_signature='bs')
    def SetModel(self, model_name):
        """Switch model."""
        p = self._registry.current_provider
        if not p:
            return False, "No provider active"
        success = p.switch_model(model_name)
        return success, f"Model: {p.current_model}" if success else "Failed to switch model"

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='s')
    def GetVersion(self):
        return VERSION

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='b')
    def Ping(self):
        return True

    @dbus.service.method(INTERFACE_NAME, in_signature='', out_signature='d')
    def GetAudioLevel(self):
        """Get current recorder input level for the OSD meter."""
        try:
            return float(self._recorder.get_level())
        except Exception:
            return 0.0

    # ==================== D-Bus Signals ====================

    @dbus.service.signal(INTERFACE_NAME, signature='ss')
    def StateChanged(self, old_state, new_state):
        pass

    @dbus.service.signal(INTERFACE_NAME, signature='ssdd')
    def TranscriptionResult(self, text, language, duration, processing_time):
        pass

    @dbus.service.signal(INTERFACE_NAME, signature='ss')
    def Error(self, error_code, error_message):
        pass

    @dbus.service.signal(INTERFACE_NAME, signature='ss')
    def Log(self, level, message):
        pass

    # ==================== D-Bus Properties (via standard Get) ====================
    # Note: dbus.service.property requires dbus-python >= 1.3.0
    # We use the standard org.freedesktop.DBus.Properties interface instead.
    # Properties are accessible via GetState(), GetProvider(), GetModel(), GetVersion() methods above.

    # ==================== Internal Logic ====================

    def _emit_state_changed(self, old_state, new_state):
        """Emit state changed signal."""
        try:
            self.StateChanged(old_state, new_state)
        except Exception as e:
            logger.error(f"Failed to emit StateChanged: {e}")

    def _do_start_recording(self) -> tuple[bool, str]:
        """Internal: start recording."""
        if not self._recorder.is_available:
            self.Error('NO_AUDIO', 'No audio backend available')
            return False, "No audio backend available"

        if not self._registry.current_provider or not self._registry.current_provider.is_ready():
            self.Error('NO_PROVIDER', 'No ASR provider ready')
            return False, "No ASR provider ready"

        if self._recorder.start():
            self._state.transition('recording')
            return True, "Recording started"
        else:
            self.Error('RECORDER_ERROR', 'Failed to start recorder')
            return False, "Failed to start recorder"

    def _do_stop_recording(self) -> tuple[bool, str]:
        """Internal: stop recording and start transcription."""
        audio_data = self._recorder.stop()
        if audio_data is None or len(audio_data) == 0:
            self._state.transition('idle')
            self.Error('NO_AUDIO', 'No audio data captured')
            return False, "No audio data"

        self._cancel_transcription = False
        self._state.transition('transcribing')

        # Run transcription in a separate thread
        self._transcribe_thread = threading.Thread(
            target=self._transcribe_worker,
            args=(audio_data,),
            daemon=True,
        )
        self._transcribe_thread.start()

        return True, "Transcribing..."

    def _transcribe_worker(self, audio_data: bytes):
        """Worker thread for transcription."""
        try:
            provider = self._registry.current_provider
            if not provider:
                self._state.transition('error')
                self.Error('NO_PROVIDER', 'No provider available')
                return

            result = provider.transcribe(audio_data)

            if self._cancel_transcription:
                logger.info("Transcription result ignored after cancel")
                return

            if not result.text.strip() and result.error is None:
                logger.info("No speech detected; returning to idle without error")
                return

            if result.success:
                self.TranscriptionResult(
                    result.text,
                    result.language,
                    result.duration_seconds,
                    result.processing_time_seconds,
                )
                logger.info(f"Transcription: '{result.text[:100]}'")
                if result.text.strip():
                    if self._text_injector.inject(result.text):
                        logger.info("Injected transcription into focused input")
                    else:
                        logger.warning("Failed to inject transcription into focused input")
            else:
                self.Error('TRANSCRIBE_FAIL', result.error or 'Unknown error')
                logger.error(f"Transcription failed: {result.error}")

        except Exception as e:
            logger.error(f"Transcription worker error: {e}", exc_info=True)
            self.Error('WORKER_ERROR', str(e))
        finally:
            if not self._cancel_transcription:
                self._state.transition('idle')
            self._cancel_transcription = False

    def cleanup(self):
        """Cleanup on shutdown."""
        logger.info("Shutting down Speech2Text service")
        if self._recorder.is_recording:
            self._recorder.stop()
        self._text_injector.cleanup()
        self._registry.cleanup_all()


def main():
    """Main entry point."""
    # Set up D-Bus main loop
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)

    # Connect to session bus
    bus = dbus.SessionBus()

    # Request bus name
    bus_name = dbus.service.BusName(BUS_NAME, bus)

    # Create service
    service = Speech2TextService(bus_name)

    # Handle signals
    def on_signal(signum, frame):
        logger.info(f"Received signal {signum}")
        service.cleanup()
        sys.exit(0)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    # Run main loop
    logger.info("Entering main loop...")
    try:
        GLib.MainLoop().run()
    except KeyboardInterrupt:
        pass
    finally:
        service.cleanup()


if __name__ == '__main__':
    main()
