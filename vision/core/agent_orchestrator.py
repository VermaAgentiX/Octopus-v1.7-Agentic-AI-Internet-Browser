"""Progressive streaming AI Agent Orchestrator with Antigravity SDK, Gemini, OpenAI, and MCP."""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Signal

from vision.bridge.qt_bridge import GuiCommandBridge
from vision.core.async_manager import AsyncManager
from vision.core.context_manager import ContextManager
from vision.core.contextual_knowledge import ContextualKnowledgeEngine
from vision.core.event_bus import EventBus
from vision.core.intent_router import IntentClassification, IntentRouter
from vision.core.models import AgentSettings, PresentVisualizationRequest
from vision.core.performance_manager import PerformanceManager
from vision.core.search_service import SearchService
from vision.core.storage import StateStore
from vision.presentation.hud_router import HUDPresentationRouter
from vision.presentation.information_engine import InformationPresentationEngine
from vision.providers.antigravity import (
    AntigravityAgentController,
    AntigravityAuthManager,
    AntigravityCliManager,
    AntigravityModelManager,
)
from vision.voice.speech_preparer import detect_speech_language

LLMCallerFn = Callable[[str, str, AgentSettings], str]

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", flags=re.IGNORECASE)
_THINK_TAG_RE = re.compile(
    r"<(?:think|thought|reasoning|scratchpad)\b[^>]*>[\s\S]*?</(?:think|thought|reasoning|scratchpad)>",
    flags=re.IGNORECASE,
)

_SYSTEM_PROMPT = """You are J.A.R.V.I.S., the AI intelligence core of VISION Spatial HUD.
Respond to the user's question with a concise spoken summary AND structured spatial HUD panels.

Return ONLY valid JSON matching this schema:
{
  "title": "Short Presentation Title",
  "plan_summary": "1-sentence rationale for chosen panels",
  "spoken_summary": "Natural 1-3 sentence spoken answer for J.A.R.V.I.S. (match user language: English or Hindi)",
  "panels": [
    {
      "viz_type": "information",
      "title": "Panel Title",
      "zone": "center",
      "emphasis": "primary",
      "content": {
        "summary": "Clear explanation...",
        "facts": [{"label": "Key", "value": "Value"}],
        "sections": [{"heading": "Details", "bullets": ["Point 1", "Point 2"]}],
        "tags": ["topic"]
      }
    }
  ]
}

Available viz_types and content fields:
- "information": {"summary", "facts": [{"label","value"}], "sections": [{"heading","bullets"}], "tags"}
- "research": {"query", "summary", "overall_confidence": 0.0-1.0, "findings": [{"claim","evidence","status"}], "results": [{"title","url","verified"}]}
- "circular_scanner": {"core_title", "core_value", "core_subtitle", "status", "scan_mode": "orbit", "metrics": [{"label","value","unit","percent","status"}]}
- "diagram": {"diagram_type": "flowchart", "mermaid_code": "flowchart LR\\n  A-->B", "caption": "..."}
- "knowledge_graph": {"nodes": [{"id","label","group","description"}], "edges": [{"source","target","label"}], "layout": "cose"}
- "comparison": {"entities": [{"id","name","badge","pros":[],"cons":[]}], "criteria": [{"key","label","unit","higher_is_better"}], "values": {"id": {"key": "val"}}, "verdict": "..."}
- "timeline": {"events": [{"id","date","title","summary","category"}], "orientation": "horizontal"}
- "chart": {"chart_type": "bar|line|area|pie|radar", "x_label": "...", "y_label": "...", "series": [{"name","x":[],"y":[]}]}
- "dashboard": {"subtitle": "...", "kpis": [{"label","value","delta","trend"}], "widgets": [{"title","kind","span","config"}]}
- "code": {"files": [{"filename","language","code","highlights":[],"notes"}]}
- "code_diff": {"files": [{"filename","old_code","new_code","diff_text"}], "summary"}
- "debugger": {"error_type","message","frames": [{"file","line","function","code_context"}], "suggestion"}
- "architecture_map": {"nodes": [{"id","label","layer","description"}], "edges": [{"source","target","protocol"}]}
- "api_explorer": {"base_url","endpoints": [{"method","path","summary","status_code","latency_ms"}]}
- "database_explorer": {"engine","database_name","tables": [{"name","columns"}], "relationships": []}
- "data_table": {"columns": [{"key","label"}], "rows": [{}]}
- "decision_matrix": {"alternatives": [{"id","name"}], "criteria": [{"key","label","weight"}], "scores": {}, "measured_fields": [], "estimated_fields": []}
- "workflow_simulator": {"workflow_name","states": [{"id","label","kind"}], "transitions": [{"from_state","to_state"}]}
- "document_viewer": {"document_title","summary","sections": [{"heading","content"}], "citations": []}
- "webpage": {"url": "https://...", "zoom": 0.85, "pinned": false}  (Opens live webpage inside VISION Multi-Search Browser HUD)

Source Attribution: Attach "sources": [{"title", "url", "source", "snippet", "credibility", "verified"}] on any panel (and "source_url" on findings/facts/timeline events/graph nodes) so users can click to inspect the original online source inside VISION's Browser HUD.

Zones: "center", "top_left", "top_center", "top_right", "left", "right", "bottom_left", "bottom", "bottom_right".
Presentation Policy: Simple questions use 1 compact HUD; research tasks prioritize evidence/sources/document_viewer; coding tasks prioritize code/code_diff/debugger/architecture_map/api_explorer; analytics tasks prioritize dashboard/chart/data_table/decision_matrix.
"""

_STREAM_TEXT_PROMPT = """You are J.A.R.V.I.S., the intelligent AI assistant for VISION HUD.
Provide a crisp, structured, factual Markdown answer directly to the user's request.
- Lead immediately with the core answer or key findings (never expose internal reasoning).
- Use concise headings, bullet points, comparison tables, or fenced code/mermaid blocks when helpful.
- If verified search sources are supplied in context, cite them accurately without inventing URLs or numbers.
"""


def _strip_private_thoughts(text: str) -> str:
    return _THINK_TAG_RE.sub("", text or "").strip()


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract a JSON object from raw LLM output, stripping optional code fences."""
    cleaned = _strip_private_thoughts(raw_text)
    if not cleaned:
        return None
    fence = _JSON_FENCE_RE.search(cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None


class AgentOrchestrator(QObject):
    """Handles progressive streaming agent queries via Antigravity, Gemini, OpenAI, or MCP."""

    query_started = Signal(str, str)              # req_id, query
    query_intent_ready = Signal(str, dict)        # req_id, IntentClassification dict
    query_status_changed = Signal(str, str, str)  # req_id, status_msg, stage
    partial_text_received = Signal(str, str, str) # req_id, chunk, accumulated
    sources_received = Signal(str, list)          # req_id, sources
    structured_data_received = Signal(str, dict)  # req_id, presentation bundle summary
    tool_activity_received = Signal(str, dict)    # req_id, tool event dict
    query_finished = Signal(str, dict)            # req_id, result
    query_failed = Signal(str, str)               # req_id, error
    query_cancelled = Signal(str)                 # req_id
    agent_log = Signal(str, str)                  # tag, message
    settings_changed = Signal(object)             # AgentSettings

    def __init__(
        self,
        store: StateStore,
        bridge: GuiCommandBridge,
        *,
        voice_controller: Any = None,
        visual_engine: Any = None,
        event_bus: Optional[EventBus] = None,
        performance_manager: Optional[PerformanceManager] = None,
        async_manager: Optional[AsyncManager] = None,
        context_manager: Optional[ContextManager] = None,
        intent_router: Optional[IntentRouter] = None,
        search_service: Optional[SearchService] = None,
        knowledge_engine: Optional[ContextualKnowledgeEngine] = None,
        antigravity_controller: Optional[AntigravityAgentController] = None,
        viz_manager: Any = None,
        llm_caller: Optional[LLMCallerFn] = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.bridge = bridge
        self.viz_manager = viz_manager
        self.voice_controller = voice_controller
        self.visual_engine = visual_engine
        self.event_bus = event_bus or EventBus(self)
        self.perf = performance_manager or PerformanceManager(self)
        self.async_mgr = async_manager or AsyncManager.global_instance()
        self.context_mgr = context_manager or ContextManager()
        self.intent_router = intent_router or IntentRouter()
        self.search_service = search_service or SearchService(async_manager=self.async_mgr)
        self.presentation_engine = InformationPresentationEngine()
        self.hud_router = HUDPresentationRouter()
        self.knowledge_engine = knowledge_engine or ContextualKnowledgeEngine(
            intent_router=self.intent_router,
            preference_engine=self.hud_router.preference_engine,
            search_service=self.search_service,
        )
        self._llm_caller = llm_caller
        self.settings: AgentSettings = store.load_agent_settings()

        if antigravity_controller is not None:
            self.antigravity_controller = antigravity_controller
            self.antigravity_cli = antigravity_controller.cli
            self.antigravity_auth = antigravity_controller.auth
            self.antigravity_models = antigravity_controller.models
        else:
            self.antigravity_cli = AntigravityCliManager()
            self.antigravity_auth = AntigravityAuthManager(
                self.antigravity_cli, async_manager=self.async_mgr, parent=self
            )
            self.antigravity_models = AntigravityModelManager(
                self.antigravity_cli, async_manager=self.async_mgr, parent=self
            )
            self.antigravity_controller = AntigravityAgentController(
                self.antigravity_cli,
                self.antigravity_auth,
                self.antigravity_models,
                async_manager=self.async_mgr,
                default_timeout_sec=float(self.settings.antigravity_timeout_sec),
                parent=self,
            )
        if self.settings.antigravity_model:
            self.antigravity_controller.set_selected_model(self.settings.antigravity_model)
        if self.settings.antigravity_conversation_id:
            self.antigravity_controller.set_conversation_id(self.settings.antigravity_conversation_id)

        self._queue_lock = threading.Lock()
        self._pending_requests: list[dict[str, Any]] = []
        self._request_records: dict[str, dict[str, Any]] = {}
        self._cancel_flags: dict[str, threading.Event] = {}

    def apply_settings(self, settings: AgentSettings, *, persist: bool = True) -> None:
        self.settings = settings
        if self.antigravity_controller is not None:
            self.antigravity_controller.default_timeout_sec = max(10.0, float(settings.antigravity_timeout_sec))
            if settings.antigravity_model:
                self.antigravity_controller.set_selected_model(settings.antigravity_model)
            if settings.antigravity_conversation_id != self.antigravity_controller.conversation_id:
                self.antigravity_controller.set_conversation_id(settings.antigravity_conversation_id)
        if persist:
            self.store.save_agent_settings(settings)
        self.settings_changed.emit(settings)
        self.agent_log.emit("AGENT", f"Agent settings updated (provider={settings.provider})")

    def set_llm_caller(self, fn: Optional[LLMCallerFn]) -> None:
        self._llm_caller = fn

    def queue_user_request(self, query: str, *, source: str = "searchbar") -> dict[str, Any]:
        """Store a user request in the thread-safe MCP prompt queue."""
        item = {
            "request_id": f"req-{uuid.uuid4().hex[:8]}",
            "query": query.strip(),
            "source": source,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._queue_lock:
            self._pending_requests.append(item)
            if len(self._pending_requests) > 50:
                self._pending_requests = self._pending_requests[-50:]
        return dict(item)

    def get_pending_requests(self, *, clear: bool = True) -> list[dict[str, Any]]:
        """Return queued user requests for external MCP agents (optionally clearing)."""
        with self._queue_lock:
            items = [dict(x) for x in self._pending_requests]
            if clear:
                self._pending_requests.clear()
        return items

    def resolve_provider(self) -> tuple[str, str, str, str]:
        """Return (provider, api_key, model, base_url) without slow network probes or Ollama fallback."""
        s = self.settings
        prov = s.provider
        key = (s.api_key or "").strip()

        if prov == "mcp_only":
            return ("mcp_only", "", "", "")

        if prov == "auto":
            gem_env = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
            oai_env = os.environ.get("OPENAI_API_KEY") or ""
            if key.startswith("AIza") or (not key and gem_env):
                prov = "gemini"
                key = key or gem_env
            elif key.startswith("sk-") or (not key and oai_env):
                prov = "openai"
                key = key or oai_env
            elif key:
                prov = "gemini"
            else:
                prov = "mcp_only"

        if prov == "antigravity":
            resolved_key = key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
            resolved_model = (s.antigravity_model or s.model or "").strip()
            return (
                "antigravity",
                resolved_key,
                resolved_model,
                (s.base_url or "").strip(),
            )
        if prov == "gemini":
            resolved_key = key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
            return (
                "gemini" if resolved_key else "mcp_only",
                resolved_key,
                (s.model or "gemini-2.5-flash").strip(),
                (s.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/"),
            )
        if prov == "openai":
            resolved_key = key or os.environ.get("OPENAI_API_KEY") or ""
            return (
                "openai" if resolved_key else "mcp_only",
                resolved_key,
                (s.model or "gpt-4o-mini").strip(),
                (s.base_url or "https://api.openai.com/v1").rstrip("/"),
            )
        if prov == "ollama":
            return (
                "ollama",
                "",
                (s.model or "llama3.2").strip(),
                (s.base_url or "http://127.0.0.1:11434").rstrip("/"),
            )
        return ("mcp_only", "", "", "")

    def arm_clear_before_next_hud(self, *, allow_bridge: bool = False) -> bool:
        """Arm deferred closing of previous HUDs right before new HUDs are shown (not during thinking)."""
        if self.viz_manager is not None and hasattr(self.viz_manager, "arm_clear_before_next_hud"):
            self.viz_manager.arm_clear_before_next_hud()
            return True
        if allow_bridge and threading.current_thread() is not threading.main_thread() and self.bridge.has_handler("viz.arm_clear"):
            self.bridge.dispatch_sync("viz.arm_clear", {})
            return True
        return False

    def ask(
        self,
        query: str,
        *,
        source: str = "searchbar",
        session_id: str | None = None,
    ) -> str:
        """Immediately classify intent, emit FUI status, and run progressive execution off the GUI thread."""
        cleaned = (query or "").strip()
        req_id = f"ask-{uuid.uuid4().hex[:8]}"
        if not cleaned:
            return req_id

        armed_upfront = self.arm_clear_before_next_hud(allow_bridge=False)
        sid = session_id or self.context_mgr.active_session_id
        self.perf.begin_query(req_id, cleaned)
        cancel_flag = threading.Event()

        with self._queue_lock:
            self._cancel_flags[req_id] = cancel_flag
            self._request_records[req_id] = {
                "query": cleaned,
                "source": source,
                "session_id": sid,
            }

        self.perf.mark_event(req_id, "submission_feedback_at")
        self.query_started.emit(req_id, cleaned)
        self.event_bus.publish(
            "query.submitted",
            {"query": cleaned, "source": source, "session_id": sid},
            request_id=req_id,
        )

        intent = self.intent_router.classify(cleaned)
        intent_dict = {
            "category": intent.category,
            "execution_mode": intent.execution_mode,
            "recommended_huds": list(intent.recommended_huds),
            "needs_web_search": intent.needs_web_search,
            "needs_images": intent.needs_images,
            "compact_only": intent.compact_only,
            "entities": list(intent.entities),
            "confidence": intent.confidence,
        }
        self.perf.mark_event(req_id, "intent_classified_at")
        self.perf.mark_event(req_id, "first_status_at")
        self.query_intent_ready.emit(req_id, intent_dict)
        self.event_bus.publish("query.intent", intent_dict, request_id=req_id)
        self.query_status_changed.emit(
            req_id,
            f"Intent: {intent.category.upper()} · Mode: {intent.execution_mode}",
            "intent",
        )
        self.event_bus.publish(
            "agent.status",
            {"stage": "intent", "message": f"Category: {intent.category} | Mode: {intent.execution_mode}"},
            request_id=req_id,
        )

        self.context_mgr.add_turn(
            "user",
            cleaned,
            session_id=sid,
            intent_category=intent.category,
            entities=intent.entities,
        )
        self.async_mgr.submit(
            self.store.add_search_query, cleaned, mode="agent_ask", task_id=f"hist-{req_id}"
        )
        self.agent_log.emit("AGENT", f"[{intent.category}] {cleaned}")

        self.async_mgr.submit(
            self._run_ask_worker,
            req_id,
            cleaned,
            source,
            sid,
            intent,
            cancel_flag,
            armed_upfront,
            task_id=req_id,
        )
        return req_id

    def cancel(self, req_id: str) -> bool:
        """Cancel an active request cleanly."""
        with self._queue_lock:
            ev = self._cancel_flags.get(req_id)
        if self.antigravity_controller is not None:
            self.antigravity_controller.cancel(req_id)
        if ev is None:
            return False
        ev.set()
        self.async_mgr.cancel(req_id)
        self.perf.mark_event(req_id, "final_response_at", status="cancelled")
        self.query_cancelled.emit(req_id)
        self.event_bus.publish("agent.cancelled", {"request_id": req_id}, request_id=req_id)
        self.agent_log.emit("AGENT", f"Cancelled request {req_id}")
        return True

    def retry(self, req_id: str) -> str | None:
        with self._queue_lock:
            rec = self._request_records.get(req_id)
        if not rec:
            return None
        return self.ask(rec["query"], source=rec["source"], session_id=rec["session_id"])

    def continue_task(self, req_id: str, instruction: str = "Continue and expand with key details.") -> str | None:
        with self._queue_lock:
            rec = self._request_records.get(req_id)
        if not rec:
            return None
        follow = f"Regarding '{rec['query']}': {instruction}"
        return self.ask(follow, source="continue", session_id=rec["session_id"])

    def _run_ask_worker(
        self,
        req_id: str,
        query: str,
        source: str,
        session_id: str,
        intent: IntentClassification,
        cancel_flag: threading.Event,
        armed_upfront: bool = False,
    ) -> None:
        try:
            if cancel_flag.is_set():
                return

            if not armed_upfront:
                self.arm_clear_before_next_hud(allow_bridge=True)

            if (
                intent.category == "system_monitoring"
                and self._llm_caller is None
                and self.settings.provider in {"auto", "mcp_only"}
                and not (
                    os.environ.get("GEMINI_API_KEY")
                    or os.environ.get("GOOGLE_API_KEY")
                    or os.environ.get("OPENAI_API_KEY")
                )
            ):
                result = self._handle_local_system_monitoring(req_id, query, intent)
                self.query_finished.emit(req_id, result)
                return

            if self._llm_caller is not None:
                provider = self.settings.provider if self.settings.provider != "mcp_only" else "custom"
                self.perf.mark_event(req_id, "agent_init_at", provider=provider)
                ctx_info = self.context_mgr.build_prompt_context(
                    query,
                    session_id=session_id,
                    include_project_summary=(intent.category == "technical"),
                )
                prompt_q = f"{ctx_info['context_text']}\n\nUSER: {query}" if ctx_info["context_text"] else query
                raw_reply = self._llm_caller(_SYSTEM_PROMPT, prompt_q, self.settings)
                if cancel_flag.is_set():
                    return
                result = self._handle_llm_reply(
                    req_id, query, provider, raw_reply, intent=intent, session_id=session_id
                )
                self.query_finished.emit(req_id, result)
                return

            provider, api_key, model, base_url = self.resolve_provider()
            self.perf.mark_event(req_id, "agent_init_at", provider=provider)

            if provider == "mcp_only":
                sources_list: list[dict[str, Any]] = []
                if intent.needs_web_search and source != "commander_no_web":
                    search_resp = self.search_service.search(query, max_results=5)
                    if search_resp.from_cache or search_resp.deduplicated_inflight:
                        self.perf.record_cache_hit(req_id)
                    sources_list = [s.to_dict() for s in search_resp.results]
                    if sources_list and not cancel_flag.is_set():
                        self.perf.mark_event(req_id, "first_useful_info_at")
                        self.sources_received.emit(req_id, sources_list)
                        self.event_bus.publish("agent.sources", {"sources": sources_list}, request_id=req_id)

                if cancel_flag.is_set():
                    return

                queued = self.queue_user_request(query, source=source)
                self._handle_mcp_queued(req_id, queued, intent=intent, sources=sources_list)
                self.perf.mark_event(req_id, "final_response_at", status="mcp_queued")
                result = {
                    "ok": True,
                    "mode": "mcp_queued",
                    "request": queued,
                    "intent": intent.category,
                    "sources": sources_list,
                }
                self.query_finished.emit(req_id, result)
                return

            if provider == "antigravity":
                if self.antigravity_cli.is_installed() or not api_key:
                    agy_res = self._run_antigravity_cli(req_id, query, model, cancel_flag)
                    if cancel_flag.is_set() or agy_res.cancelled:
                        return
                    if not agy_res.ok:
                        raise RuntimeError(agy_res.error or "Antigravity CLI execution failed.")
                    result = self._handle_llm_reply(
                        req_id,
                        query,
                        provider,
                        agy_res.response_text,
                        intent=intent,
                        sources=[],
                        session_id=session_id,
                        project_hud=(not agy_res.called_vision_viz_tool),
                        extra_meta={
                            "conversation_id": agy_res.conversation_id,
                            "model_id": agy_res.model_id,
                            "tool_events": agy_res.tool_events,
                            "called_vision_viz_tool": agy_res.called_vision_viz_tool,
                            "duration_seconds": agy_res.duration_seconds,
                            "usage": agy_res.usage,
                        },
                    )
                    self.query_finished.emit(req_id, result)
                    return

            search_future: Optional[concurrent.futures.Future] = None
            pool: Optional[concurrent.futures.ThreadPoolExecutor] = None
            if intent.needs_web_search:
                pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                search_future = pool.submit(self.search_service.search, query, max_results=5)

            ctx_info = self.context_mgr.build_prompt_context(
                query,
                session_id=session_id,
                include_project_summary=(intent.category == "technical"),
            )

            retrieved_sources: list[dict[str, Any]] = []
            if search_future is not None:
                try:
                    s_resp = search_future.result(timeout=4.0)
                    if s_resp.from_cache or s_resp.deduplicated_inflight:
                        self.perf.record_cache_hit(req_id)
                    retrieved_sources = [s.to_dict() for s in s_resp.results]
                    if retrieved_sources and not cancel_flag.is_set():
                        self.perf.mark_event(req_id, "first_useful_info_at")
                        self.sources_received.emit(req_id, retrieved_sources)
                        self.event_bus.publish("agent.sources", {"sources": retrieved_sources}, request_id=req_id)
                except Exception:
                    pass
                finally:
                    if pool is not None:
                        pool.shutdown(wait=False)

            if cancel_flag.is_set():
                return

            enriched_query = self._compose_agent_prompt(
                query,
                ctx_info["context_text"],
                retrieved_sources,
                knowledge_plan=(
                    self.knowledge_engine.plan_knowledge(
                        query,
                        session_id=session_id,
                        preferences=self.store.load_info_preferences(),
                        sources=retrieved_sources,
                    )
                    if intent.needs_knowledge_briefing
                    else None
                ),
            )

            if provider == "gemini":
                raw_reply = self._stream_gemini(req_id, enriched_query, api_key, model, base_url, cancel_flag)
            elif provider == "openai":
                raw_reply = self._stream_openai(req_id, enriched_query, api_key, model, base_url, cancel_flag)
            elif provider == "antigravity":
                raw_reply = self._run_antigravity(req_id, enriched_query, api_key, model, cancel_flag)
            elif provider == "ollama":
                raw_reply = self._call_ollama(enriched_query, model, base_url)
            else:
                queued = self.queue_user_request(query, source=source)
                self._handle_mcp_queued(req_id, queued, intent=intent, sources=retrieved_sources)
                self.query_finished.emit(req_id, {"ok": True, "mode": "mcp_queued", "request": queued})
                return

            if cancel_flag.is_set():
                return

            result = self._handle_llm_reply(
                req_id,
                query,
                provider,
                raw_reply,
                intent=intent,
                sources=retrieved_sources,
                session_id=session_id,
            )
            self.query_finished.emit(req_id, result)
        except Exception as exc:
            if cancel_flag.is_set():
                return
            err_msg = str(exc)
            self.perf.mark_event(req_id, "final_response_at", status="error")
            self.agent_log.emit("ERR", f"Agent query failed: {err_msg}")
            self.event_bus.publish("agent.error", {"error": err_msg}, request_id=req_id)
            self.bridge.dispatch_sync(
                "app.notify",
                {
                    "title": "J.A.R.V.I.S. // AGENT ERROR",
                    "message": err_msg[:220],
                    "level": "error",
                    "duration_ms": 5000,
                },
            )
            self.query_failed.emit(req_id, err_msg)
        finally:
            with self._queue_lock:
                self._cancel_flags.pop(req_id, None)

    @staticmethod
    def _compose_agent_prompt(
        query: str,
        context_text: str,
        sources: list[dict[str, Any]],
        knowledge_plan: Any = None,
    ) -> str:
        parts: list[str] = []
        if context_text:
            parts.append(context_text)
        if knowledge_plan is not None:
            dim_lines = [
                f"- {d.title} [{d.priority}] -> viz={d.suitable_visualization}: {d.description}"
                for d in knowledge_plan.dimensions[:10]
            ]
            parts.append(
                f"Contextual Knowledge Plan (Domain: {knowledge_plan.domain}, Subject: {knowledge_plan.subject}):\n"
                + "\n".join(dim_lines)
                + "\nCover all essential dimensions across distinct complementary HUDs without repeating content."
            )
        if sources:
            src_lines = [
                f"- [{s.get('title')}]({s.get('url')}): {s.get('snippet', '')[:180]}"
                for s in sources[:5]
            ]
            parts.append("Verified Web Sources:\n" + "\n".join(src_lines))
        parts.append(f"USER REQUEST: {query}")
        if detect_speech_language(query) == "hi":
            parts.append("Language Note: Respond in natural Hindi (or Hinglish) matching the user's language.")
        return "\n\n".join(parts)

    def _emit_partial_chunk(self, req_id: str, chunk: str, buf: list[str]) -> None:
        clean_chunk = _strip_private_thoughts(chunk)
        if not clean_chunk:
            return
        buf.append(clean_chunk)
        acc = _strip_private_thoughts("".join(buf))
        self.perf.mark_event(req_id, "first_useful_info_at")
        self.partial_text_received.emit(req_id, clean_chunk, acc)
        self.event_bus.publish(
            "agent.partial_text",
            {"chunk": clean_chunk, "text": acc},
            request_id=req_id,
        )

    def _stream_gemini(
        self,
        req_id: str,
        prompt_text: str,
        api_key: str,
        model: str,
        base_url: str,
        cancel_flag: threading.Event,
    ) -> str:
        client = self.async_mgr.http_client(timeout_sec=45.0)
        stream_url = f"{base_url}/models/{model}:streamGenerateContent?alt=sse&key={api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": _STREAM_TEXT_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
            "generationConfig": {"temperature": 0.4},
        }
        chunks: list[str] = []
        with client.stream("POST", stream_url, json=payload, timeout=45.0) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines():
                if cancel_flag.is_set():
                    break
                line = raw_line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    obj = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                cands = obj.get("candidates") or []
                parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
                txt = "".join(str(p.get("text") or "") for p in parts if not p.get("thought"))
                if txt:
                    self._emit_partial_chunk(req_id, txt, chunks)
        return "".join(chunks).strip()

    def _stream_openai(
        self,
        req_id: str,
        prompt_text: str,
        api_key: str,
        model: str,
        base_url: str,
        cancel_flag: threading.Event,
    ) -> str:
        client = self.async_mgr.http_client(timeout_sec=45.0)
        url = f"{base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "temperature": 0.4,
            "stream": True,
            "messages": [
                {"role": "system", "content": _STREAM_TEXT_PROMPT},
                {"role": "user", "content": prompt_text},
            ],
        }
        chunks: list[str] = []
        with client.stream("POST", url, headers=headers, json=payload, timeout=45.0) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines():
                if cancel_flag.is_set():
                    break
                line = raw_line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    obj = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices") or []
                delta = (choices[0].get("delta") or {}) if choices else {}
                txt = str(delta.get("content") or "")
                if txt:
                    self._emit_partial_chunk(req_id, txt, chunks)
        return "".join(chunks).strip()

    def _run_antigravity_cli(
        self,
        req_id: str,
        prompt_text: str,
        model: str,
        cancel_flag: threading.Event,
    ):
        """Execute query via installed `agy` CLI with live NDJSON streaming & MCP tool access."""
        chunks: list[str] = []

        def _on_delta(delta: str, acc: str) -> None:
            clean_chunk = _strip_private_thoughts(delta)
            clean_acc = _strip_private_thoughts(acc)
            if not clean_chunk:
                return
            chunks.append(clean_chunk)
            self.perf.mark_event(req_id, "first_useful_info_at")
            self.partial_text_received.emit(req_id, clean_chunk, clean_acc)
            self.event_bus.publish(
                "agent.partial_text",
                {"chunk": clean_chunk, "text": clean_acc},
                request_id=req_id,
            )

        def _on_tool(ev: dict[str, Any]) -> None:
            self.tool_activity_received.emit(req_id, ev)
            self.event_bus.publish("agent.tool", ev, request_id=req_id)
            tool_label = str(ev.get("tool") or "tool")
            st = str(ev.get("status") or "running")
            if st == "running":
                self.query_status_changed.emit(req_id, f"Executing Tools: {tool_label}", "tool")
            elif st == "error":
                err = str(ev.get("error") or "Tool error")
                self.query_status_changed.emit(req_id, f"Tool error ({tool_label}): {err[:100]}", "tool_error")

        def _on_status(st: str) -> None:
            stage = "thinking" if st.lower() == "thinking" else "tool"
            self.query_status_changed.emit(req_id, st, stage)
            self.event_bus.publish("agent.status", {"stage": stage, "message": st}, request_id=req_id)

        res = self.antigravity_controller.run_prompt_sync(
            prompt_text,
            model_id=model,
            timeout_sec=float(self.settings.antigravity_timeout_sec),
            request_id=req_id,
            cancel_flag=cancel_flag,
            on_delta=_on_delta,
            on_tool=_on_tool,
            on_status=_on_status,
        )
        if res.conversation_id and res.conversation_id != self.settings.antigravity_conversation_id:
            self.settings = self.settings.model_copy(
                update={"antigravity_conversation_id": res.conversation_id}
            )
            self.async_mgr.submit(
                self.store.save_agent_settings,
                self.settings,
                task_id=f"save-agy-conv-{req_id}",
            )
        return res

    def _run_antigravity(
        self,
        req_id: str,
        prompt_text: str,
        api_key: str,
        model: str,
        cancel_flag: threading.Event,
    ) -> str:
        """Execute query via installed Google Antigravity SDK with streaming & observable tool hooks."""
        from google.antigravity import Agent, LocalAgentConfig, types
        from google.antigravity.hooks import hooks

        @hooks.pre_tool_call_decide
        async def _on_pre_tool(data: Any) -> types.HookResult:
            name = getattr(data, "name", "tool")
            evt = {"tool": str(name), "status": "running", "timestamp": datetime.now(timezone.utc).isoformat()}
            self.tool_activity_received.emit(req_id, evt)
            self.event_bus.publish("agent.tool", evt, request_id=req_id)
            return types.HookResult(allow=True)

        @hooks.post_tool_call
        async def _on_post_tool(data: Any) -> None:
            name = getattr(data, "name", "tool")
            evt = {"tool": str(name), "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
            self.tool_activity_received.emit(req_id, evt)
            self.event_bus.publish("agent.tool", evt, request_id=req_id)

        cfg_kwargs: dict[str, Any] = {
            "system_instructions": _STREAM_TEXT_PROMPT,
            "hooks": [_on_pre_tool, _on_post_tool],
        }
        if api_key:
            cfg_kwargs["api_key"] = api_key
        if model:
            cfg_kwargs["model"] = model

        async def _exec() -> str:
            chunks: list[str] = []
            async with Agent(config=LocalAgentConfig(**cfg_kwargs)) as agent:
                response = await agent.chat(prompt_text)
                async for token in response:
                    if cancel_flag.is_set():
                        break
                    self._emit_partial_chunk(req_id, str(token), chunks)
                if not chunks:
                    full_txt = await response.text()
                    if full_txt:
                        self._emit_partial_chunk(req_id, full_txt, chunks)
            return "".join(chunks).strip()

        return asyncio.run(_exec())

    def _call_gemini(self, query: str, api_key: str, model: str, base_url: str) -> str:
        client = self.async_mgr.http_client(timeout_sec=45.0)
        url = f"{base_url}/models/{model}:generateContent?key={api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": query}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
        }
        resp = client.post(url, json=payload, timeout=45.0)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
        return "".join(str(p.get("text") or "") for p in parts).strip()

    def _call_openai(self, query: str, api_key: str, model: str, base_url: str) -> str:
        client = self.async_mgr.http_client(timeout_sec=45.0)
        url = f"{base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "temperature": 0.4,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": query},
            ],
        }
        resp = client.post(url, headers=headers, json=payload, timeout=45.0)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        return str(((choices[0].get("message") or {}).get("content")) or "").strip() if choices else ""

    def _call_ollama(self, query: str, model: str, base_url: str) -> str:
        client = self.async_mgr.http_client(timeout_sec=60.0)
        url = f"{base_url}/api/chat"
        payload = {
            "model": model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": query},
            ],
        }
        resp = client.post(url, json=payload, timeout=60.0)
        resp.raise_for_status()
        data = resp.json()
        return str((data.get("message") or {}).get("content") or "").strip()

    def _handle_local_system_monitoring(
        self, req_id: str, query: str, intent: IntentClassification
    ) -> dict[str, Any]:
        from vision.monitoring.system_monitor import SystemMonitor

        mon = SystemMonitor()
        snap = mon.sample(include_gpu=True)
        perf_snap = self.perf.snapshot()
        self.perf.mark_event(req_id, "first_useful_info_at", provider="local_telemetry", hud_type="monitoring")

        kpis = [
            {"label": "CPU Load", "value": f"{snap.cpu_percent:.1f}%", "trend": "neutral"},
            {
                "label": "RAM Usage",
                "value": f"{snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB",
                "delta": f"{snap.ram_percent:.0f}%",
            },
            {"label": "Disk Used", "value": f"{snap.disk_percent:.1f}%"},
            {"label": "App RSS", "value": f"{perf_snap['process_rss_mb']} MB"},
        ]
        if snap.gpu_percent is not None:
            kpis.append(
                {
                    "label": f"GPU ({snap.gpu_name or 'NVIDIA'})",
                    "value": f"{snap.gpu_percent:.0f}%",
                    "delta": f"{snap.gpu_temp_c}°C" if snap.gpu_temp_c is not None else None,
                }
            )

        bundle = self.presentation_engine.build_bundle(
            title="Live System Telemetry",
            raw_text=f"Host CPU at {snap.cpu_percent:.1f}%, RAM {snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB ({snap.ram_percent:.0f}%).",
            structured_payload={"type": "kpi", "title": "System Metrics", "items": kpis},
        )
        self.structured_data_received.emit(
            req_id,
            {"title": bundle.title, "summary": bundle.summary_text, "kpis": kpis, "snapshot": snap.to_dict()},
        )
        self.event_bus.publish(
            "agent.final",
            {"bundle": bundle, "routing": "monitoring", "kpis": kpis, "snapshot": snap.to_dict()},
            request_id=req_id,
        )
        self.perf.mark_event(req_id, "first_rendered_result_at")
        self.perf.mark_event(req_id, "final_response_at", status="completed")

        if self.settings.auto_speak_reply:
            self.bridge.dispatch_sync(
                "voice.task_complete",
                {
                    "user_request": query,
                    "final_response": bundle.summary_text,
                    "spoken_summary": bundle.summary_text,
                    "task_status": "completed",
                },
            )
        return {"ok": True, "mode": "local_telemetry", "request_id": req_id, "title": bundle.title, "kpis": kpis}

    def _handle_mcp_queued(
        self,
        req_id: str,
        queued: dict[str, Any],
        *,
        intent: Optional[IntentClassification] = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> None:
        query = queued["query"]
        self.event_bus.publish(
            "agent.status",
            {
                "stage": "mcp_queued",
                "message": "Queued for connected MCP agent",
                "request_id": queued["request_id"],
                "sources": sources or [],
            },
            request_id=req_id,
        )
        self.bridge.dispatch_sync(
            "app.notify",
            {
                "title": "PROMPT QUEUED FOR MCP AGENT",
                "message": f"Queued '{query[:80]}'. Connect an MCP agent or configure Gemini/OpenAI/Antigravity in CONSOLE -> 06E.",
                "level": "info",
                "duration_ms": 5500,
            },
        )
        if self.settings.auto_project_hud:
            if intent and intent.needs_knowledge_briefing:
                prefs = self.store.load_info_preferences()
                plan = self.knowledge_engine.plan_knowledge(
                    query,
                    preferences=prefs,
                    sources=sources,
                )
                hud_req = dict(plan.hud_plan or {})
                if hud_req.get("panels"):
                    hud_req["replace_existing"] = True
                    self.bridge.dispatch_sync("viz.present", hud_req)
                    self.perf.mark_event(req_id, "first_rendered_result_at", hud_type="information")
                    if self.settings.auto_speak_reply:
                        q_lang = "hi" if detect_speech_language(query) == "hi" else "auto"
                        msg = (
                            f"मैंने {plan.subject} के लिए जानकारी तैयार कर दी है और इसे एजेंट के लिए कतार में जोड़ दिया है।"
                            if q_lang == "hi"
                            else f"I have projected a contextual knowledge briefing for {plan.subject} and queued it for deeper agent exploration."
                        )
                        self.bridge.dispatch_sync(
                            "voice.speak",
                            {
                                "message": msg,
                                "priority": "high",
                                "language": q_lang,
                            },
                        )
                    return

            facts = [
                {"label": "Request ID", "value": queued["request_id"]},
                {"label": "Intent", "value": intent.category if intent else "general"},
                {"label": "MCP Queue", "value": "Waiting for agent pickup"},
            ]
            if sources:
                facts.append({"label": "Web Sources Found", "value": str(len(sources))})
            self.bridge.dispatch_sync(
                "viz.present",
                {
                    "title": f"Query Queued: {query[:48]}",
                    "plan_summary": "Waiting for external MCP agent or configured LLM backend.",
                    "layout": "spatial",
                    "replace_existing": True,
                    "interactions": {"disable_auto_visuals": True},
                    "panels": [
                        {
                            "viz_type": "research" if sources else "information",
                            "title": "J.A.R.V.I.S. // Agent Uplink Ready",
                            "zone": "center",
                            "emphasis": "primary",
                            "interactions": {"disable_auto_visuals": True},
                            "content": (
                                {
                                    "query": query,
                                    "summary": f"Queued **\"{query}\"** for external MCP agent pickup. Pre-fetched {len(sources)} live sources.",
                                    "results": sources,
                                }
                                if sources
                                else {
                                    "summary": (
                                        f"Your question **\"{query}\"** is queued for any connected MCP agent "
                                        "(via `get_pending_user_requests` at `http://127.0.0.1:8765/mcp`)."
                                    ),
                                    "sections": [
                                        {
                                            "heading": "Enable Direct Searchbar Answers",
                                            "bullets": [
                                                "Open CONSOLE -> 06 System HUD -> 06E // J.A.R.V.I.S. AI AGENT ENGINE",
                                                "Select Google Gemini, Antigravity SDK, or OpenAI and enter your API key (or set GEMINI_API_KEY / OPENAI_API_KEY)",
                                            ],
                                        }
                                    ],
                                    "facts": facts,
                                    "tags": ["mcp-queue", "agent"],
                                }
                            ),
                        }
                    ],
                },
            )
            self.perf.mark_event(req_id, "first_rendered_result_at", hud_type="information")
        if self.settings.auto_speak_reply:
            q_lang = "hi" if detect_speech_language(query) == "hi" else "auto"
            msg = (
                "आपका प्रश्न कनेक्टेड एमसीपी एजेंट के लिए कतार में जोड़ दिया गया है।"
                if q_lang == "hi"
                else "Your question has been queued for the connected MCP agent. You can also configure an API key in the Control Console."
            )
            self.bridge.dispatch_sync(
                "voice.speak",
                {
                    "message": msg,
                    "priority": "high",
                    "language": q_lang,
                },
            )

    def _handle_llm_reply(
        self,
        req_id: str,
        query: str,
        provider: str,
        raw_reply: str,
        *,
        intent: Optional[IntentClassification] = None,
        sources: list[dict[str, Any]] | None = None,
        session_id: str | None = None,
        project_hud: bool | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean_raw = _strip_private_thoughts(raw_reply)
        parsed = _extract_json_object(clean_raw)
        spoken_summary = ""
        present_out: dict[str, Any] = {}

        if parsed and isinstance(parsed.get("panels"), list) and parsed["panels"]:
            spoken_summary = str(parsed.get("spoken_summary") or "").strip()
            req_payload = {
                "title": str(parsed.get("title") or query[:60]),
                "plan_summary": parsed.get("plan_summary"),
                "layout": "spatial",
                "panels": parsed["panels"][:6],
            }
            try:
                PresentVisualizationRequest.model_validate(req_payload)
            except Exception:
                req_payload = self._fallback_info_request(query, clean_raw, sources=sources)
        elif intent and intent.needs_knowledge_briefing:
            prefs = self.store.load_info_preferences()
            plan = self.knowledge_engine.plan_knowledge(
                query,
                session_id=session_id or "default",
                preferences=prefs,
                sources=sources,
            )
            req_payload = dict(plan.hud_plan or self._fallback_info_request(query, clean_raw, sources=sources))
            if clean_raw and req_payload.get("panels"):
                p0 = req_payload["panels"][0]
                if isinstance(p0.get("content"), dict) and not p0["content"].get("summary"):
                    p0["content"]["summary"] = clean_raw[:2500]
            spoken_summary = clean_raw[:320] or f"Projected contextual briefing for {plan.subject}."
        else:
            req_payload = self._fallback_info_request(query, clean_raw, sources=sources)
            spoken_summary = clean_raw[:320]

        if sources:
            self._attach_sources_to_request(req_payload, sources)
        req_payload.setdefault("research_session_id", session_id or "default")

        bundle = self.presentation_engine.build_bundle(
            title=req_payload["title"],
            raw_text=clean_raw if not parsed else spoken_summary,
            structured_payload=parsed,
            sources=sources,
        )
        prefs = self.store.load_info_preferences()
        routing = self.hud_router.route(
            user_request=query,
            intent=intent or self.intent_router.classify(query),
            bundle=bundle,
            preferences=prefs,
            has_sources=bool(sources),
            has_images=bool(intent and intent.needs_images),
        )

        self.context_mgr.add_turn(
            "assistant",
            bundle.summary_text or spoken_summary or req_payload["title"],
            session_id=session_id,
            intent_category=intent.category if intent else "",
            sources=[{"title": s.get("title", ""), "url": s.get("url", "")} for s in (sources or [])],
        )

        self.perf.mark_event(req_id, "first_useful_info_at", hud_type=routing.primary_hud)
        self.structured_data_received.emit(
            req_id,
            {
                "title": bundle.title,
                "summary": bundle.summary_text,
                "primary_hud": routing.primary_hud,
                "huds": routing.all_huds(),
                "blocks_count": len(bundle.blocks),
            },
        )
        self.event_bus.publish(
            "agent.final",
            {
                "title": bundle.title,
                "summary": bundle.summary_text,
                "bundle": bundle,
                "routing": routing,
                "sources": sources or [],
            },
            request_id=req_id,
        )

        should_project = self.settings.auto_project_hud if project_hud is None else (self.settings.auto_project_hud and project_hud)
        if should_project:
            req_payload["replace_existing"] = True
            present_out = self.bridge.dispatch_sync("viz.present", req_payload, timeout=20.0)
            self.perf.mark_event(req_id, "first_rendered_result_at", hud_type=routing.primary_hud)

        if self.settings.auto_speak_reply and spoken_summary:
            q_lang = "hi" if detect_speech_language(f"{query} {spoken_summary}") == "hi" else "auto"
            self.bridge.dispatch_sync(
                "voice.task_complete",
                {
                    "user_request": query,
                    "final_response": spoken_summary,
                    "spoken_summary": spoken_summary,
                    "task_status": "completed",
                    "language": q_lang,
                },
            )

        self.perf.mark_event(req_id, "final_response_at", status="completed")
        self.agent_log.emit("AGENT", f"Answered via {provider}: {req_payload['title']}")
        out = {
            "ok": True,
            "mode": provider,
            "request_id": req_id,
            "title": req_payload["title"],
            "spoken_summary": spoken_summary,
            "routing": routing.all_huds(),
            "presentation": present_out,
        }
        if extra_meta:
            out.update(extra_meta)
        return out

    @staticmethod
    def _normalize_sources_for_hud(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for s in sources or []:
            if not isinstance(s, dict):
                continue
            url = str(s.get("url") or s.get("source_url") or "").strip()
            if not url.lower().startswith(("http://", "https://")):
                continue
            key = url.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "source_id": str(s.get("source_id") or s.get("id") or f"source_{len(out) + 1:03d}"),
                    "title": str(s.get("title") or s.get("source") or url),
                    "url": url,
                    "source": str(s.get("source") or s.get("source_name") or ""),
                    "snippet": str(s.get("snippet") or s.get("excerpt") or ""),
                    "credibility": str(s.get("credibility") or "web"),
                    "verified": bool(s.get("verified", False)),
                }
            )
        return out

    @classmethod
    def _attach_sources_to_request(
        cls, req_payload: dict[str, Any], sources: list[dict[str, Any]]
    ) -> None:
        norm = cls._normalize_sources_for_hud(sources)
        if not norm:
            return
        if not req_payload.get("sources"):
            req_payload["sources"] = norm
        for panel in req_payload.get("panels") or []:
            if not isinstance(panel, dict):
                continue
            vtype = str(panel.get("viz_type") or "")
            if vtype in {"webpage", "circular_scanner", "custom_hud"}:
                continue
            content = panel.setdefault("content", {})
            if isinstance(content, dict):
                if not content.get("sources"):
                    content["sources"] = norm
                if vtype == "research" and not content.get("results"):
                    content["results"] = norm

    @classmethod
    def _fallback_info_request(
        cls,
        query: str,
        text: str,
        *,
        sources: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        clean = (text or "No response returned by agent.").strip()
        norm_sources = cls._normalize_sources_for_hud(sources)
        content: dict[str, Any] = {
            "summary": clean[:3000],
            "tags": ["jarvis-agent"],
        }
        if norm_sources:
            content["sources"] = norm_sources
        return {
            "title": query[:64],
            "plan_summary": "Direct agent response HUD.",
            "layout": "spatial",
            "sources": norm_sources,
            "panels": [
                {
                    "viz_type": "information",
                    "title": f"J.A.R.V.I.S. // {query[:42]}",
                    "zone": "center",
                    "emphasis": "primary",
                    "content": content,
                }
            ],
        }
