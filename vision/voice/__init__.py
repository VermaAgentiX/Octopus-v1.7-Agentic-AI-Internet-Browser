"""JARVIS-style Edge TTS voice intelligence subsystem for VISION."""

from vision.voice.speech_preparer import (
    SpeechPreparer,
    TaskContext,
    TaskContextTracker,
    detect_speech_language,
    sanitize_for_speech,
)
from vision.voice.speech_queue import SpeechItem, SpeechPriority, SpeechQueue
from vision.voice.tts_engine import (
    AVAILABLE_VOICES,
    DEFAULT_HINDI_VOICE,
    DEFAULT_PITCH,
    DEFAULT_RATE,
    DEFAULT_VOICE,
    HINDI_VOICES,
    STUDIO_VOICES,
    TTS_PROVIDERS,
    EdgeTTSEngine,
    EdgeTTSSynthesisWorker,
    resolve_tts_provider,
)
from vision.voice.voice_controller import VoiceController

__all__ = [
    "AVAILABLE_VOICES",
    "DEFAULT_HINDI_VOICE",
    "DEFAULT_PITCH",
    "DEFAULT_RATE",
    "DEFAULT_VOICE",
    "EdgeTTSEngine",
    "EdgeTTSSynthesisWorker",
    "HINDI_VOICES",
    "STUDIO_VOICES",
    "SpeechItem",
    "SpeechPreparer",
    "SpeechPriority",
    "SpeechQueue",
    "TTS_PROVIDERS",
    "TaskContext",
    "TaskContextTracker",
    "VoiceController",
    "detect_speech_language",
    "resolve_tts_provider",
    "sanitize_for_speech",
]
