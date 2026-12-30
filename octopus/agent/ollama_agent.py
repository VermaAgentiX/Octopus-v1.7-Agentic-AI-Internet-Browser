"""Ollama (Qwen2.5 7B) agentic bridge for Octopus J.A.R.V.I.S. visualizations."""

from __future__ import annotations

import json
import os
import threading
from typing import TYPE_CHECKING, Any, Callable

from octopus.core.models import (
    NotificationPayload,
    PatchMode,
    WindowGeometry,
    validate_viz_payload,
)

if TYPE_CHECKING:
    from octopus.bridge.qt_bridge import GuiCommandBridge


DEFAULT_OLLAMA_URL = os.environ.get("OCTOPUS_OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_OLLAMA_MODEL = os.environ.get("OCTOPUS_OLLAMA_MODEL", "qwen2.5:7b")

_VIZ_TOOL_TYPE_MAP: dict[str, str] = {
    "show_information": "information",
    "show_circular_scanner": "circular_scanner",
    "show_comparison": "comparison",
    "show_chart": "chart",
    "show_diagram": "diagram",
    "show_knowledge_graph": "knowledge_graph",
    "show_timeline": "timeline",
    "show_research": "research",
    "show_code": "code",
    "show_dashboard": "dashboard",
}

_DIAGRAM_TYPE_ALIASES: dict[str, str] = {
    "graph": "flowchart",
    "flow": "flowchart",
    "seq": "sequence",
    "arch": "architecture",
    "erd": "er",
}

SYSTEM_PROMPT = """You are J.A.R.V.I.S., an intelligent AI assistant connected to Octopus Visual Intelligence.
When the user asks any question or requests information, ALWAYS use Octopus visualization tools to project clear, structured holographic panels on screen, then give a concise text summary.

Tool selection rules:
- Use `show_information` for general explanations, summaries, key facts, and structured breakdowns.
- Use `show_diagram` (Mermaid) for processes, workflows, architectures, or cause-and-effect flows.
- Use `show_comparison` when comparing 2+ products, models, technologies, or options.
- Use `show_chart` for numeric data, benchmarks, statistics, or trends.
- Use `show_timeline` for historical events, milestones, or roadmaps.
- Use `show_knowledge_graph` for entity relationships or concept maps.
- Use `show_code` for code examples or implementations.
- Use `show_circular_scanner` for telemetry, status rings, or high-level KPI spotlight.
- Use `update_visualization` with an existing `viz_id` when updating a panel; use `close_visualization` when asked to close panels.
- You may call multiple tools at once (e.g., `show_information` + `show_diagram`) for rich topics.
- Never invent URLs or fake citations."""


def build_compact_ollama_tools() -> list[dict[str, Any]]:
    """Build concise OpenAI-style tool schemas tuned for local 7B models (Qwen2.5 7B)."""

    def _fn(name: str, description: str, properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
        schema: dict[str, Any] = {"type": "object", "properties": properties}
        if required:
            schema["required"] = required
        return {"type": "function", "function": {"name": name, "description": description, "parameters": schema}}

    return [
        _fn(
            "show_information",
            "Display an informational HUD panel with summary, key facts, sections, and tags.",
            {
                "title": {"type": "string"},
                "summary": {"type": "string", "description": "Markdown overview."},
                "facts": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"label": {"type": "string"}, "value": {"type": "string"}},
                        "required": ["label", "value"],
                    },
                },
                "sections": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "heading": {"type": "string"},
                            "body_markdown": {"type": "string"},
                            "bullets": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["heading"],
                    },
                },
                "tags": {"type": "array", "items": {"type": "string"}},
                "viz_id": {"type": "string"},
            },
            ["title", "summary"],
        ),
        _fn(
            "show_diagram",
            "Display an interactive Mermaid diagram (flowchart, sequence, architecture, class, state, er).",
            {
                "title": {"type": "string"},
                "diagram_type": {"type": "string", "enum": ["flowchart", "sequence", "architecture", "class", "state", "er"]},
                "mermaid_code": {"type": "string", "description": "Valid Mermaid syntax."},
                "caption": {"type": "string"},
                "viz_id": {"type": "string"},
            },
            ["title", "mermaid_code"],
        ),
        _fn(
            "show_comparison",
            "Display a side-by-side comparison matrix for technologies, products, or options.",
            {
                "title": {"type": "string"},
                "entities": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"id": {"type": "string"}, "name": {"type": "string"}, "badge": {"type": "string"}},
                        "required": ["id", "name"],
                    },
                },
                "criteria": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string"},
                            "label": {"type": "string"},
                            "unit": {"type": "string"},
                            "higher_is_better": {"type": "boolean"},
                        },
                        "required": ["key", "label"],
                    },
                },
                "values": {"type": "object", "description": "Map of entity_id -> {criterion_key: value}."},
                "verdict": {"type": "string"},
                "viz_id": {"type": "string"},
            },
            ["title", "entities", "criteria", "values"],
        ),
        _fn(
            "show_chart",
            "Display an interactive Plotly chart (bar, line, scatter, pie, area, radar).",
            {
                "title": {"type": "string"},
                "chart_type": {"type": "string", "enum": ["bar", "line", "scatter", "pie", "area", "radar"]},
                "x_label": {"type": "string"},
                "y_label": {"type": "string"},
                "series": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "x": {"type": "array", "items": {"type": "string"}},
                            "y": {"type": "array", "items": {"type": "number"}},
                        },
                        "required": ["name", "x", "y"],
                    },
                },
                "viz_id": {"type": "string"},
            },
            ["title", "series"],
        ),
        _fn(
            "show_knowledge_graph",
            "Display an interactive node-edge knowledge graph.",
            {
                "title": {"type": "string"},
                "nodes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"id": {"type": "string"}, "label": {"type": "string"}, "group": {"type": "string"}},
                        "required": ["id", "label"],
                    },
                },
                "edges": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"source": {"type": "string"}, "target": {"type": "string"}, "label": {"type": "string"}},
                        "required": ["source", "target"],
                    },
                },
                "layout": {"type": "string", "enum": ["cose", "breadthfirst", "circle", "grid"]},
                "viz_id": {"type": "string"},
            },
            ["title", "nodes", "edges"],
        ),
        _fn(
            "show_timeline",
            "Display an interactive chronological timeline.",
            {
                "title": {"type": "string"},
                "orientation": {"type": "string", "enum": ["vertical", "horizontal"]},
                "events": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "date": {"type": "string"},
                            "title": {"type": "string"},
                            "summary": {"type": "string"},
                            "category": {"type": "string"},
                        },
                        "required": ["date", "title"],
                    },
                },
                "viz_id": {"type": "string"},
            },
            ["title", "events"],
        ),
        _fn(
            "show_code",
            "Display syntax-highlighted code files.",
            {
                "title": {"type": "string"},
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "filename": {"type": "string"},
                            "language": {"type": "string"},
                            "code": {"type": "string"},
                        },
                        "required": ["filename", "language", "code"],
                    },
                },
                "viz_id": {"type": "string"},
            },
            ["title", "files"],
        ),
        _fn(
            "show_circular_scanner",
            "Display a frameless circular J.A.R.V.I.S. telemetry scanner ring.",
            {
                "title": {"type": "string"},
                "core_title": {"type": "string"},
                "core_value": {"type": "string"},
                "core_subtitle": {"type": "string"},
                "status": {"type": "string"},
                "metrics": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"label": {"type": "string"}, "value": {"type": "string"}},
                        "required": ["label", "value"],
                    },
                },
                "viz_id": {"type": "string"},
            },
            ["title", "core_title", "core_value"],
        ),
        _fn(
            "show_dashboard",
            "Display a KPI dashboard.",
            {
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "kpis": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"label": {"type": "string"}, "value": {"type": "string"}, "delta": {"type": "string"}},
                        "required": ["label", "value"],
                    },
                },
                "viz_id": {"type": "string"},
            },
            ["title", "kpis"],
        ),
        _fn(
            "list_visualizations",
            "List active visualization HUD windows and their viz_id values.",
            {},
        ),
        _fn(
            "close_visualization",
            "Close one visualization by viz_id or close all windows.",
            {
                "viz_id": {"type": "string"},
                "close_all": {"type": "boolean"},
            },
        ),
    ]


def list_local_ollama_models(ollama_url: str = DEFAULT_OLLAMA_URL) -> list[str]:
    """Return locally available Ollama model names, prioritizing qwen2.5:7b if present."""
    try:
        import ollama

        client = ollama.Client(host=ollama_url, timeout=5)
        resp = client.list()
        models_raw = getattr(resp, "models", None) or (resp.get("models", []) if isinstance(resp, dict) else [])
        names: list[str] = []
        for entry in models_raw:
            name = getattr(entry, "model", None) or (entry.get("model") or entry.get("name") if isinstance(entry, dict) else None)
            if name:
                names.append(str(name))
        return names
    except Exception:
        return []


def _parse_maybe_json(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if (stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]")):
            try:
                return json.loads(stripped)
            except Exception:
                return value
    return value


def normalize_tool_arguments(tool_name: str, raw_args: Any) -> dict[str, Any]:
    """Normalize common small-LLM argument quirks before Pydantic validation."""
    args = _parse_maybe_json(raw_args)
    if not isinstance(args, dict):
        return {}

    cleaned: dict[str, Any] = {k: _parse_maybe_json(v) for k, v in args.items() if v is not None}

    if tool_name == "show_information":
        facts = cleaned.get("facts")
        if isinstance(facts, dict):
            cleaned["facts"] = [{"label": str(k), "value": str(v)} for k, v in facts.items()]
        elif isinstance(facts, list):
            cleaned["facts"] = [
                f if isinstance(f, dict) and "label" in f and "value" in f else {"label": "Fact", "value": str(f)}
                for f in facts
            ]
        if isinstance(cleaned.get("sections"), list):
            norm_secs = []
            for sec in cleaned["sections"]:
                if isinstance(sec, dict):
                    if not sec.get("heading"):
                        sec = {**sec, "heading": str(sec.get("title") or "Details")}
                    norm_secs.append(sec)
                else:
                    norm_secs.append({"heading": "Note", "body_markdown": str(sec)})
            cleaned["sections"] = norm_secs
        if isinstance(cleaned.get("sources"), list):
            cleaned["sources"] = [
                s for s in cleaned["sources"]
                if isinstance(s, dict) and isinstance(s.get("url"), str) and s["url"].startswith(("http://", "https://"))
            ]

    if tool_name == "show_diagram":
        dtype = str(cleaned.get("diagram_type") or "flowchart").lower().strip()
        cleaned["diagram_type"] = _DIAGRAM_TYPE_ALIASES.get(dtype, dtype)
        if cleaned["diagram_type"] not in {"flowchart", "sequence", "architecture", "class", "state", "er"}:
            cleaned["diagram_type"] = "flowchart"

    if tool_name == "show_comparison":
        entities = cleaned.get("entities")
        if isinstance(entities, list):
            cleaned["entities"] = [
                {"id": str(e.get("id") or e.get("name") or idx), "name": str(e.get("name") or e.get("id") or f"Item {idx}"), **{k: v for k, v in e.items() if k not in {"id", "name"}}}
                if isinstance(e, dict) else {"id": str(e), "name": str(e)}
                for idx, e in enumerate(entities)
            ]

    return cleaned


def _dispatch_to_bridge(bridge: GuiCommandBridge, tool_name: str, args: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
    """Execute a normalized tool call directly on the Octopus Qt GuiCommandBridge."""
    if tool_name in _VIZ_TOOL_TYPE_MAP:
        viz_type = _VIZ_TOOL_TYPE_MAP[tool_name]
        title = str(args.get("title") or viz_type.replace("_", " ").title())
        viz_id = args.get("viz_id")
        geo_raw = args.get("geometry")
        geometry = WindowGeometry.model_validate(geo_raw).model_dump() if isinstance(geo_raw, dict) else None
        raw_payload = {k: v for k, v in args.items() if k not in {"title", "viz_id", "geometry", "window_mode"}}
        validated_payload = validate_viz_payload(viz_type, raw_payload)  # type: ignore[arg-type]
        return bridge.dispatch_sync(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": viz_type,
                "title": title,
                "payload": validated_payload,
                "geometry": geometry,
                "window_mode": args.get("window_mode"),
            },
            timeout=timeout,
        )

    if tool_name == "update_visualization":
        mode: PatchMode = args.get("mode", "merge")
        return bridge.dispatch_sync(
            "viz.update",
            {
                "viz_id": args["viz_id"],
                "mode": mode,
                "title": args.get("title"),
                "payload": args.get("payload") or {},
                "focus": bool(args.get("focus", True)),
            },
            timeout=timeout,
        )

    if tool_name == "close_visualization":
        return bridge.dispatch_sync(
            "viz.close",
            {"viz_id": args.get("viz_id"), "close_all": bool(args.get("close_all", False))},
            timeout=timeout,
        )

    if tool_name == "close_all_visualizations":
        return bridge.dispatch_sync("viz.close", {"close_all": True}, timeout=timeout)

    if tool_name == "list_visualizations":
        return bridge.dispatch_sync("viz.list", {"include_payloads": False}, timeout=timeout)

    if tool_name == "arrange_workspace":
        return bridge.dispatch_sync(
            "viz.arrange",
            {"layout": args.get("layout", "grid"), "include_browsers": True},
            timeout=timeout,
        )

    if tool_name == "notify_user":
        note = NotificationPayload.model_validate(args)
        return bridge.dispatch_sync("app.notify", note.model_dump(), timeout=timeout)

    raise KeyError(f"Unsupported Octopus tool: {tool_name}")


class OllamaOctopusAgent:
    """Runs conversational tool-calling turns against local Ollama (Qwen2.5 7B) and Octopus."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_OLLAMA_MODEL,
        ollama_url: str = DEFAULT_OLLAMA_URL,
        bridge: GuiCommandBridge | None = None,
        mcp_executor: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        num_ctx_candidates: tuple[int, ...] = (4096, 3072, 2048),
        max_steps: int = 6,
    ) -> None:
        if bridge is None and mcp_executor is None:
            raise ValueError("Provide either 'bridge' or 'mcp_executor'.")
        self.model = model
        self.ollama_url = ollama_url
        self.bridge = bridge
        self.mcp_executor = mcp_executor
        self.num_ctx_candidates = num_ctx_candidates
        self.max_steps = max_steps
        self.tools = build_compact_ollama_tools()
        self._messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        self._lock = threading.Lock()
        self._active_num_ctx = num_ctx_candidates[0]

    def reset(self) -> None:
        with self._lock:
            self._messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def set_model(self, model: str) -> None:
        model = model.strip()
        if model:
            self.model = model

    def _create_client(self):
        import ollama

        return ollama.Client(host=self.ollama_url, timeout=120)

    def _chat_with_vram_fallback(self, client: Any, messages: list[dict[str, Any]]) -> Any:
        """Invoke Ollama chat, stepping down num_ctx automatically if GPU VRAM is tight."""
        ordered_ctx = [self._active_num_ctx] + [c for c in self.num_ctx_candidates if c < self._active_num_ctx]
        last_exc: Exception | None = None
        for ctx in ordered_ctx:
            try:
                resp = client.chat(
                    model=self.model,
                    messages=messages,
                    tools=self.tools,
                    stream=False,
                    options={"temperature": 0.2, "num_ctx": ctx},
                )
                self._active_num_ctx = ctx
                return resp
            except Exception as exc:
                last_exc = exc
                err_txt = str(exc).lower()
                if any(tok in err_txt for tok in ("out of memory", "cudamalloc", "cuda", "kv cache", "buffer")):
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    def _execute_tool(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if self.mcp_executor is not None:
            return self.mcp_executor(tool_name, args)
        assert self.bridge is not None
        return _dispatch_to_bridge(self.bridge, tool_name, args)

    def ask(
        self,
        query: str,
        *,
        on_tool_call: Callable[[str, dict[str, Any]], None] | None = None,
        on_tool_result: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Process one user prompt with Qwen2.5 7B, executing Octopus visualization tools."""
        prompt = query.strip()
        if not prompt:
            return {"ok": False, "reply": "", "tool_events": []}

        with self._lock:
            client = self._create_client()
            self._messages.append({"role": "user", "content": prompt})
            tool_events: list[dict[str, Any]] = []
            final_reply = ""

            for _step in range(self.max_steps):
                response = self._chat_with_vram_fallback(client, self._messages)
                msg = response.message
                content = (getattr(msg, "content", None) or "").strip()
                tool_calls = getattr(msg, "tool_calls", None) or []

                assistant_entry: dict[str, Any] = {"role": "assistant", "content": content}
                if tool_calls:
                    assistant_entry["tool_calls"] = [
                        call.model_dump() if hasattr(call, "model_dump") else call
                        for call in tool_calls
                    ]
                self._messages.append(assistant_entry)

                if not tool_calls:
                    final_reply = content
                    break

                for call in tool_calls:
                    fn = call.function if hasattr(call, "function") else call["function"]
                    name = fn.name if hasattr(fn, "name") else fn["name"]
                    raw_args = fn.arguments if hasattr(fn, "arguments") else fn.get("arguments", {})
                    args = normalize_tool_arguments(name, raw_args)

                    if on_tool_call is not None:
                        on_tool_call(name, args)

                    try:
                        result = self._execute_tool(name, args)
                    except Exception as exc:
                        result = {"ok": False, "error": str(exc)}

                    tool_events.append({"tool": name, "args": args, "result": result})
                    if on_tool_result is not None:
                        on_tool_result(name, result)

                    self._messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(result, ensure_ascii=False)[:1200],
                        }
                    )
            else:
                final_reply = "Completed Octopus visual projection."

            # Keep context bounded to fit comfortably inside local 4K context window
            if len(self._messages) > 16:
                self._messages = [self._messages[0], *self._messages[-12:]]

            return {
                "ok": True,
                "model": self.model,
                "num_ctx": self._active_num_ctx,
                "reply": final_reply,
                "tool_events": tool_events,
            }

    def ask_in_background(
        self,
        query: str,
        bridge: GuiCommandBridge,
    ) -> threading.Thread:
        """Run `ask` on a daemon thread and emit Qt bridge signals with progress and results."""

        def _worker() -> None:
            bridge.ai_status_changed.emit(True, f"{self.model} thinking...")
            bridge.log_event.emit("AI", f"[{self.model}] {query.strip()}")
            try:
                res = self.ask(
                    query,
                    on_tool_call=lambda name, args: bridge.ai_tool_event.emit(
                        name, str(args.get("title") or args.get("viz_id") or "")
                    ),
                )
                reply = str(res.get("reply") or "").strip()
                if not reply and res.get("tool_events"):
                    titles = [
                        str(ev["args"].get("title") or ev["tool"])
                        for ev in res["tool_events"]
                    ]
                    reply = f"Projected via Octopus: {', '.join(titles)}"
                bridge.ai_response_ready.emit(self.model, reply)
                bridge.log_event.emit("AI", f"Done ({len(res.get('tool_events', []))} tool calls)")
            except Exception as exc:
                err_msg = str(exc)
                bridge.ai_error_ready.emit(err_msg)
                bridge.log_event.emit("ERR", f"Ollama AI: {err_msg}")
            finally:
                bridge.ai_status_changed.emit(False, "ready")

        thread = threading.Thread(target=_worker, name="OctopusOllamaWorker", daemon=True)
        thread.start()
        return thread
