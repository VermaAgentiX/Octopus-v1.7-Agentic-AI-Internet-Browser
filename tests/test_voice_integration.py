"""Comprehensive tests for VISION JARVIS Edge TTS voice intelligence integration."""

from __future__ import annotations

import asyncio
import os
import socket
import threading
import time
from pathlib import Path

import pytest
from fastmcp import Client
from PySide6.QtCore import QTimer
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from vision.app import _register_bridge_handlers
from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.layout_engine import LayoutEngine
from vision.core.models import VoiceSettings
from vision.core.storage import StateStore
from vision.core.viz_manager import VisualizationManager
from vision.core.workspace_manager import WorkspaceManager
from vision.mcp_server.server import McpServerRunner
from vision.ui.commander_window import CommanderWindow
from vision.ui.nexus_console import NexusConsoleWindow
from vision.voice.speech_preparer import (
    SpeechPreparer,
    TaskContextTracker,
    detect_speech_language,
    sanitize_for_speech,
)
from vision.voice.speech_queue import SpeechItem, SpeechPriority, SpeechQueue
from vision.voice.tts_engine import (
    DEFAULT_HINDI_VOICE,
    DEFAULT_PITCH,
    DEFAULT_RATE,
    DEFAULT_VOICE,
    EdgeTTSEngine,
)
from vision.voice.voice_controller import VoiceController


# Minimal valid MP3 frame bytes (MPEG-1 Layer III 128kbps 44.1kHz silent frame repeated)
_SILENT_MP3_FRAME = b"\xff\xfb\x90\x00" + (b"\x00" * 413)
_SILENT_MP3_BYTES = _SILENT_MP3_FRAME * 8


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pump_until(app: QApplication, predicate, timeout_sec: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    app.processEvents()
    return bool(predicate())


def test_voice_settings_persistence(tmp_path: Path):
    store = StateStore(db_path=tmp_path / "voice_settings.db")
    defaults = store.load_voice_settings()
    assert defaults.voice == DEFAULT_VOICE
    assert defaults.rate == DEFAULT_RATE
    assert defaults.pitch == DEFAULT_PITCH
    assert defaults.enabled is True

    updated = VoiceSettings(
        enabled=False,
        muted=True,
        voice="en-GB-RyanNeural",
        rate="+10%",
        pitch="+0Hz",
        volume=0.45,
        announce_progress=False,
        announce_final_summary=True,
        user_name="Abhishek",
    )
    store.save_voice_settings(updated)
    reloaded = store.load_voice_settings()
    assert reloaded == updated


def test_speech_queue_priority_dedup_and_pruning():
    q = SpeechQueue()

    # Routine low priority deduplication
    assert q.enqueue(SpeechItem("Searching web sources.", SpeechPriority.LOW)).accepted is True
    assert q.enqueue(SpeechItem("Searching web sources!", SpeechPriority.LOW)).accepted is False

    # Newer LOW update replaces older queued LOW update
    res_low2 = q.enqueue(SpeechItem("Collecting GPU specifications.", SpeechPriority.LOW))
    assert res_low2.accepted is True
    assert len(q) == 1
    assert q.snapshot()[0].text == "Collecting GPU specifications."

    # FINAL drops queued LOW updates and does not interrupt a MEDIUM/HIGH current item
    med_current = SpeechItem("Analyzing your request.", SpeechPriority.MEDIUM)
    res_final = q.enqueue(
        SpeechItem("Research complete. Top GPU is RTX 4060.", SpeechPriority.FINAL, task_id="t1"),
        current_item=med_current,
    )
    assert res_final.accepted is True
    assert res_final.preempt_current is False
    assert len(q) == 1

    # Incoming LOW during queued FINAL is discarded
    assert q.enqueue(SpeechItem("Late progress.", SpeechPriority.LOW)).accepted is False

    # FINAL preempts ONLY routine LOW currently playing
    low_current = SpeechItem("Reading page two.", SpeechPriority.LOW)
    res_final2 = q.enqueue(
        SpeechItem("Final summary ready.", SpeechPriority.FINAL, task_id="t2"),
        current_item=low_current,
    )
    assert res_final2.accepted is True
    assert res_final2.preempt_current is True

    popped = q.pop_next()
    assert popped is not None and popped.priority == SpeechPriority.FINAL


def test_speech_preparer_sanitization_context_and_fallback():
    raw = """
    <think>Internal reasoning: check user VRAM and never leak this.</think>
    Thought: maybe compare models
    ### Best Local LLMs for RTX 4050
    - **Llama-3.1-8B-Instruct (Q4_K_M)**: Needs ~5.2 GB VRAM. See [Docs](https://example.com/docs).
    ```python
    print("hidden code")
    ```
    """
    cleaned = sanitize_for_speech(raw)
    assert "Internal reasoning" not in cleaned
    assert "maybe compare models" not in cleaned
    assert "https://" not in cleaned
    assert "hidden code" not in cleaned
    assert "Llama-3.1-8B-Instruct" in cleaned
    assert "Q4 K M" in cleaned
    assert "Q4KM" not in cleaned

    preparer = SpeechPreparer()
    tracker = TaskContextTracker(user_name="Abhishek")

    init_ctx = tracker.start_task("Find the latest NVIDIA GPU releases and compare their performance.")
    init_speech = preparer.prepare_speech(init_ctx)
    assert "Abhishek" in init_speech
    assert "compare" in init_speech.lower()

    prog_ctx = tracker.record_action(
        "collected specifications for RTX 5090 and RTX 5080",
        result="I've collected the relevant GPU information.",
    )
    prog_speech = preparer.prepare_speech(prog_ctx)
    assert "comparison" in prog_speech.lower()

    # Final summary stays concise (<= 70 words) and includes key findings + limitations
    final_ctx = {
        "user_request": "Find the best local LLM for my RTX 4050 laptop.",
        "task_status": "completed",
        "completed_actions": ["Researched 6GB VRAM quantized models", "Built comparison HUD"],
        "important_results": [
            "Smaller 4-bit quantized models around 7B to 8B parameters fit best in 6 GB of VRAM."
        ],
        "failed_actions": [],
        "final_response": (
            "<thought>Hidden CoT should never appear.</thought>\n"
            "I've identified several local language models suitable for your RTX 4050 with 6 GB of VRAM. "
            "Llama 3.1 8B Q4 and Qwen 2.5 7B Q4 offer the best balance of speed and quality. "
            + ("Extra detailed table row. " * 40)
        ),
        "hud_type": "final",
    }
    summary = preparer.prepare_speech(final_ctx)
    assert "Hidden CoT" not in summary
    assert len(summary.split()) <= 70
    assert "6 GB" in summary or "RTX 4050" in summary

    # LLM summarizer reuse + resilient deterministic fallback on error
    reused = preparer.prepare_speech(
        final_ctx,
        llm_summarizer=lambda ctx: "<think>secret</think> Your RTX 4050 summary is ready with top 4-bit models.",
    )
    assert "secret" not in reused
    assert "RTX 4050" in reused

    fallback = preparer.prepare_speech(
        final_ctx,
        llm_summarizer=lambda _ctx: (_ for _ in ()).throw(RuntimeError("LLM unavailable")),
    )
    assert "RTX 4050" in fallback

    # Honest failure reporting
    failed_summary = preparer.prepare_speech(
        {
            "user_request": "Fetch live stock quote",
            "task_status": "failed",
            "completed_actions": [],
            "important_results": [],
            "failed_actions": ["network timeout reaching market feed"],
            "final_response": "",
            "hud_type": "final",
        }
    )
    assert "couldn't complete" in failed_summary.lower()
    assert "network timeout" in failed_summary.lower()


def test_tts_engine_async_windows_cleanup_stop_and_errors(qt_app, tmp_path: Path, monkeypatch):
    temp_dir = tmp_path / "tts_cache"
    call_count = 0

    async def fake_synth(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        nonlocal call_count
        call_count += 1
        if "FAIL_NET" in text:
            raise ConnectionError("Simulated Edge TTS network disconnect")
        await asyncio.sleep(0.06)
        out_path.write_bytes(_SILENT_MP3_BYTES)

    engine = EdgeTTSEngine(
        temp_dir=temp_dir,
        synthesizer_fn=fake_synth,
    )

    started_events: list[tuple[int, str]] = []
    finished_events: list[int] = []
    synth_errors: list[tuple[int, str]] = []
    stopped_count = 0

    engine.speech_started.connect(lambda rid, txt: started_events.append((rid, txt)))
    engine.playback_finished.connect(lambda rid: finished_events.append(rid))
    engine.synthesis_failed.connect(lambda rid, err: synth_errors.append((rid, err)))

    def _on_stop() -> None:
        nonlocal stopped_count
        stopped_count += 1

    engine.speech_stopped.connect(_on_stop)

    # 1. Verify simulated network error does not crash and cleans partial temp file
    req_err = engine.speak("FAIL_NET test")
    assert req_err is not None
    assert _pump_until(qt_app, lambda: len(synth_errors) == 1, timeout_sec=3.0)
    assert "network disconnect" in synth_errors[0][1].lower()
    assert engine.tracked_temp_files() == []

    # 2. Verify GUI timer continues ticking smoothly during async synthesis + Windows file-locking retry
    ticks = {"count": 0}
    tick_timer = QTimer()
    tick_timer.timeout.connect(lambda: ticks.__setitem__("count", ticks["count"] + 1))
    tick_timer.start(15)

    req_ok = engine.speak("System diagnostic complete.")
    assert req_ok is not None
    assert _pump_until(qt_app, lambda: len(started_events) == 1, timeout_sec=3.0)
    tick_timer.stop()
    assert ticks["count"] >= 2

    # Simulate a transient Windows PermissionError on the first unlink attempt
    real_unlink = Path.unlink
    lock_attempts = {"count": 0}

    def flaky_unlink(self_path: Path, missing_ok: bool = False):
        if self_path.parent == temp_dir and lock_attempts["count"] < 1:
            lock_attempts["count"] += 1
            raise PermissionError("Simulated Windows media file lock")
        return real_unlink(self_path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", flaky_unlink)

    # Stop playback while active & ensure source is released + retry deletes file
    engine.stop()
    assert stopped_count >= 1
    assert engine._player.source().isEmpty()
    assert _pump_until(qt_app, lambda: len(engine.tracked_temp_files()) == 0, timeout_sec=3.0)
    assert lock_attempts["count"] == 1

    # 3. Verify shutdown during active synthesis leaves zero temp files
    monkeypatch.undo()
    req_mid = engine.speak("Closing mid-synthesis.")
    assert req_mid is not None
    time.sleep(0.01)
    engine.shutdown()
    assert engine.tracked_temp_files() == []
    assert list(temp_dir.glob("vision_tts_*.mp3")) == []


def test_voice_controller_hud_mcp_lifecycle_and_ui_controls(qt_app, tmp_path: Path):
    temp_dir = tmp_path / "vc_tts"
    spoken_log: list[str] = []

    async def fast_synth(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        spoken_log.append(text)
        await asyncio.sleep(0.02)
        out_path.write_bytes(_SILENT_MP3_BYTES)

    cfg = VisionConfig(mcp_host="127.0.0.1", mcp_port=_free_port())
    store = StateStore(db_path=tmp_path / "vc_vision.db")
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    vc = VoiceController(
        store=store,
        synthesizer_fn=fast_synth,
        final_settle_ms=120,
        progress_throttle_sec=0.0,
    )
    vc.engine._temp_dir = temp_dir
    ws.voice_controller = vc
    vc.voice_log.connect(bridge.log_event)

    # Simulate player EndOfMedia cleanly if offscreen backend doesn't advance audio clock
    def _auto_finish_playback(req_id: int, _text: str) -> None:
        QTimer.singleShot(40, lambda: vc.engine._on_media_status_changed(QMediaPlayer.MediaStatus.EndOfMedia))

    vc.engine.speech_started.connect(_auto_finish_playback)

    _register_bridge_handlers(bridge, mgr, voice_controller=vc)
    console = NexusConsoleWindow(ws, mgr, bridge)
    ws.console_window = console
    commander = CommanderWindow(ws, mgr, bridge, restore_last_urls=False)
    ws.commander_window = commander

    runner = McpServerRunner(cfg, bridge)
    runner.start()
    assert runner.last_error is None

    errors: list[BaseException] = []

    async def _run_agent_workflow() -> None:
        async with Client(f"http://127.0.0.1:{cfg.mcp_port}/mcp") as client:
            # 1. Task start
            await client.call_tool(
                "report_task_start",
                {
                    "user_request": "Find the best local LLM for my RTX 4050 laptop.",
                    "plan_summary": "Researching 6GB VRAM quantized LLMs and comparing speed.",
                },
            )
            await asyncio.sleep(0.15)

            # 2. Progress HUD / update
            await client.call_tool(
                "report_task_progress",
                {
                    "action": "collected VRAM benchmarks for Llama 3.1 8B and Qwen 2.5 7B",
                    "result": "I've collected the VRAM benchmarks for 4-bit quantized models.",
                },
            )
            await asyncio.sleep(0.15)

            # 3. Final HUD displayed + final summary spoken
            await client.call_tool(
                "present_visualization",
                {
                    "title": "Best Local LLMs for RTX 4050",
                    "viz_type": "comparison",
                    "content": {
                        "entities": [
                            {"id": "llama", "name": "Llama 3.1 8B Q4"},
                            {"id": "qwen", "name": "Qwen 2.5 7B Q4"},
                        ],
                        "criteria": [{"key": "vram", "label": "VRAM", "unit": "GB"}],
                        "values": {"llama": {"vram": 5.2}, "qwen": {"vram": 4.8}},
                        "verdict": "Smaller 4-bit quantized models fit cleanly inside 6 GB VRAM on the RTX 4050.",
                    },
                },
            )
            await asyncio.sleep(0.35)

            st = await client.call_tool("get_voice_status", {})
            data = st.structured_content or st.data
            assert data["available"] is True
            assert data["settings"]["voice"] == DEFAULT_VOICE

            await client.call_tool("close_all_visualizations", {})

    def _thread_main() -> None:
        try:
            asyncio.run(_run_agent_workflow())
        except BaseException as exc:
            errors.append(exc)

    t = threading.Thread(target=_thread_main, daemon=True)
    t.start()
    assert _pump_until(qt_app, lambda: not t.is_alive(), timeout_sec=12.0)
    assert not errors, f"MCP workflow errors: {errors}"

    # Verify init, progress, and final summary were all synthesized
    assert _pump_until(qt_app, lambda: len(spoken_log) >= 3, timeout_sec=4.0)
    assert any("RTX 4050" in s for s in spoken_log)
    assert any("6 GB" in s or "quantized" in s.lower() for s in spoken_log)

    # Test UI controls: disable and re-enable voice, stop speaking, and persist
    console._cb_voice_enabled.setChecked(False)
    qt_app.processEvents()
    assert vc.settings.enabled is False
    before_disabled = len(spoken_log)
    assert vc.speak_text("Should not speak while disabled") is False
    assert len(spoken_log) == before_disabled

    console._cb_voice_enabled.setChecked(True)
    console._slider_voice_volume.setValue(60)
    console._save_voice_settings()
    qt_app.processEvents()
    assert vc.settings.enabled is True
    assert store.load_voice_settings().volume == 0.6

    # Test consecutive task + stop speaking mid-playback
    before_t2 = len(spoken_log)
    vc.on_task_started("Summarize Python 3.12 features")
    assert _pump_until(qt_app, lambda: len(spoken_log) > before_t2, timeout_sec=3.0)
    vc.on_task_completed(
        final_response="Python 3.12 introduces improved f-string parsing and per-interpreter GIL support.",
        important_results=["Per-interpreter GIL and more flexible f-strings are key highlights."],
    )
    assert _pump_until(
        qt_app,
        lambda: any("3.12" in s or "GIL" in s for s in spoken_log[before_t2:]),
        timeout_sec=3.0,
    )
    vc.stop_speaking()
    assert len(vc.queue) == 0

    # Shutdown cleanly
    runner.stop()
    commander.close()
    console.close()
    vc.shutdown()
    qt_app.processEvents()
    assert vc.engine.tracked_temp_files() == []
    assert list(temp_dir.glob("vision_tts_*.mp3")) == []


def test_real_edge_tts_synthesis_if_online(qt_app, tmp_path: Path):
    """Verify real edge-tts synthesis with en-US-GuyNeural (skips cleanly if offline)."""
    import edge_tts

    out_path = tmp_path / "live_probe.mp3"

    async def _probe() -> None:
        comm = edge_tts.Communicate(
            "VISION systems online.",
            voice=DEFAULT_VOICE,
            rate=DEFAULT_RATE,
            pitch=DEFAULT_PITCH,
        )
        await asyncio.wait_for(comm.save(str(out_path)), timeout=12.0)

    try:
        asyncio.run(_probe())
    except Exception as exc:
        pytest.skip(f"Edge TTS live network unavailable in test environment: {exc}")

    assert out_path.exists()
    assert out_path.stat().st_size > 1000


def test_hindi_detection_voice_routing_and_live_synthesis(qt_app, tmp_path: Path):
    # 1. Language detection for Devanagari Hindi, Hinglish, and pure English
    assert detect_speech_language("भोपाल की ताजा खबर बताओ") == "hi"
    assert detect_speech_language("mujhe aaj ki bhopal ki taza khabar btao") == "hi"
    assert detect_speech_language("Find the best local LLM for my RTX 4050 laptop.") == "en"

    # 2. SpeechQueue Unicode/Devanagari deduplication works without collapsing distinct Hindi sentences
    q = SpeechQueue()
    assert q.enqueue(SpeechItem("भोपाल की ताज़ा खबर तैयार है।", SpeechPriority.FINAL)).accepted is True
    assert q.enqueue(SpeechItem("भोपाल की ताज़ा खबर तैयार है।", SpeechPriority.FINAL)).accepted is False
    assert q.enqueue(SpeechItem("दिल्ली में आज मौसम साफ रहेगा।", SpeechPriority.HIGH)).accepted is True

    # 3. VoiceController automatically selects hi-IN-MadhurNeural when asked in Hindi/Hinglish
    captured_voices: list[tuple[str, str]] = []

    async def capture_synth(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        captured_voices.append((voice, text))
        await asyncio.sleep(0.01)
        out_path.write_bytes(_SILENT_MP3_BYTES)

    store = StateStore(db_path=tmp_path / "hindi_vc.db")
    vc = VoiceController(
        store=store,
        synthesizer_fn=capture_synth,
        final_settle_ms=50,
        progress_throttle_sec=0.0,
    )
    vc.engine._temp_dir = tmp_path / "hi_tts"
    vc.engine.speech_started.connect(
        lambda _rid, _t: QTimer.singleShot(
            20, lambda: vc.engine._on_media_status_changed(QMediaPlayer.MediaStatus.EndOfMedia)
        )
    )

    vc.on_task_started("mujhe aaj ki bhopal ki taza khabar btao")
    assert _pump_until(qt_app, lambda: len(captured_voices) >= 1, timeout_sec=3.0)
    assert captured_voices[0][0] == DEFAULT_HINDI_VOICE

    vc.on_task_completed(
        spoken_summary="भोपाल की ताज़ा खबरें आपकी स्क्रीन पर तैयार हैं। मुख्य अपडेट ट्रैफिक डायवर्जन और एसआईटी जांच से जुड़े हैं।",
    )
    assert _pump_until(qt_app, lambda: len(captured_voices) >= 2, timeout_sec=3.0)
    assert captured_voices[-1][0] == DEFAULT_HINDI_VOICE

    # Subsequent English task switches back to English JARVIS voice automatically
    before_en = len(captured_voices)
    vc.on_task_started("Compare RTX 4050 and RTX 4060 GPUs.")
    assert _pump_until(qt_app, lambda: len(captured_voices) > before_en, timeout_sec=3.0)
    assert captured_voices[-1][0] == DEFAULT_VOICE
    vc.shutdown()

    # 4. Real Edge TTS synthesis with hi-IN-MadhurNeural (skips if offline)
    import edge_tts

    hi_out = tmp_path / "live_hindi.mp3"

    async def _probe_hi() -> None:
        comm = edge_tts.Communicate(
            "नमस्ते, भोपाल की आज की ताज़ा खबरें आपकी स्क्रीन पर तैयार हैं।",
            voice=DEFAULT_HINDI_VOICE,
            rate=DEFAULT_RATE,
            pitch=DEFAULT_PITCH,
        )
        await asyncio.wait_for(comm.save(str(hi_out)), timeout=12.0)

    try:
        asyncio.run(_probe_hi())
    except Exception as exc:
        pytest.skip(f"Live Hindi Edge TTS unavailable: {exc}")

    assert hi_out.exists()
    assert hi_out.stat().st_size > 1000


def test_natural_multi_provider_tts_migration_and_fallback(qt_app, tmp_path: Path, monkeypatch):
    from vision.voice.tts_engine import EdgeTTSSynthesisWorker, resolve_tts_provider

    # 1. Legacy v1 VoiceSettings (GuyNeural, +26%/-5% rate, -2Hz pitch) migrate to natural defaults
    store = StateStore(db_path=tmp_path / "voice_mig.db")
    store.set_setting(
        "voice_settings_v1",
        {
            "enabled": True,
            "muted": False,
            "voice": "en-US-GuyNeural",
            "hindi_voice": "hi-IN-MadhurNeural",
            "rate": "+26%",
            "pitch": "-2Hz",
            "volume": 0.72,
            "user_name": "Abhishek",
        },
    )
    store.set_setting("voice_settings_migration_version", 1)
    migrated = store.load_voice_settings()
    assert migrated.voice == DEFAULT_VOICE
    assert migrated.rate == "+0%"
    assert migrated.pitch == "+0Hz"
    assert migrated.volume == 0.72
    assert migrated.user_name == "Abhishek"
    assert migrated.hindi_voice == "hi-IN-MadhurNeural"

    # Subsequent explicit user changes are preserved after migration
    custom = migrated.model_copy(update={"voice": "en-GB-RyanNeural", "rate": "+10%", "tts_provider": "gemini"})
    store.save_voice_settings(custom)
    assert store.load_voice_settings() == custom

    # 2. Provider resolution: auto picks Sarvam for Hindi, Gemini/ElevenLabs/OpenAI when keys exist, else Edge
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    assert resolve_tts_provider("auto", language="en") == ("edge", "")
    assert resolve_tts_provider("auto", language="hi", agent_provider="gemini", agent_api_key="AIzaKey")[0] == "gemini"
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-key")
    assert resolve_tts_provider("auto", language="hi") == ("sarvam", "sarvam-key")

    # 3. Studio provider failure falls back cleanly to Edge TTS without losing speech
    from vision.voice import tts_engine

    fallback_calls: list[tuple[str, str]] = []

    async def _fake_edge(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        fallback_calls.append((voice, text))
        out_path.write_bytes(_SILENT_MP3_BYTES)

    def _boom_gemini(*args, **kwargs):
        raise RuntimeError("Simulated Gemini quota error")

    monkeypatch.setattr(tts_engine, "default_edge_synthesize", _fake_edge)
    monkeypatch.setattr(tts_engine, "synthesize_gemini_tts_sync", _boom_gemini)

    out_file = tmp_path / "fallback_test.mp3"
    worker = EdgeTTSSynthesisWorker(
        request_id=99,
        text="नमस्ते, सब तैयार है।",
        voice=DEFAULT_HINDI_VOICE,
        rate="+0%",
        pitch="+0Hz",
        output_path=out_file,
        provider="gemini",
        api_key="dummy-gem-key",
        language="hi",
    )
    ready: list[str] = []
    worker.synthesis_ready.connect(lambda _rid, p: ready.append(p))
    worker.start()
    assert _pump_until(qt_app, lambda: len(ready) == 1, timeout_sec=3.0)
    worker.wait(1000)
    assert fallback_calls == [(DEFAULT_HINDI_VOICE, "नमस्ते, सब तैयार है।")]
    assert Path(ready[0]).exists()


def test_bottom_searchbar_hindi_query_uses_hindi_voice(qt_app, tmp_path: Path, monkeypatch):
    from vision.core.agent_orchestrator import AgentOrchestrator
    from vision.core.event_bus import EventBus
    from vision.core.models import AgentSettings

    monkeypatch.setenv("VISION_SKIP_AUTO_CLI_PROBE", "1")
    captured: list[tuple[str, str]] = []

    async def capture_synth(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        captured.append((voice, text))
        await asyncio.sleep(0.01)
        out_path.write_bytes(_SILENT_MP3_BYTES)

    cfg = VisionConfig(mcp_host="127.0.0.1", mcp_port=_free_port())
    store = StateStore(db_path=tmp_path / "hindi_bar.db")
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    bus = EventBus()

    vc = VoiceController(
        store=store,
        synthesizer_fn=capture_synth,
        final_settle_ms=30,
        progress_throttle_sec=0.0,
    )
    vc.engine._temp_dir = tmp_path / "hi_bar_tts"
    vc.bind_event_bus(bus)
    vc.engine.speech_started.connect(
        lambda _rid, _t: QTimer.singleShot(
            15, lambda: vc.engine._on_media_status_changed(QMediaPlayer.MediaStatus.EndOfMedia)
        )
    )
    ws.voice_controller = vc
    _register_bridge_handlers(bridge, mgr, voice_controller=vc)

    ao = AgentOrchestrator(
        store=store,
        bridge=bridge,
        voice_controller=vc,
        event_bus=bus,
        viz_manager=mgr,
    )
    ao.apply_settings(
        AgentSettings(provider="gemini", api_key="test-key", auto_project_hud=True, auto_speak_reply=True)
    )
    ao.set_llm_caller(
        lambda _sys, _q, _cfg: (
            '{"title": "DC Motor", "spoken_summary": "डीसी मोटर विद्युत ऊर्जा को यांत्रिक ऊर्जा में बदलती है।", '
            '"panels": [{"viz_type": "information", "title": "DC Motor", "content": {"summary": "DC motor basics"}}]}'
        )
    )
    ws.agent_orchestrator = ao

    cmd = CommanderWindow(ws, mgr, bridge, restore_last_urls=False)
    ws.commander_window = cmd

    # 1. Hinglish query in bottom search bar -> speaks with Hindi voice
    assert detect_speech_language("dc motor kya hota hai") == "hi"
    done: list[dict] = []
    ao.query_finished.connect(lambda _id, res: done.append(res))
    cmd.form7.lineEdit.setText("dc motor kya hota hai")
    cmd.ask_agent()

    assert _pump_until(qt_app, lambda: len(done) == 1 and len(captured) >= 1, timeout_sec=4.0)
    assert all(voice == DEFAULT_HINDI_VOICE for voice, _ in captured)

    # 2. Even if LLM spoken_summary contains English words for a Hindi searchbar query, Hindi voice is still used
    captured.clear()
    done.clear()
    ao.set_llm_caller(
        lambda _sys, _q, _cfg: (
            '{"title": "Tree DS", "spoken_summary": "A tree is a hierarchical data structure.", '
            '"panels": [{"viz_type": "information", "title": "Tree", "content": {"summary": "Tree basics"}}]}'
        )
    )
    cmd.form7.lineEdit.setText("मुझे ट्री के बारे में समझाओ")
    cmd.ask_agent()
    assert _pump_until(qt_app, lambda: len(done) == 1 and len(captured) >= 1, timeout_sec=4.0)
    assert all(voice == DEFAULT_HINDI_VOICE for voice, _ in captured)

    mgr.close_visualization(close_all=True)
    cmd.close()
    vc.shutdown()
    qt_app.processEvents()
