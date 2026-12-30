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
    HINDI_VOICES,
    EdgeTTSEngine,
    EdgeTTSSynthesisWorker,
)
from vision.voice.voice_controller import VoiceController

__all__ = [
    "AVAILABLE_VOICES",
    "DEFAULT_HINDI_VOICE",
    "EdgeTTSEngine",
    "EdgeTTSSynthesisWorker",
    "HINDI_VOICES",
    "SpeechItem",
    "SpeechPreparer",
    "SpeechPriority",
    "SpeechQueue",
    "TaskContext",
    "TaskContextTracker",
    "VoiceController",
    "detect_speech_language",
    "sanitize_for_speech",
]
