"""
Audio recorder using GStreamer via GObject Introspection.

Uses the system Python's gi bindings for audio capture.
Records from the default audio input device to raw PCM.
"""

import logging
import math
import threading
import time
from typing import Optional, Callable

logger = logging.getLogger(__name__)

# Try GStreamer first (available via system python3-gi)
try:
    import gi
    gi.require_version('Gst', '1.0')
    from gi.repository import Gst, GLib
    Gst.init(None)
    HAS_GSTREAMER = True
except Exception:
    HAS_GSTREAMER = False

# Fallback: try sounddevice
try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except ImportError:
    HAS_SOUNDDEVICE = False

# Fallback: try pyaudio
try:
    import pyaudio
    HAS_PYAUDIO = True
except ImportError:
    HAS_PYAUDIO = False


class AudioRecorder:
    """Records audio from the default input device."""

    SAMPLE_RATE = 16000
    CHANNELS = 1
    SAMPLE_WIDTH = 2  # 16-bit

    def __init__(self):
        self._recording = False
        self._audio_data = bytearray()
        self._backend = None
        self._lock = threading.Lock()
        self._recording_started_at = 0.0
        self._level_noise_db = None
        self._level_noise_samples = []
        self._select_backend()

    def _select_backend(self):
        """Select the best available audio backend."""
        if HAS_GSTREAMER:
            self._backend = 'gstreamer'
            logger.info("Using GStreamer audio backend")
        elif HAS_SOUNDDEVICE:
            self._backend = 'sounddevice'
            logger.info("Using sounddevice audio backend")
        elif HAS_PYAUDIO:
            self._backend = 'pyaudio'
            logger.info("Using PyAudio audio backend")
        else:
            self._backend = None
            logger.error("No audio backend available! Install python3-gi, sounddevice, or pyaudio")

    @property
    def is_available(self) -> bool:
        return self._backend is not None

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self) -> bool:
        """Start recording audio."""
        with self._lock:
            if self._recording:
                logger.warning("Already recording")
                return False
            if not self.is_available:
                logger.error("No audio backend available")
                return False

            self._audio_data = bytearray()
            self._recording = True
            self._recording_started_at = time.monotonic()
            self._level_noise_db = None
            self._level_noise_samples = []

        try:
            if self._backend == 'gstreamer':
                return self._start_gstreamer()
            elif self._backend == 'sounddevice':
                return self._start_sounddevice()
            elif self._backend == 'pyaudio':
                return self._start_pyaudio()
        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
            self._recording = False
            return False

    def stop(self) -> Optional[bytes]:
        """Stop recording and return the audio data."""
        with self._lock:
            if not self._recording:
                logger.warning("Not recording")
                return None
            self._recording = False

        try:
            if self._backend == 'gstreamer':
                self._stop_gstreamer()
            elif self._backend == 'sounddevice':
                self._stop_sounddevice()
            elif self._backend == 'pyaudio':
                self._stop_pyaudio()
        except Exception as e:
            logger.error(f"Error stopping recording: {e}")

        data = bytes(self._audio_data)
        logger.info(f"Recorded {len(data)} bytes ({len(data) / (self.SAMPLE_RATE * self.SAMPLE_WIDTH):.1f}s)")
        return data

    # ---- GStreamer backend ----

    def _start_gstreamer(self) -> bool:
        """Start recording with GStreamer."""
        pipeline_str = (
            f'autoaudiosrc ! '
            f'audioconvert ! '
            f'audio/x-raw,format=S16LE,rate={self.SAMPLE_RATE},channels={self.CHANNELS} ! '
            f'appsink name=sink emit-signals=true sync=false'
        )
        self._gst_pipeline = Gst.parse_launch(pipeline_str)
        sink = self._gst_pipeline.get_by_name('sink')
        sink.connect('new-sample', self._on_gst_new_sample)
        self._gst_pipeline.set_state(Gst.State.PLAYING)
        return True

    def _on_gst_new_sample(self, sink):
        """Handle new audio sample from GStreamer."""
        if not self._recording:
            return Gst.FlowReturn.EOS
        sample = sink.emit('pull-sample')
        if sample:
            buf = sample.get_buffer()
            success, map_info = buf.map(Gst.MapFlags.READ)
            if success:
                with self._lock:
                    self._audio_data.extend(map_info.data)
                buf.unmap(map_info)
        return Gst.FlowReturn.OK

    def _stop_gstreamer(self):
        """Stop GStreamer pipeline."""
        if hasattr(self, '_gst_pipeline'):
            self._gst_pipeline.send_event(Gst.Event.new_eos())
            time.sleep(0.2)
            self._gst_pipeline.set_state(Gst.State.NULL)
            del self._gst_pipeline

    # ---- sounddevice backend ----

    def _start_sounddevice(self) -> bool:
        """Start recording with sounddevice."""
        import numpy as np
        self._sd_stream = sd.InputStream(
            samplerate=self.SAMPLE_RATE,
            channels=self.CHANNELS,
            dtype='int16',
            callback=self._sd_callback,
            blocksize=4096,
        )
        self._sd_stream.start()
        return True

    def _sd_callback(self, indata, frames, time_info, status):
        """sounddevice audio callback."""
        if self._recording:
            with self._lock:
                self._audio_data.extend(indata.tobytes())

    def _stop_sounddevice(self):
        """Stop sounddevice stream."""
        if hasattr(self, '_sd_stream'):
            self._sd_stream.stop()
            self._sd_stream.close()
            del self._sd_stream

    # ---- PyAudio backend ----

    def _start_pyaudio(self) -> bool:
        """Start recording with PyAudio."""
        self._pa = pyaudio.PyAudio()
        self._pa_stream = self._pa.open(
            format=pyaudio.paInt16,
            channels=self.CHANNELS,
            rate=self.SAMPLE_RATE,
            input=True,
            frames_per_buffer=4096,
            stream_callback=self._pa_callback,
        )
        self._pa_stream.start_stream()
        return True

    def _pa_callback(self, in_data, frame_count, time_info, status):
        """PyAudio audio callback."""
        if self._recording:
            with self._lock:
                self._audio_data.extend(in_data)
        return (None, pyaudio.paContinue)

    def _stop_pyaudio(self):
        """Stop PyAudio stream."""
        if hasattr(self, '_pa_stream'):
            self._pa_stream.stop_stream()
            self._pa_stream.close()
        if hasattr(self, '_pa'):
            self._pa.terminate()

    def get_level(self) -> float:
        """Get current audio level (0.0-1.0) for VU meter display."""
        with self._lock:
            if len(self._audio_data) < 1024:
                return 0.0
            # Get last 1024 samples
            import array
            samples = array.array('h', self._audio_data[-2048:])
            if len(samples) == 0:
                return 0.0
            rms = (sum(s * s for s in samples) / len(samples)) ** 0.5
            if rms <= 0:
                return 0.0

            dbfs = 20.0 * math.log10(max(rms / 32768.0, 1e-6))
            elapsed = time.monotonic() - self._recording_started_at
            if elapsed < 0.7:
                self._level_noise_samples.append(dbfs)
                return 0.0

            if self._level_noise_db is None:
                samples = self._level_noise_samples or [dbfs]
                ordered = sorted(samples)
                self._level_noise_db = ordered[len(ordered) // 2]

            if dbfs < self._level_noise_db:
                self._level_noise_db = self._level_noise_db * 0.95 + dbfs * 0.05

            return max(0.0, min(1.0, (dbfs - self._level_noise_db) / 12.0))
