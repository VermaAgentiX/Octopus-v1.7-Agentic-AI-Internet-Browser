"""Asynchronous multi-engine human-like TTS engine (Sarvam, Gemini, ElevenLabs, OpenAI, Kokoro, Edge Neural)."""

from __future__ import annotations

import asyncio
import base64
import importlib.util
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

import edge_tts
import httpx
from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication

DEFAULT_VOICE = "en-US-AndrewNeural"
DEFAULT_HINDI_VOICE = "hi-IN-SwaraNeural"
DEFAULT_RATE = "+0%"
DEFAULT_PITCH = "+0Hz"
DEFAULT_TTS_PROVIDER = "auto"

TTS_PROVIDERS: list[tuple[str, str]] = [
    ("auto", "Auto (Best Natural Voice Available)"),
    ("edge", "Edge Neural V2 (Free EN & HI)"),
    ("sarvam", "Sarvam Bulbul v2 (Studio Hindi/Hinglish/EN)"),
    ("gemini", "Gemini 3.8 Flash TTS (Studio EN & HI)"),
    ("elevenlabs", "ElevenLabs Multilingual v2 (Studio EN & HI)"),
    ("openai", "OpenAI gpt-4o-mini-tts (Studio EN & HI)"),
    ("kokoro", "Kokoro-82M ONNX (Offline EN & HI)"),
]

HINDI_VOICES: list[tuple[str, str]] = [
    ("hi-IN-SwaraNeural", "Swara (Hindi Female - Natural Expressive)"),
    ("hi-IN-MadhurNeural", "Madhur (Hindi Male - Natural)"),
]

AVAILABLE_VOICES: list[tuple[str, str]] = [
    ("en-US-AndrewNeural", "Andrew (US Male - Warm Natural Default)"),
    ("en-US-BrianNeural", "Brian (US Male - Conversational)"),
    ("en-US-AvaNeural", "Ava (US Female - Expressive Natural)"),
    ("en-IN-NeerjaExpressiveNeural", "Neerja Expressive (IN English Female)"),
    ("en-IN-PrabhatNeural", "Prabhat (IN English Male)"),
    ("en-GB-RyanNeural", "Ryan (UK Male - Crisp British)"),
    ("en-GB-SoniaNeural", "Sonia (UK Female)"),
    ("en-US-GuyNeural", "Guy (US Male - Classic)"),
    ("en-US-AriaNeural", "Aria (US Female)"),
    ("en-US-JennyNeural", "Jenny (US Female - Assistant)"),
    *HINDI_VOICES,
]

STUDIO_VOICES: list[tuple[str, str]] = [
    ("", "Auto (Match Language & Persona)"),
    ("Charon", "Gemini · Charon (Informative Warm Male)"),
    ("Kore", "Gemini · Kore (Firm Natural Female)"),
    ("Puck", "Gemini · Puck (Upbeat Conversational)"),
    ("Sulafat", "Gemini · Sulafat (Warm Expressive)"),
    ("anushka", "Sarvam · Anushka (Natural Hindi/EN Female)"),
    ("abhilash", "Sarvam · Abhilash (Natural Hindi/EN Male)"),
    ("manisha", "Sarvam · Manisha (Warm Hindi/EN Female)"),
    ("karun", "Sarvam · Karun (Calm Hindi/EN Male)"),
    ("ash", "OpenAI · Ash (Warm Conversational Male)"),
    ("coral", "OpenAI · Coral (Friendly Natural Female)"),
    ("sage", "OpenAI · Sage (Calm Clear)"),
    ("21m00Tcm4TlvDq8ikWAM", "ElevenLabs · Rachel (Natural Multilingual)"),
    ("pNInz6obpgDQGcFmaJgB", "ElevenLabs · Adam (Deep Conversational)"),
    ("af_heart", "Kokoro · Heart (Natural US Female)"),
    ("am_michael", "Kokoro · Michael (Warm US Male)"),
    ("hf_alpha", "Kokoro · Alpha (Hindi Female)"),
    ("hm_omega", "Kokoro · Omega (Hindi Male)"),
]

SynthesizerFn = Callable[[str, str, str, str, Path], Awaitable[None]]


def _rate_to_float(rate: str) -> float:
    """Convert Edge-style rate string ('+10%', '-5%') to a multiplier (0.7 - 1.4)."""
    try:
        pct = int(str(rate or "+0%").replace("%", "").strip())
        return max(0.7, min(1.4, 1.0 + (pct / 100.0)))
    except ValueError:
        return 1.0


def _find_kokoro_files() -> tuple[Path, Path] | None:
    """Locate local Kokoro ONNX weights if installed in assets or user cache."""
    candidates = [
        Path.home() / ".cache" / "vision_tts",
        Path(__file__).resolve().parents[1] / "assets" / "tts",
        Path.cwd(),
    ]
    model_names = ("kokoro-v1.0.onnx", "kokoro-v1.0.int8.onnx", "kokoro-v0_19.onnx")
    for base in candidates:
        if not base.exists():
            continue
        voices_path = base / "voices-v1.0.bin"
        if not voices_path.exists():
            continue
        for mname in model_names:
            mpath = base / mname
            if mpath.exists():
                return (mpath, voices_path)
    return None


def resolve_tts_provider(
    provider: str = "auto",
    *,
    api_key: str = "",
    language: str = "en",
    agent_provider: str = "",
    agent_api_key: str = "",
) -> tuple[str, str]:
    """Resolve the active natural TTS backend and API key without network probes."""
    prov = (provider or "auto").strip().lower()
    explicit_key = (api_key or "").strip()

    if prov == "edge":
        return ("edge", "")

    if prov == "sarvam":
        return ("sarvam", explicit_key or (os.environ.get("SARVAM_API_KEY") or "").strip())

    if prov == "elevenlabs":
        return ("elevenlabs", explicit_key or (os.environ.get("ELEVENLABS_API_KEY") or "").strip())

    if prov == "gemini":
        gem_key = (
            explicit_key
            or (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
            or ((agent_api_key or "").strip() if agent_provider == "gemini" else "")
        )
        return ("gemini", gem_key)

    if prov == "openai":
        oai_key = (
            explicit_key
            or (os.environ.get("OPENAI_API_KEY") or "").strip()
            or ((agent_api_key or "").strip() if agent_provider == "openai" else "")
        )
        return ("openai", oai_key)

    if prov == "kokoro":
        return ("kokoro", "")

    # Auto mode: pick the highest-naturalness configured engine for the target language
    sarvam_env = (os.environ.get("SARVAM_API_KEY") or "").strip()
    eleven_env = (os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    gem_env = (
        (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
        or ((agent_api_key or "").strip() if agent_provider == "gemini" else "")
    )
    oai_env = (
        (os.environ.get("OPENAI_API_KEY") or "").strip()
        or ((agent_api_key or "").strip() if agent_provider == "openai" else "")
    )

    if language == "hi" and sarvam_env:
        return ("sarvam", sarvam_env)
    if eleven_env:
        return ("elevenlabs", eleven_env)
    if sarvam_env:
        return ("sarvam", sarvam_env)
    if gem_env:
        return ("gemini", gem_env)
    if oai_env:
        return ("openai", oai_env)
    if _find_kokoro_files() is not None and importlib.util.find_spec("kokoro_onnx") is not None:
        return ("kokoro", "")
    return ("edge", "")


async def default_edge_synthesize(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    output_path: Path,
) -> None:
    """Synthesize speech to an MP3 file using Microsoft Edge Neural TTS."""
    try:
        communicate = edge_tts.Communicate(
            text=text,
            voice=voice,
            rate=rate,
            pitch=pitch,
        )
        await communicate.save(str(output_path))
    except Exception:
        fallback_voice = DEFAULT_HINDI_VOICE if str(voice).startswith("hi-") else DEFAULT_VOICE
        if voice == fallback_voice and rate == "+0%" and pitch == "+0Hz":
            raise
        communicate = edge_tts.Communicate(
            text=text,
            voice=fallback_voice,
            rate="+0%",
            pitch="+0Hz",
        )
        await communicate.save(str(output_path))


def synthesize_gemini_tts_sync(
    text: str,
    *,
    api_key: str,
    voice: str = "",
    language: str = "en",
    output_path: Path,
) -> Path:
    """Synthesize natural human-like speech via Google Gemini 3.8 Flash TTS."""
    if not api_key:
        raise RuntimeError("Gemini TTS requires GEMINI_API_KEY or Voice API key.")
    from google import genai

    chosen_voice = voice if voice in {"Charon", "Kore", "Puck", "Sulafat", "Aoede", "Fenrir", "Achird"} else "Charon"
    style = (
        "warm, natural, conversational Indian Hindi assistant with clear pronunciation"
        if language == "hi"
        else "warm, calm, natural human assistant with clear conversational pacing"
    )
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    interaction = client.interactions.create(
        model="gemini-3.8-flash-tts",
        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                        "annotations": [{"type": "speech_metadata", "style": style}],
                    }
                ],
            }
        ],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": chosen_voice}]},
    )
    audio_obj = getattr(interaction, "output_audio", None)
    raw_b64 = getattr(audio_obj, "data", "") if audio_obj is not None else ""
    if not raw_b64:
        raise RuntimeError("Gemini TTS returned empty audio payload.")
    wav_path = output_path.with_suffix(".wav")
    wav_path.write_bytes(base64.b64decode(raw_b64))
    return wav_path


def synthesize_sarvam_tts_sync(
    text: str,
    *,
    api_key: str,
    voice: str = "",
    language: str = "en",
    rate: str = "+0%",
    output_path: Path,
) -> Path:
    """Synthesize ultra-natural Hindi, Hinglish, and Indian English via Sarvam AI Bulbul v2."""
    if not api_key:
        raise RuntimeError("Sarvam TTS requires SARVAM_API_KEY or Voice API key.")
    speaker = voice if voice in {"anushka", "abhilash", "manisha", "vidya", "arya", "karun", "hitesh"} else (
        "anushka" if language == "hi" else "abhilash"
    )
    lang_code = "hi-IN" if language == "hi" else "en-IN"
    pace = max(0.7, min(1.3, _rate_to_float(rate)))
    resp = httpx.post(
        "https://api.sarvam.ai/text-to-speech",
        headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
        json={
            "inputs": [text[:500]],
            "target_language_code": lang_code,
            "speaker": speaker,
            "model": "bulbul:v2",
            "pace": pace,
            "enable_preprocessing": True,
        },
        timeout=20.0,
    )
    resp.raise_for_status()
    audios = resp.json().get("audios") or []
    if not audios:
        raise RuntimeError("Sarvam TTS returned no audio.")
    wav_path = output_path.with_suffix(".wav")
    wav_path.write_bytes(base64.b64decode(audios[0]))
    return wav_path


def synthesize_openai_tts_sync(
    text: str,
    *,
    api_key: str,
    voice: str = "",
    language: str = "en",
    rate: str = "+0%",
    output_path: Path,
) -> Path:
    """Synthesize natural conversational speech via OpenAI gpt-4o-mini-tts."""
    if not api_key:
        raise RuntimeError("OpenAI TTS requires OPENAI_API_KEY or Voice API key.")
    chosen_voice = voice if voice in {"ash", "coral", "sage", "nova", "alloy", "onyx", "shimmer"} else "ash"
    instructions = (
        "Speak naturally and warmly in clear conversational Hindi."
        if language == "hi"
        else "Speak naturally, warmly, and clearly like a helpful human assistant."
    )
    resp = httpx.post(
        "https://api.openai.com/v1/audio/speech",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "gpt-4o-mini-tts",
            "voice": chosen_voice,
            "input": text,
            "instructions": instructions,
            "speed": _rate_to_float(rate),
            "response_format": "mp3",
        },
        timeout=20.0,
    )
    resp.raise_for_status()
    mp3_path = output_path.with_suffix(".mp3")
    mp3_path.write_bytes(resp.content)
    return mp3_path


def synthesize_elevenlabs_tts_sync(
    text: str,
    *,
    api_key: str,
    voice: str = "",
    output_path: Path,
) -> Path:
    """Synthesize hyper-realistic multilingual speech via ElevenLabs."""
    if not api_key:
        raise RuntimeError("ElevenLabs TTS requires ELEVENLABS_API_KEY or Voice API key.")
    voice_id = voice if (voice and len(voice) >= 16 and voice.isalnum()) else "21m00Tcm4TlvDq8ikWAM"
    resp = httpx.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.80, "style": 0.25},
        },
        timeout=20.0,
    )
    resp.raise_for_status()
    mp3_path = output_path.with_suffix(".mp3")
    mp3_path.write_bytes(resp.content)
    return mp3_path


def synthesize_kokoro_tts_sync(
    text: str,
    *,
    voice: str = "",
    language: str = "en",
    rate: str = "+0%",
    output_path: Path,
) -> Path:
    """Synthesize offline human-like speech via Kokoro-82M ONNX."""
    files = _find_kokoro_files()
    if files is None:
        raise RuntimeError("Kokoro ONNX model files not found locally.")
    import soundfile as sf
    from kokoro_onnx import Kokoro

    model_path, voices_path = files
    kokoro = Kokoro(str(model_path), str(voices_path))
    is_hi = language == "hi"
    default_v = "hf_alpha" if is_hi else "af_heart"
    chosen_v = voice if voice and (voice.startswith(("af_", "am_", "bf_", "bm_", "hf_", "hm_"))) else default_v
    samples, sample_rate = kokoro.create(
        text,
        voice=chosen_v,
        speed=_rate_to_float(rate),
        lang="hi" if is_hi else "en-us",
    )
    wav_path = output_path.with_suffix(".wav")
    sf.write(str(wav_path), samples, sample_rate)
    return wav_path


class EdgeTTSSynthesisWorker(QThread):
    """Background QThread worker running multi-provider TTS with automatic Edge fallback."""

    synthesis_ready = Signal(int, str)
    synthesis_failed = Signal(int, str)

    def __init__(
        self,
        request_id: int,
        text: str,
        voice: str,
        rate: str,
        pitch: str,
        output_path: Path,
        synthesizer_fn: SynthesizerFn | None = None,
        timeout_sec: float = 20.0,
        *,
        provider: str = "auto",
        api_key: str = "",
        studio_voice: str = "",
        language: str = "en",
        agent_provider: str = "",
        agent_api_key: str = "",
    ) -> None:
        super().__init__(None)
        self.request_id = request_id
        self.text = text
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.output_path = Path(output_path)
        self._synthesizer_fn = synthesizer_fn
        self._timeout_sec = max(1.0, float(timeout_sec))
        self.provider = provider
        self.api_key = api_key
        self.studio_voice = studio_voice
        self.language = language
        self.agent_provider = agent_provider
        self.agent_api_key = agent_api_key
        self._produced_paths: list[Path] = [self.output_path]

    def run(self) -> None:
        if self.isInterruptionRequested():
            self._remove_partial()
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            final_path = self.output_path
            if self._synthesizer_fn is not None:
                coro = self._synthesizer_fn(
                    self.text,
                    self.voice,
                    self.rate,
                    self.pitch,
                    self.output_path,
                )
                loop.run_until_complete(asyncio.wait_for(coro, timeout=self._timeout_sec))
            else:
                resolved_prov, resolved_key = resolve_tts_provider(
                    self.provider,
                    api_key=self.api_key,
                    language=self.language,
                    agent_provider=self.agent_provider,
                    agent_api_key=self.agent_api_key,
                )
                produced: Path | None = None
                if resolved_prov != "edge":
                    try:
                        produced = self._run_studio_provider(resolved_prov, resolved_key)
                    except Exception:
                        produced = None
                if produced is not None:
                    final_path = produced
                    if final_path not in self._produced_paths:
                        self._produced_paths.append(final_path)
                else:
                    coro = default_edge_synthesize(
                        self.text,
                        self.voice,
                        self.rate,
                        self.pitch,
                        self.output_path,
                    )
                    loop.run_until_complete(asyncio.wait_for(coro, timeout=self._timeout_sec))

            if self.isInterruptionRequested():
                self._remove_partial()
                return

            if not final_path.exists() or final_path.stat().st_size == 0:
                raise RuntimeError("TTS produced an empty audio file.")

            self.synthesis_ready.emit(self.request_id, str(final_path))
        except Exception as exc:
            self._remove_partial()
            if not self.isInterruptionRequested():
                self.synthesis_failed.emit(self.request_id, str(exc))
        finally:
            try:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
            except Exception:
                pass
            try:
                asyncio.set_event_loop(None)
            except Exception:
                pass
            loop.close()

    def _run_studio_provider(self, provider: str, api_key: str) -> Path:
        if provider == "gemini":
            return synthesize_gemini_tts_sync(
                self.text,
                api_key=api_key,
                voice=self.studio_voice,
                language=self.language,
                output_path=self.output_path,
            )
        if provider == "sarvam":
            return synthesize_sarvam_tts_sync(
                self.text,
                api_key=api_key,
                voice=self.studio_voice,
                language=self.language,
                rate=self.rate,
                output_path=self.output_path,
            )
        if provider == "openai":
            return synthesize_openai_tts_sync(
                self.text,
                api_key=api_key,
                voice=self.studio_voice,
                language=self.language,
                rate=self.rate,
                output_path=self.output_path,
            )
        if provider == "elevenlabs":
            return synthesize_elevenlabs_tts_sync(
                self.text,
                api_key=api_key,
                voice=self.studio_voice,
                output_path=self.output_path,
            )
        if provider == "kokoro":
            return synthesize_kokoro_tts_sync(
                self.text,
                voice=self.studio_voice,
                language=self.language,
                rate=self.rate,
                output_path=self.output_path,
            )
        raise RuntimeError(f"Unsupported TTS provider: {provider}")

    def _remove_partial(self) -> None:
        for p in self._produced_paths:
            try:
                if p.exists():
                    p.unlink(missing_ok=True)
            except OSError:
                pass


class EdgeTTSEngine(QObject):
    """Persistent Qt Multimedia + multi-provider natural TTS engine with Windows-safe cleanup."""

    speech_started = Signal(int, str)
    playback_finished = Signal(int)
    playback_failed = Signal(int, str)
    synthesis_failed = Signal(int, str)
    speech_stopped = Signal()

    def __init__(
        self,
        voice: str = DEFAULT_VOICE,
        rate: str = DEFAULT_RATE,
        pitch: str = DEFAULT_PITCH,
        volume: float = 0.85,
        muted: bool = False,
        temp_dir: Path | None = None,
        synthesizer_fn: SynthesizerFn | None = None,
        synthesis_timeout_sec: float = 20.0,
        tts_provider: str = DEFAULT_TTS_PROVIDER,
        tts_api_key: str = "",
        studio_voice: str = "",
        parent: QObject | None = None,
    ) -> None:
        if QApplication.instance() is None:
            raise RuntimeError("QApplication must be initialized before EdgeTTSEngine.")
        super().__init__(parent)

        self._voice = voice or DEFAULT_VOICE
        self._rate = rate or DEFAULT_RATE
        self._pitch = pitch or DEFAULT_PITCH
        self._volume = max(0.0, min(1.0, float(volume)))
        self._muted = bool(muted)
        self._tts_provider = (tts_provider or DEFAULT_TTS_PROVIDER).strip().lower()
        self._tts_api_key = (tts_api_key or "").strip()
        self._studio_voice = (studio_voice or "").strip()
        self._agent_provider: str = ""
        self._agent_api_key: str = ""
        self._synthesizer_fn = synthesizer_fn
        self._synthesis_timeout_sec = synthesis_timeout_sec

        self._temp_dir = Path(temp_dir) if temp_dir else (Path(tempfile.gettempdir()) / "vision_tts")
        self._temp_dir.mkdir(parents=True, exist_ok=True)
        self._sweep_stale_temp_files()

        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._audio_output.setVolume(self._volume)
        self._audio_output.setMuted(self._muted)
        self._player.setAudioOutput(self._audio_output)

        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.errorOccurred.connect(self._on_player_error)

        self._next_request_id = 0
        self._active_request_id: Optional[int] = None
        self._active_text: str = ""
        self._playing_request_id: Optional[int] = None
        self._current_file: Optional[Path] = None
        self._workers: dict[int, EdgeTTSSynthesisWorker] = {}
        self._tracked_files: set[Path] = set()
        self._shutting_down = False

    # --- Configuration ---

    @property
    def voice(self) -> str:
        return self._voice

    def set_voice(self, voice: str) -> None:
        cleaned = (voice or "").strip()
        if cleaned:
            self._voice = cleaned

    @property
    def rate(self) -> str:
        return self._rate

    def set_rate(self, rate: str) -> None:
        cleaned = (rate or "").strip()
        if cleaned:
            self._rate = cleaned

    @property
    def pitch(self) -> str:
        return self._pitch

    def set_pitch(self, pitch: str) -> None:
        cleaned = (pitch or "").strip()
        if cleaned:
            self._pitch = cleaned

    @property
    def tts_provider(self) -> str:
        return self._tts_provider

    def set_tts_provider(self, provider: str) -> None:
        cleaned = (provider or "auto").strip().lower()
        if cleaned:
            self._tts_provider = cleaned

    def set_tts_api_key(self, api_key: str) -> None:
        self._tts_api_key = (api_key or "").strip()

    def set_studio_voice(self, voice: str) -> None:
        self._studio_voice = (voice or "").strip()

    def set_agent_credentials(self, provider: str, api_key: str) -> None:
        self._agent_provider = (provider or "").strip().lower()
        self._agent_api_key = (api_key or "").strip()

    @property
    def volume(self) -> float:
        return self._volume

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, float(volume)))
        self._audio_output.setVolume(self._volume)

    @property
    def muted(self) -> bool:
        return self._muted

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self._audio_output.setMuted(self._muted)

    def is_busy(self) -> bool:
        """Return True while synthesizing an active request or playing audio."""
        if self._active_request_id is not None:
            return True
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    # --- Speech Lifecycle ---

    def speak(
        self,
        text: str,
        *,
        voice: str | None = None,
        language: str = "en",
    ) -> Optional[int]:
        """Cancel any active speech and synthesize + play `text` asynchronously."""
        cleaned = " ".join((text or "").split())
        if not cleaned or self._shutting_down:
            return None

        self._cancel_active_without_blocking()

        self._next_request_id += 1
        req_id = self._next_request_id
        self._active_request_id = req_id
        self._active_text = cleaned
        resolved_voice = (voice or "").strip() or self._voice

        output_path = self._allocate_temp_mp3()
        worker = EdgeTTSSynthesisWorker(
            request_id=req_id,
            text=cleaned,
            voice=resolved_voice,
            rate=self._rate,
            pitch=self._pitch,
            output_path=output_path,
            synthesizer_fn=self._synthesizer_fn,
            timeout_sec=self._synthesis_timeout_sec,
            provider=self._tts_provider,
            api_key=self._tts_api_key,
            studio_voice=self._studio_voice,
            language=language or "en",
            agent_provider=self._agent_provider,
            agent_api_key=self._agent_api_key,
        )
        self._workers[req_id] = worker
        worker.synthesis_ready.connect(self._on_synthesis_ready)
        worker.synthesis_failed.connect(self._on_synthesis_failed)
        worker.finished.connect(lambda rid=req_id: self._on_worker_finished(rid))
        worker.finished.connect(worker.deleteLater)
        worker.start()
        return req_id

    def stop(self) -> None:
        """Stop active playback and cancel pending synthesis without blocking GUI."""
        was_busy = self.is_busy()
        self._cancel_active_without_blocking()
        if was_busy:
            self.speech_stopped.emit()

    def _cancel_active_without_blocking(self) -> None:
        """Invalidate in-flight worker, stop player, and release media file handles."""
        old_req = self._active_request_id
        self._active_request_id = None
        self._active_text = ""
        self._playing_request_id = None

        if old_req is not None and old_req in self._workers:
            worker = self._workers[old_req]
            if worker.isRunning():
                worker.requestInterruption()

        self._stop_and_release_media()

    def _stop_and_release_media(self) -> None:
        """Stop QMediaPlayer and clear its source so Windows unlocks the audio file."""
        if self._player.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
            self._player.stop()
        if self._player.source().isValid():
            self._player.setSource(QUrl())
        if self._current_file is not None:
            old_file = self._current_file
            self._current_file = None
            self._schedule_file_delete(old_file)

    @Slot(int, str)
    def _on_synthesis_ready(self, request_id: int, file_path: str) -> None:
        path = Path(file_path)
        self._tracked_files.add(path)
        if self._shutting_down or request_id != self._active_request_id:
            self._schedule_file_delete(path)
            return

        if not path.exists():
            self._active_request_id = None
            self.synthesis_failed.emit(request_id, "Synthesized audio file missing.")
            return

        self._stop_and_release_media()
        self._current_file = path
        self._playing_request_id = request_id
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()
        self.speech_started.emit(request_id, self._active_text)

    @Slot(int, str)
    def _on_synthesis_failed(self, request_id: int, error_msg: str) -> None:
        if request_id != self._active_request_id:
            return
        self._active_request_id = None
        self._active_text = ""
        self._playing_request_id = None
        self.synthesis_failed.emit(request_id, error_msg)

    @Slot(int)
    def _on_worker_finished(self, request_id: int) -> None:
        self._workers.pop(request_id, None)

    @Slot(QMediaPlayer.MediaStatus)
    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            req_id = self._playing_request_id
            if req_id is None:
                return
            if req_id == self._active_request_id:
                self._active_request_id = None
                self._active_text = ""
            self._playing_request_id = None
            self._stop_and_release_media()
            self.playback_finished.emit(req_id)
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            req_id = self._playing_request_id
            if req_id is None:
                return
            if req_id == self._active_request_id:
                self._active_request_id = None
                self._active_text = ""
            self._playing_request_id = None
            self._stop_and_release_media()
            self.playback_failed.emit(req_id, "Invalid or unreadable audio media.")

    @Slot(QMediaPlayer.Error, str)
    def _on_player_error(self, _error: QMediaPlayer.Error, error_string: str) -> None:
        req_id = self._playing_request_id or self._active_request_id
        self._active_request_id = None
        self._active_text = ""
        self._playing_request_id = None
        self._stop_and_release_media()
        if req_id is not None:
            self.playback_failed.emit(req_id, error_string or "Media playback error")

    # --- Temp File Management ---

    def _allocate_temp_mp3(self) -> Path:
        self._temp_dir.mkdir(parents=True, exist_ok=True)
        fd, raw_path = tempfile.mkstemp(
            prefix="vision_tts_",
            suffix=".mp3",
            dir=str(self._temp_dir),
        )
        os.close(fd)
        path = Path(raw_path)
        self._tracked_files.add(path)
        return path

    def _schedule_file_delete(self, path: Path, attempt: int = 0) -> None:
        try:
            if path.exists():
                path.unlink()
            self._tracked_files.discard(path)
        except OSError:
            if not self._shutting_down and attempt < 12:
                QTimer.singleShot(
                    150,
                    lambda p=path, next_attempt=attempt + 1: self._schedule_file_delete(
                        p, next_attempt
                    ),
                )

    def _sweep_stale_temp_files(self, max_age_sec: float = 3600.0) -> None:
        cutoff = time.time() - max_age_sec
        try:
            for pattern in ("vision_tts_*.mp3", "vision_tts_*.wav"):
                for item in self._temp_dir.glob(pattern):
                    try:
                        if item.stat().st_mtime < cutoff:
                            item.unlink(missing_ok=True)
                    except OSError:
                        pass
        except OSError:
            pass

    def tracked_temp_files(self) -> list[Path]:
        """Return currently tracked temporary audio paths that still exist on disk."""
        return [p for p in self._tracked_files if p.exists()]

    def shutdown(self) -> None:
        """Stop playback, interrupt and reap worker threads, and clean temp audio files."""
        if self._shutting_down:
            return
        self._shutting_down = True
        self._active_request_id = None
        self._active_text = ""
        self._playing_request_id = None

        self._player.stop()
        self._player.setSource(QUrl())
        self._player.setAudioOutput(None)

        for worker in list(self._workers.values()):
            if worker.isRunning():
                worker.requestInterruption()

        deadline = time.monotonic() + 1.5
        for worker in list(self._workers.values()):
            remaining_ms = max(10, int((deadline - time.monotonic()) * 1000))
            if worker.isRunning():
                worker.wait(remaining_ms)
        self._workers.clear()

        self._current_file = None
        for path in list(self._tracked_files):
            for _ in range(4):
                try:
                    if path.exists():
                        path.unlink()
                    self._tracked_files.discard(path)
                    break
                except OSError:
                    time.sleep(0.03)
