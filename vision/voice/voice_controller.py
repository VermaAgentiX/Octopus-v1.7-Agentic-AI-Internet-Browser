"""Central JARVIS VoiceController synchronizing VISION agent/HUD lifecycle with Edge TTS."""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from vision.core.models import VoiceSettings
from vision.core.storage import StateStore
from vision.voice.speech_preparer import (
    SpeechPreparer,
    TaskContextTracker,
    detect_speech_language,
    sanitize_for_speech,
)
from vision.voice.speech_queue import SpeechItem, SpeechPriority, SpeechQueue
from vision.voice.tts_engine import EdgeTTSEngine, SynthesizerFn


class VoiceController(QObject):
    """Coordinates SpeechQueue, EdgeTTSEngine, TaskContextTracker, and VISION HUD/UI events."""

    speaking_state_changed = Signal(bool, str)
    voice_state_changed = Signal(str, str)  # IDLE | LISTENING | PROCESSING | AGENT_ACTIVE | TOOL_EXECUTION | RESULT_AVAILABLE | SPEAKING | ERROR
    voice_settings_changed = Signal(object)
    voice_log = Signal(str, str)

    def __init__(
        self,
        store: StateStore,
        *,
        synthesizer_fn: SynthesizerFn | None = None,
        final_settle_ms: int = 650,
        progress_throttle_sec: float = 2.5,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.settings: VoiceSettings = store.load_voice_settings()

        self.engine = EdgeTTSEngine(
            voice=self.settings.voice,
            rate=self.settings.rate,
            pitch=self.settings.pitch,
            volume=self.settings.volume,
            muted=self.settings.muted,
            tts_provider=self.settings.tts_provider,
            tts_api_key=self.settings.tts_api_key,
            studio_voice=self.settings.studio_voice,
            synthesizer_fn=synthesizer_fn,
            parent=self,
        )
        try:
            agent_cfg = store.load_agent_settings()
            self.engine.set_agent_credentials(agent_cfg.provider, agent_cfg.api_key)
        except Exception:
            pass
        self.queue = SpeechQueue()
        self.tracker = TaskContextTracker(user_name=self.settings.user_name)
        self.preparer = SpeechPreparer()

        self._current_item: Optional[SpeechItem] = None
        self._current_request_id: Optional[int] = None
        self._app_state: str = "IDLE"
        self._bus_unsubs: list[Callable[[], None]] = []
        self._llm_summarizer: Optional[Callable[[dict[str, Any]], Optional[str]]] = None

        self._progress_throttle_sec = max(0.0, float(progress_throttle_sec))
        self._last_progress_spoken_at: float = 0.0
        self._last_hud_spoken_task_id: Optional[str] = None

        self._final_settle_ms = max(0, int(final_settle_ms))
        self._final_settle_timer = QTimer(self)
        self._final_settle_timer.setSingleShot(True)
        self._final_settle_timer.timeout.connect(self._flush_pending_final_summary)
        self._pending_final_context: Optional[dict[str, Any]] = None

        self.engine.speech_started.connect(self._on_engine_speech_started)
        self.engine.playback_finished.connect(self._on_engine_playback_finished)
        self.engine.playback_failed.connect(self._on_engine_failed)
        self.engine.synthesis_failed.connect(self._on_engine_failed)
        self.engine.speech_stopped.connect(self._on_engine_stopped)

    # --- Settings & Controls ---

    def set_llm_summarizer(
        self, fn: Optional[Callable[[dict[str, Any]], Optional[str]]]
    ) -> None:
        """Optionally attach an existing LLM summarizer callback (no extra API keys)."""
        self._llm_summarizer = fn

    def apply_settings(self, settings: VoiceSettings, *, persist: bool = True) -> None:
        """Apply updated voice settings to engine, tracker, and persistent storage."""
        was_enabled = self.settings.enabled
        self.settings = settings
        self.engine.set_voice(settings.voice)
        self.engine.set_rate(settings.rate)
        self.engine.set_pitch(settings.pitch)
        self.engine.set_volume(settings.volume)
        self.engine.set_muted(settings.muted)
        self.engine.set_tts_provider(settings.tts_provider)
        self.engine.set_tts_api_key(settings.tts_api_key)
        self.engine.set_studio_voice(settings.studio_voice)
        self.tracker.user_name = settings.user_name

        if persist:
            self.store.save_voice_settings(settings)

        if was_enabled and not settings.enabled:
            self.stop_speaking()

        self.voice_settings_changed.emit(settings)

    def set_enabled(self, enabled: bool) -> None:
        updated = self.settings.model_copy(update={"enabled": bool(enabled)})
        self.apply_settings(updated)
        self.voice_log.emit("VOICE", f"Voice intelligence {'enabled' if enabled else 'disabled'}")

    def set_muted(self, muted: bool) -> None:
        updated = self.settings.model_copy(update={"muted": bool(muted)})
        self.apply_settings(updated)
        self.voice_log.emit("VOICE", f"Audio output {'muted' if muted else 'unmuted'}")

    def set_volume(self, volume: float) -> None:
        clamped = max(0.0, min(1.0, float(volume)))
        updated = self.settings.model_copy(update={"volume": clamped})
        self.apply_settings(updated)

    def set_voice(self, voice: str) -> None:
        updated = self.settings.model_copy(update={"voice": voice})
        self.apply_settings(updated)

    def set_rate(self, rate: str) -> None:
        updated = self.settings.model_copy(update={"rate": rate})
        self.apply_settings(updated)

    def set_pitch(self, pitch: str) -> None:
        updated = self.settings.model_copy(update={"pitch": pitch})
        self.apply_settings(updated)

    def set_announce_progress(self, enabled: bool) -> None:
        updated = self.settings.model_copy(update={"announce_progress": bool(enabled)})
        self.apply_settings(updated)

    def set_announce_final_summary(self, enabled: bool) -> None:
        updated = self.settings.model_copy(update={"announce_final_summary": bool(enabled)})
        self.apply_settings(updated)

    def set_hindi_voice(self, voice: str) -> None:
        updated = self.settings.model_copy(update={"hindi_voice": voice})
        self.apply_settings(updated)

    def set_auto_detect_language(self, enabled: bool) -> None:
        updated = self.settings.model_copy(update={"auto_detect_language": bool(enabled)})
        self.apply_settings(updated)

    def _resolve_language_and_voice(
        self,
        text: str,
        *,
        language: str = "auto",
    ) -> tuple[str, Optional[str]]:
        active_lang = (
            self.tracker.active_context.language
            if self.tracker.active_context is not None
            else "auto"
        )
        if language in {"hi", "en"}:
            resolved_lang = language
        else:
            text_lang = detect_speech_language(text)
            if text_lang == "hi" or active_lang == "hi":
                resolved_lang = "hi"
            else:
                resolved_lang = "en"

        if self.settings.auto_detect_language and resolved_lang == "hi":
            return "hi", self.settings.hindi_voice
        return resolved_lang, None

    # --- Public Speech API ---

    def speak_text(
        self,
        text: str,
        *,
        priority: SpeechPriority = SpeechPriority.MEDIUM,
        category: str = "update",
        task_id: str | None = None,
        allow_duplicate: bool = False,
        bypass_preferences: bool = False,
        language: str = "auto",
        voice_override: str | None = None,
    ) -> bool:
        """Queue and speak `text` respecting priority, deduplication, and user settings."""
        if not self.settings.enabled:
            return False

        if not bypass_preferences:
            if priority == SpeechPriority.LOW and not self.settings.announce_progress:
                return False
            if priority == SpeechPriority.FINAL and not self.settings.announce_final_summary:
                return False

        clean_text = sanitize_for_speech(text)
        if not clean_text:
            return False

        if priority == SpeechPriority.FINAL:
            # Explicit final summary supersedes any pending auto-generated summary
            self._final_settle_timer.stop()
            self._pending_final_context = None

        resolved_lang, auto_voice = self._resolve_language_and_voice(clean_text, language=language)
        final_voice = voice_override or auto_voice

        item = SpeechItem(
            text=clean_text,
            priority=SpeechPriority(priority),
            category=category,
            task_id=task_id,
            allow_duplicate=allow_duplicate,
            language=resolved_lang,
            voice_override=final_voice,
        )
        outcome = self.queue.enqueue(item, current_item=self._current_item)
        if not outcome.accepted:
            return False

        if outcome.preempt_current:
            self.engine.stop()
            self._current_item = None
            self._current_request_id = None

        if self._current_item is None and not self.engine.is_busy():
            self._dispatch_next()
        return True

    def speak_task_context(
        self,
        task_context: dict[str, Any],
        *,
        priority: SpeechPriority | None = None,
        allow_duplicate: bool = False,
    ) -> bool:
        """Prepare natural speech from a structured `task_context` dict and speak it."""
        if not self.settings.enabled:
            return False

        hud_type = str(task_context.get("hud_type") or "progress").lower()
        status = str(task_context.get("task_status") or "in_progress").lower()

        if priority is None:
            if hud_type == "final" or status in {"completed", "partial", "failed"}:
                priority = SpeechPriority.FINAL
            elif hud_type == "alert" or status == "failed":
                priority = SpeechPriority.HIGH
            elif hud_type == "init" or status == "started":
                priority = SpeechPriority.MEDIUM
            else:
                priority = SpeechPriority.LOW

        if priority == SpeechPriority.LOW and not self.settings.announce_progress:
            return False
        if priority == SpeechPriority.FINAL and not self.settings.announce_final_summary:
            return False

        spoken = self.preparer.prepare_speech(
            task_context,
            llm_summarizer=self._llm_summarizer,
            user_name=self.settings.user_name,
        )
        if not spoken:
            return False

        ctx_lang = str(task_context.get("language") or "auto")
        if ctx_lang not in {"hi", "en"}:
            ctx_lang = detect_speech_language(
                f"{task_context.get('user_request', '')} {spoken}"
            )

        return self.speak_text(
            spoken,
            priority=priority,
            category=hud_type,
            task_id=str(task_context.get("task_id") or "") or None,
            allow_duplicate=allow_duplicate,
            language=ctx_lang,
        )

    def stop_speaking(self) -> None:
        """Immediately stop current speech, cancel pending summaries, and clear the queue."""
        self._final_settle_timer.stop()
        self._pending_final_context = None
        self.queue.clear()
        self._current_item = None
        self._current_request_id = None
        self.engine.stop()
        self.speaking_state_changed.emit(False, "")
        self.voice_log.emit("VOICE", "Speech stopped and queue cleared")

    def pause_for_microphone(self) -> None:
        """Stop TTS output before activating voice input microphone."""
        if self.engine.is_busy() or len(self.queue) > 0:
            self.stop_speaking()

    # --- Task & HUD Lifecycle Synchronization ---

    def on_task_started(
        self,
        user_request: str,
        *,
        task_id: str | None = None,
        plan_summary: str = "",
        announce: bool = True,
        language: str = "auto",
    ) -> str:
        """Record task start and optionally speak a short context-aware acknowledgment."""
        self._final_settle_timer.stop()
        self._pending_final_context = None
        ctx = self.tracker.start_task(
            user_request,
            task_id=task_id,
            plan_summary=plan_summary,
            language=language,
        )
        if announce and self.settings.enabled:
            self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.MEDIUM)
        return ctx.task_id

    def on_task_progress(
        self,
        action: str,
        *,
        result: str | None = None,
        hud_title: str | None = None,
        viz_type: str | None = None,
        success: bool = True,
        important: bool = False,
        announce: bool = True,
    ) -> None:
        """Record intermediate progress and speak a concise update (throttled for routine updates)."""
        ctx = self.tracker.record_action(
            action,
            success=success,
            result=result,
            hud_title=hud_title,
            viz_type=viz_type,
        )
        if not announce or not self.settings.enabled:
            return
        if not success or important:
            self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.HIGH)
            return
        if not self.settings.announce_progress:
            return

        now = time.monotonic()
        if (now - self._last_progress_spoken_at) < self._progress_throttle_sec:
            return
        self._last_progress_spoken_at = now
        self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.LOW)

    def on_task_completed(
        self,
        *,
        final_response: str = "",
        important_results: list[str] | None = None,
        status: str | None = None,
        user_request: str | None = None,
        spoken_summary: str | None = None,
        language: str | None = None,
    ) -> None:
        """Finalize task context and speak the intelligent final summary."""
        self._final_settle_timer.stop()
        self._pending_final_context = None
        ctx = self.tracker.finalize_task(
            status=status,
            final_response=final_response,
            important_results=important_results,
            user_request=user_request,
            language=language,
        )
        if not self.settings.enabled or not self.settings.announce_final_summary:
            return

        if spoken_summary and spoken_summary.strip():
            self.speak_text(
                spoken_summary,
                priority=SpeechPriority.FINAL,
                category="final",
                task_id=ctx.task_id,
                language=ctx.language,
            )
            return

        self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.FINAL)

    def on_hud_event(self, action: str, data: dict[str, Any], result: dict[str, Any] | None = None) -> None:
        """Synchronize voice intelligence with VISION MCP / HUD bridge events."""
        if not self.settings.enabled:
            return

        if action == "viz.present":
            self._handle_present_event(data, result or {})
        elif action == "viz.create":
            self._handle_create_event(data, result or {})
        elif action == "viz.update":
            self._handle_update_event(data)
        elif action == "app.notify":
            self._handle_notify_event(data)
        elif action == "tool.error":
            err_msg = str(data.get("error") or "An operation failed.")
            tool_name = str(data.get("action") or "tool")
            ctx = self.tracker.record_action(
                f"{tool_name} failed: {err_msg}",
                success=False,
            )
            self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.HIGH)

    def _handle_present_event(self, data: dict[str, Any], result: dict[str, Any]) -> None:
        title = str(data.get("title") or "Holographic Presentation")
        plan_summary = str(data.get("plan_summary") or "")
        interactions = data.get("interactions") or {}
        panels = data.get("panels") or []
        user_req = str(interactions.get("user_request") or "")
        hud_type = str(interactions.get("hud_type") or "").lower()
        explicit_speech = str(interactions.get("speech_summary") or "").strip()
        req_lang = str(interactions.get("language") or "auto").lower()

        if self.tracker.active_context is None or self.tracker.active_context.task_status in {"completed", "failed"}:
            self.tracker.start_task(user_req or title, plan_summary=plan_summary, language=req_lang)
        elif user_req:
            self.tracker.active_context.user_request = sanitize_for_speech(user_req)
            if req_lang in {"hi", "en"}:
                self.tracker.active_context.language = req_lang
            elif detect_speech_language(user_req) == "hi":
                self.tracker.active_context.language = "hi"

        highlights: list[str] = []
        summary_chunks: list[str] = []
        if plan_summary:
            summary_chunks.append(plan_summary)

        if panels:
            for panel in panels:
                p_title = str(panel.get("title") or title)
                p_type = str(panel.get("viz_type") or "information")
                content = panel.get("content") or {}
                self.tracker.record_action(
                    f"projected {p_title}",
                    hud_title=p_title,
                    viz_type=p_type,
                )
                self._extract_payload_highlights(p_type, content, highlights, summary_chunks)
        else:
            vtype = str(data.get("viz_type") or "information")
            content = data.get("content") or {}
            self.tracker.record_action(
                f"projected {title}",
                hud_title=title,
                viz_type=vtype,
            )
            self._extract_payload_highlights(vtype, content, highlights, summary_chunks)

        if hud_type == "init":
            self.speak_task_context(self.tracker.active_context.to_dict(), priority=SpeechPriority.MEDIUM)
            return

        if hud_type == "progress":
            self.on_task_progress(
                f"updated {title}",
                result=highlights[0] if highlights else None,
                hud_title=title,
            )
            return

        if explicit_speech:
            self.on_task_completed(
                final_response=" ".join(summary_chunks),
                important_results=highlights,
                spoken_summary=explicit_speech,
                language=req_lang if req_lang in {"hi", "en"} else None,
            )
            return

        # Default for present_visualization: schedule coalesced final summary after HUD settles
        ctx = self.tracker.finalize_task(
            final_response=" ".join(summary_chunks),
            important_results=highlights,
        )
        self._schedule_final_summary(ctx.to_dict())

    def _handle_create_event(self, data: dict[str, Any], _result: dict[str, Any]) -> None:
        vtype = str(data.get("viz_type") or "information")
        title = str(data.get("title") or vtype)
        payload = data.get("payload") or {}

        # Circular scanner in SCANNING/ANALYZING mode represents task initialization / live scan
        if vtype == "circular_scanner":
            status_text = str(payload.get("status") or "").upper()
            if any(tok in status_text for tok in ("SCAN", "INIT", "ANALYZ", "SEARCH")):
                ctx = self.tracker.active_context
                if ctx is None or ctx.task_status in {"completed", "failed"}:
                    self.on_task_started(title, plan_summary=f"Running {title} scanner.")
                else:
                    self.on_task_progress(f"activated {title} scanner", hud_title=title, viz_type=vtype)
                return

        highlights: list[str] = []
        summary_chunks: list[str] = []
        self._extract_payload_highlights(vtype, payload, highlights, summary_chunks)

        ctx = self.tracker.record_action(
            f"displayed {title}",
            result=highlights[0] if highlights else None,
            hud_title=title,
            viz_type=vtype,
        )

        # If this HUD carries rich final conclusions (information, research, comparison),
        # schedule a coalesced final summary; otherwise speak a concise progress update.
        if vtype in {"information", "research", "comparison"} and (highlights or summary_chunks):
            final_ctx = self.tracker.finalize_task(
                final_response=" ".join(summary_chunks),
                important_results=highlights,
            )
            self._schedule_final_summary(final_ctx.to_dict())
        else:
            now = time.monotonic()
            if (now - self._last_progress_spoken_at) >= self._progress_throttle_sec:
                self._last_progress_spoken_at = now
                self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.LOW)

    def _handle_update_event(self, data: dict[str, Any]) -> None:
        viz_id = str(data.get("viz_id") or "HUD")
        title = str(data.get("title") or viz_id)
        payload = data.get("payload") or {}
        highlights: list[str] = []
        summary_chunks: list[str] = []
        self._extract_payload_highlights("information", payload, highlights, summary_chunks)
        self.on_task_progress(
            f"updated {title}",
            result=highlights[0] if highlights else None,
            hud_title=title,
        )

    def _handle_notify_event(self, data: dict[str, Any]) -> None:
        title = str(data.get("title") or "")
        message = str(data.get("message") or "")
        level = str(data.get("level") or "info").lower()
        if not message.strip():
            return

        if level == "error":
            ctx = self.tracker.record_action(message, success=False, hud_title=title)
            self.speak_task_context(ctx.to_dict(), priority=SpeechPriority.HIGH)
        elif level == "warning":
            self.speak_text(message, priority=SpeechPriority.HIGH, category="alert")
        elif level == "success":
            ctx = self.tracker.ensure_active(title)
            self.tracker.record_action(title or "operation completed", result=message)
            self.speak_text(message, priority=SpeechPriority.HIGH, category="update")
        else:
            lower = message.lower()
            if any(k in lower for k in ("analyz", "search", "initializ", "starting")):
                if self.tracker.active_context is None or self.tracker.active_context.task_status in {"completed", "failed"}:
                    self.tracker.start_task(message)
                self.speak_text(message, priority=SpeechPriority.MEDIUM, category="init")
            else:
                self.speak_text(message, priority=SpeechPriority.LOW, category="progress")

    @staticmethod
    def _extract_payload_highlights(
        viz_type: str,
        payload: dict[str, Any],
        highlights: list[str],
        summary_chunks: list[str],
    ) -> None:
        if not isinstance(payload, dict):
            return
        if payload.get("summary"):
            summary_chunks.append(str(payload["summary"]))
        if payload.get("verdict"):
            highlights.append(str(payload["verdict"]))
        if payload.get("subtitle"):
            summary_chunks.append(str(payload["subtitle"]))

        findings = payload.get("findings") or []
        if isinstance(findings, list):
            for f in findings[:2]:
                if isinstance(f, dict) and f.get("claim"):
                    highlights.append(str(f["claim"]))

        kpis = payload.get("kpis") or []
        if isinstance(kpis, list) and kpis:
            kpi_parts = [
                f"{k.get('label')}: {k.get('value')}"
                for k in kpis[:2]
                if isinstance(k, dict) and k.get("label") is not None
            ]
            if kpi_parts:
                highlights.append(", ".join(kpi_parts))

        if viz_type == "comparison" and not payload.get("verdict"):
            entities = payload.get("entities") or []
            names = [str(e.get("name")) for e in entities[:3] if isinstance(e, dict) and e.get("name")]
            if names:
                highlights.append(f"Compared {', '.join(names)}")

    def _schedule_final_summary(self, task_context: dict[str, Any]) -> None:
        self._pending_final_context = task_context
        if self._final_settle_ms <= 0:
            self._flush_pending_final_summary()
        else:
            self._final_settle_timer.start(self._final_settle_ms)

    @Slot()
    def _flush_pending_final_summary(self) -> None:
        ctx = self._pending_final_context
        self._pending_final_context = None
        if ctx is not None:
            self.speak_task_context(ctx, priority=SpeechPriority.FINAL)

    # --- Classic VISION Browser / Search Hooks ---

    def on_ui_search_started(self, query: str, *, mode: str = "multi_search", pane_count: int = 0) -> str:
        """Speak initialization update when the user triggers a search or Google Explore."""
        clean_q = sanitize_for_speech(query)
        q_lang = detect_speech_language(clean_q) if clean_q else "auto"
        tid = self.on_task_started(
            clean_q if q_lang == "hi" else (f"Search for {clean_q}" if clean_q else "Multi-pane web search"),
            plan_summary=f"Launching {mode.replace('_', ' ')} across {max(1, pane_count)} browser panes.",
            announce=True,
            language=q_lang,
        )
        if mode == "multi_search" and pane_count > 0:
            self.on_task_completed(
                important_results=[
                    f"{clean_q} के लिए {pane_count} खोज विंडो खोल दी गई हैं।"
                    if q_lang == "hi"
                    else f"Dispatched {clean_q} across {pane_count} search panes."
                ],
                user_request=clean_q,
                language=q_lang,
            )
        return tid

    def on_ui_search_completed(
        self,
        query: str,
        *,
        result_count: int,
        error: str | None = None,
    ) -> None:
        """Speak completion or error summary when Google Explore finishes."""
        if error:
            self.tracker.record_action(f"Google Explore failed: {error}", success=False)
            self.on_task_completed(status="failed", user_request=query)
            return
        if result_count <= 0:
            self.tracker.record_action("Google Explore returned no results", success=False)
            self.on_task_completed(
                status="partial",
                final_response="No direct results were loaded.",
                user_request=query,
            )
            return
        self.tracker.record_action(f"loaded {result_count} web sources")
        self.on_task_completed(
            important_results=[f"Loaded {result_count} top web results across your browser panes."],
            user_request=query,
        )

    # --- Engine Queue Pumping ---

    @property
    def app_state(self) -> str:
        return self._app_state

    def set_app_state(self, state: str, caption: str = "") -> None:
        self._app_state = state
        self.voice_state_changed.emit(state, caption)

    def bind_event_bus(self, event_bus: Any) -> None:
        """Synchronize voice state transitions with progressive EventBus events."""
        self._bus_unsubs.extend(
            [
                event_bus.subscribe("query.submitted", self._on_bus_query_submitted),
                event_bus.subscribe("query.intent", lambda e: self.set_app_state("AGENT_ACTIVE", f"Mode: {e.payload.get('category', 'agent')}")),
                event_bus.subscribe("agent.tool", lambda e: self.set_app_state("TOOL_EXECUTION", f"Tool: {e.payload.get('tool', 'active')}")),
                event_bus.subscribe("agent.sources", lambda e: self._on_bus_sources(e.payload.get("sources") or [])),
                event_bus.subscribe("agent.final", lambda _e: self.set_app_state("RESULT_AVAILABLE", "Results ready")),
                event_bus.subscribe("agent.error", lambda e: self.set_app_state("ERROR", str(e.payload.get("error") or "Error"))),
                event_bus.subscribe("agent.cancelled", lambda _e: self.set_app_state("IDLE", "Cancelled")),
            ]
        )

    def _on_bus_query_submitted(self, evt: Any) -> None:
        q = str((getattr(evt, "payload", None) or {}).get("query") or "").strip()
        if q:
            lang = detect_speech_language(q)
            self.tracker.start_task(q, task_id=getattr(evt, "request_id", None) or None, language=lang)
        self.set_app_state("PROCESSING", "Analyzing request")

    def _on_bus_sources(self, sources: list[dict[str, Any]]) -> None:
        if not sources or not self.settings.enabled or not self.settings.announce_progress:
            return
        if not self.engine.is_busy():
            count = len(sources)
            active_lang = (
                self.tracker.active_context.language
                if self.tracker.active_context is not None
                else "auto"
            )
            if active_lang == "hi":
                msg = f"मुझे {count} संबंधित स्रोत मिले हैं।"
                self.speak_text(msg, priority=SpeechPriority.LOW, category="progress", language="hi")
            else:
                self.speak_text(
                    f"I've found {count} relevant source{'s' if count != 1 else ''}.",
                    priority=SpeechPriority.LOW,
                    category="progress",
                )

    def _dispatch_next(self) -> None:
        if not self.settings.enabled:
            self.queue.clear()
            return
        next_item = self.queue.pop_next()
        if next_item is None:
            self._current_item = None
            self._current_request_id = None
            self.speaking_state_changed.emit(False, "")
            if self._app_state == "SPEAKING":
                self.set_app_state("IDLE", "")
            return

        self._current_item = next_item
        req_id = self.engine.speak(
            next_item.text,
            voice=next_item.voice_override,
            language=next_item.language or "en",
        )
        if req_id is None:
            self._current_item = None
            self._dispatch_next()
            return
        self._current_request_id = req_id
        used_voice = next_item.voice_override or self.engine.voice
        self.voice_log.emit("VOICE", f"[{next_item.priority.name} · {used_voice}] {next_item.text}")

    @Slot(int, str)
    def _on_engine_speech_started(self, request_id: int, text: str) -> None:
        if request_id != self._current_request_id:
            return
        self.set_app_state("SPEAKING", text[:48])
        self.speaking_state_changed.emit(True, text)

    @Slot(int)
    def _on_engine_playback_finished(self, request_id: int) -> None:
        if request_id != self._current_request_id:
            return
        self._current_item = None
        self._current_request_id = None
        self._dispatch_next()

    @Slot(int, str)
    def _on_engine_failed(self, request_id: int, error_msg: str) -> None:
        self.voice_log.emit("VOICE_ERR", error_msg)
        if request_id != self._current_request_id:
            return
        self._current_item = None
        self._current_request_id = None
        self.set_app_state("ERROR", error_msg[:48])
        self._dispatch_next()

    @Slot()
    def _on_engine_stopped(self) -> None:
        self.speaking_state_changed.emit(False, "")
        self.set_app_state("IDLE", "")

    def shutdown(self) -> None:
        """Stop timers, clear queued speech, and cleanly tear down TTS engine."""
        for unsub in self._bus_unsubs:
            try:
                unsub()
            except Exception:
                pass
        self._bus_unsubs.clear()
        self._final_settle_timer.stop()
        self._pending_final_context = None
        self.queue.clear()
        self._current_item = None
        self._current_request_id = None
        self.engine.shutdown()
