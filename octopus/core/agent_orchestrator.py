"""Autonomous AI Agent Orchestrator connecting Commander searchbar to Gemini, OpenAI, Ollama, and MCP."""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import httpx
from PySide6.QtCore import QObject, Signal

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.core.models import AgentSettings, PresentVisualizationRequest
from octopus.core.storage import StateStore
from octopus.voice.speech_queue import SpeechPriority

LLMCallerFn = Callable[[str, str, AgentSettings], str]

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", flags=re.IGNORECASE)

_SYSTEM_PROMPT = """You are J.A.R.V.I.S., the AI intelligence core of Octopus Spatial HUD.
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

Zones: "center", "top_left", "top_center", "top_right", "left", "right", "bottom_left", "bottom", "bottom_right".
Pick 1 to 4 complementary, visually diverse panels appropriate to the question (avoid returning only "information" when a diagram, comparison, chart, timeline, or knowledge_graph fits better).
"""


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract a JSON object from raw LLM output, stripping optional code fences."""
    cleaned = (raw_text or "").strip()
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
    """Handles searchbar agent queries via Gemini / OpenAI / Ollama or MCP prompt queue."""

    query_started = Signal(str, str)          # req_id, query
    query_finished = Signal(str, dict)        # req_id, result
    query_failed = Signal(str, str)           # req_id, error
    agent_log = Signal(str, str)              # tag, message
    settings_changed = Signal(object)         # AgentSettings

    def __init__(
        self,
        store: StateStore,
        bridge: GuiCommandBridge,
        *,
        voice_controller: Any = None,
        visual_engine: Any = None,
        llm_caller: Optional[LLMCallerFn] = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.bridge = bridge
        self.voice_controller = voice_controller
        self.visual_engine = visual_engine
        self._llm_caller = llm_caller
        self.settings: AgentSettings = store.load_agent_settings()

        self._queue_lock = threading.Lock()
        self._pending_requests: list[dict[str, Any]] = []

    def apply_settings(self, settings: AgentSettings, *, persist: bool = True) -> None:
        self.settings = settings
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
        """Return (provider, api_key, model, base_url) using settings + environment."""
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
                # Check if local Ollama is reachable
                ollama_url = (s.base_url or "http://127.0.0.1:11434").rstrip("/")
                try:
                    resp = httpx.get(f"{ollama_url}/api/tags", timeout=1.0)
                    if resp.status_code == 200:
                        prov = "ollama"
                    else:
                        prov = "mcp_only"
                except Exception:
                    prov = "mcp_only"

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

    def ask(self, query: str, *, source: str = "searchbar") -> str:
        """Asynchronously answer a user question via configured LLM or MCP queue."""
        cleaned = (query or "").strip()
        req_id = f"ask-{uuid.uuid4().hex[:8]}"
        if not cleaned:
            return req_id

        self.store.add_search_query(cleaned, mode="agent_ask")
        self.query_started.emit(req_id, cleaned)
        self.agent_log.emit("AGENT", f"Query received: {cleaned}")

        thread = threading.Thread(
            target=self._run_ask_worker,
            args=(req_id, cleaned, source),
            name=f"OctopusAgent-{req_id}",
            daemon=True,
        )
        thread.start()
        return req_id

    def _run_ask_worker(self, req_id: str, query: str, source: str) -> None:
        try:
            if self._llm_caller is not None:
                provider = self.settings.provider if self.settings.provider != "mcp_only" else "custom"
                raw_reply = self._llm_caller(_SYSTEM_PROMPT, query, self.settings)
                result = self._handle_llm_reply(req_id, query, provider, raw_reply)
                self.query_finished.emit(req_id, result)
                return

            provider, api_key, model, base_url = self.resolve_provider()
            if provider == "mcp_only":
                queued = self.queue_user_request(query, source=source)
                self._handle_mcp_queued(queued)
                result = {"ok": True, "mode": "mcp_queued", "request": queued}
                self.query_finished.emit(req_id, result)
                return

            if provider == "gemini":
                raw_reply = self._call_gemini(query, api_key, model, base_url)
            elif provider == "openai":
                raw_reply = self._call_openai(query, api_key, model, base_url)
            elif provider == "ollama":
                raw_reply = self._call_ollama(query, model, base_url)
            else:
                queued = self.queue_user_request(query, source=source)
                self._handle_mcp_queued(queued)
                self.query_finished.emit(req_id, {"ok": True, "mode": "mcp_queued", "request": queued})
                return

            result = self._handle_llm_reply(req_id, query, provider, raw_reply)
            self.query_finished.emit(req_id, result)
        except Exception as exc:
            err_msg = str(exc)
            self.agent_log.emit("ERR", f"Agent query failed: {err_msg}")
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

    def _call_gemini(self, query: str, api_key: str, model: str, base_url: str) -> str:
        url = f"{base_url}/models/{model}:generateContent?key={api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": query}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
        }
        resp = httpx.post(url, json=payload, timeout=45.0)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
        return "".join(str(p.get("text") or "") for p in parts).strip()

    def _call_openai(self, query: str, api_key: str, model: str, base_url: str) -> str:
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
        resp = httpx.post(url, headers=headers, json=payload, timeout=45.0)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        return str(((choices[0].get("message") or {}).get("content")) or "").strip() if choices else ""

    def _call_ollama(self, query: str, model: str, base_url: str) -> str:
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
        resp = httpx.post(url, json=payload, timeout=60.0)
        resp.raise_for_status()
        data = resp.json()
        return str((data.get("message") or {}).get("content") or "").strip()

    def _handle_mcp_queued(self, queued: dict[str, Any]) -> None:
        query = queued["query"]
        self.bridge.dispatch_sync(
            "app.notify",
            {
                "title": "PROMPT QUEUED FOR MCP AGENT",
                "message": f"Queued '{query[:80]}'. Connect an MCP agent or configure Gemini/OpenAI/Ollama in CONSOLE -> 06E.",
                "level": "info",
                "duration_ms": 5500,
            },
        )
        if self.settings.auto_project_hud:
            self.bridge.dispatch_sync(
                "viz.present",
                {
                    "title": f"Query Queued: {query[:48]}",
                    "plan_summary": "Waiting for external MCP agent or configured LLM backend.",
                    "layout": "spatial",
                    "interactions": {"disable_auto_visuals": True},
                    "panels": [
                        {
                            "viz_type": "information",
                            "title": "J.A.R.V.I.S. // Agent Uplink Ready",
                            "zone": "center",
                            "emphasis": "primary",
                            "interactions": {"disable_auto_visuals": True},
                            "content": {
                                "summary": (
                                    f"Your question **\"{query}\"** is queued for any connected MCP agent "
                                    f"(via `get_pending_user_requests` at `{self.bridge and 'http://127.0.0.1:8765/mcp'}`)."
                                ),
                                "sections": [
                                    {
                                        "heading": "Enable Direct Searchbar Answers",
                                        "bullets": [
                                            "Open CONSOLE -> 06 System HUD -> 06E // J.A.R.V.I.S. AI AGENT ENGINE",
                                            "Select Google Gemini, OpenAI, or local Ollama and enter your API key (or set GEMINI_API_KEY / OPENAI_API_KEY)",
                                        ],
                                    }
                                ],
                                "facts": [
                                    {"label": "Request ID", "value": queued["request_id"]},
                                    {"label": "MCP Queue", "value": "Waiting for agent pickup"},
                                ],
                                "tags": ["mcp-queue", "agent"],
                            },
                        }
                    ],
                },
            )
        if self.settings.auto_speak_reply:
            self.bridge.dispatch_sync(
                "voice.speak",
                {
                    "message": "Your question has been queued for the connected MCP agent. You can also configure a Gemini, OpenAI, or Ollama key in the Control Console.",
                    "priority": "high",
                },
            )

    def _handle_llm_reply(self, req_id: str, query: str, provider: str, raw_reply: str) -> dict[str, Any]:
        parsed = _extract_json_object(raw_reply)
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
            # Validate before dispatch; fallback if LLM produced slightly malformed panel
            try:
                PresentVisualizationRequest.model_validate(req_payload)
            except Exception:
                req_payload = self._fallback_info_request(query, raw_reply)
        else:
            req_payload = self._fallback_info_request(query, raw_reply)
            spoken_summary = raw_reply[:320]

        if self.settings.auto_project_hud:
            present_out = self.bridge.dispatch_sync("viz.present", req_payload, timeout=20.0)

        if self.settings.auto_speak_reply and spoken_summary:
            self.bridge.dispatch_sync(
                "voice.task_complete",
                {
                    "user_request": query,
                    "final_response": spoken_summary,
                    "spoken_summary": spoken_summary,
                    "task_status": "completed",
                },
            )

        self.agent_log.emit("AGENT", f"Answered via {provider}: {req_payload['title']}")
        return {
            "ok": True,
            "mode": provider,
            "request_id": req_id,
            "title": req_payload["title"],
            "spoken_summary": spoken_summary,
            "presentation": present_out,
        }

    @staticmethod
    def _fallback_info_request(query: str, text: str) -> dict[str, Any]:
        clean = (text or "No response returned by agent.").strip()
        return {
            "title": query[:64],
            "plan_summary": "Direct agent response HUD.",
            "layout": "spatial",
            "panels": [
                {
                    "viz_type": "information",
                    "title": f"J.A.R.V.I.S. // {query[:42]}",
                    "zone": "center",
                    "emphasis": "primary",
                    "content": {
                        "summary": clean[:3000],
                        "tags": ["jarvis-agent"],
                    },
                }
            ],
        }
