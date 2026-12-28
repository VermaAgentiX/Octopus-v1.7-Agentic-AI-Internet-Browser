"""Asynchronous Microsoft Edge TTS engine backed by QThread synthesis and QMediaPlayer."""

from __future__ import annotations

import asyncio
import os
import tempfile
import time
from pathlib import Path
from typing import Awaitable, Callable, Optional

import edge_tts
from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication

DEFAULT_VOICE = "en-US-GuyNeural"
DEFAULT_HINDI_VOICE = "hi-IN-MadhurNeural"
DEFAULT_RATE = "-5%"
DEFAULT_PITCH = "-2Hz"

HINDI_VOICES: list[tuple[str, str]] = [
    ("hi-IN-MadhurNeural", "Madhur (Hindi Male - Natural)"),
    ("hi-IN-SwaraNeural", "Swara (Hindi Female - Natural)"),
]

AVAILABLE_VOICES: list[tuple[str, str]] = [
    ("en-US-GuyNeural", "Guy (US Male - JARVIS Default)"),
    ("en-GB-RyanNeural", "Ryan (UK Male - Crisp British)"),
    ("en-US-ChristopherNeural", "Christopher (US Male - Calm)"),
    ("en-US-AndrewMultilingualNeural", "Andrew (US Male - Warm Multilingual)"),
    ("en-US-AriaNeural", "Aria (US Female)"),
    ("en-US-JennyNeural", "Jenny (US Female - Assistant)"),
    ("en-GB-SoniaNeural", "Sonia (UK Female)"),
    ("en-AU-WilliamMultilingualNeural", "William (AU Male)"),
    ("en-IN-PrabhatNeural", "Prabhat (IN English Male)"),
    ("en-IN-NeerjaNeural", "Neerja (IN English Female)"),
    *HINDI_VOICES,
]

SynthesizerFn = Callable[[str, str, str, str, Path], Awaitable[None]]


async def default_edge_synthesize(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    output_path: Path,
) -> None:
    """Synthesize speech to an MP3 file using Microsoft Edge TTS."""
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
    )
    await communicate.save(str(output_path))


class EdgeTTSSynthesisWorker(QThread):
    """Background QThread worker running a private asyncio loop for Edge TTS synthesis."""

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
    ) -> None:
        super().__init__(None)
        self.request_id = request_id
        self.text = text
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.output_path = Path(output_path)
        self._synthesizer_fn = synthesizer_fn or default_edge_synthesize
        self._timeout_sec = max(1.0, float(timeout_sec))

    def run(self) -> None:
        if self.isInterruptionRequested():
            self._remove_partial()
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            coro = self._synthesizer_fn(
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

            if not self.output_path.exists() or self.output_path.stat().st_size == 0:
                raise RuntimeError("Edge TTS produced an empty audio file.")

            self.synthesis_ready.emit(self.request_id, str(self.output_path))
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

    def _remove_partial(self) -> None:
        try:
            if self.output_path.exists():
                self.output_path.unlink(missing_ok=True)
        except OSError:
            pass


class EdgeTTSEngine(QObject):
    """Persistent Qt Multimedia + Edge TTS engine with Windows-safe temp-file cleanup."""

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
        self._synthesizer_fn = synthesizer_fn
        self._synthesis_timeout_sec = synthesis_timeout_sec

        self._temp_dir = Path(temp_dir) if temp_dir else (Path(tempfile.gettempdir()) / "octopus_tts")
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

    def speak(self, text: str, *, voice: str | None = None) -> Optional[int]:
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
        """Stop QMediaPlayer and clear its source so Windows unlocks the MP3 file."""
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
            prefix="octopus_tts_",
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
            for item in self._temp_dir.glob("octopus_tts_*.mp3"):
                try:
                    if item.stat().st_mtime < cutoff:
                        item.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass

    def tracked_temp_files(self) -> list[Path]:
        """Return currently tracked temporary MP3 paths that still exist on disk."""
        return [p for p in self._tracked_files if p.exists()]

    def shutdown(self) -> None:
        """Stop playback, interrupt and reap worker threads, and clean temp MP3 files."""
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
