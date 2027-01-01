"""Application bootstrap wiring Qt GUI, VisualizationManager, WebAssetServer, and FastMCP."""

from __future__ import annotations

import argparse
import ctypes
import importlib
import os
import platform
import sys
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication

from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.async_manager import AsyncManager
from vision.core.event_bus import EventBus
from vision.core.layout_engine import LayoutEngine
from vision.core.models import (
    NotificationPayload,
    PatchMode,
    PresentVisualizationRequest,
    VizType,
    WindowGeometry,
    WindowMode,
)
from vision.core.performance_manager import PerformanceManager
from vision.core.storage import StateStore
from vision.core.viz_manager import VisualizationManager
from vision.core.workspace_manager import WorkspaceManager

if TYPE_CHECKING:
    from vision.voice.voice_controller import VoiceController

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "AgentOrchestrator": ("vision.core.agent_orchestrator", "AgentOrchestrator"),
    "McpServerRunner": ("vision.mcp_server.server", "McpServerRunner"),
    "CommanderWindow": ("vision.ui.commander_window", "CommanderWindow"),
    "HolographicToast": ("vision.ui.hud_toast", "HolographicToast"),
    "IntroWindow": ("vision.ui.intro_window", "IntroWindow"),
    "JarvisStartupHud": ("vision.ui.jarvis_startup_hud", "JarvisStartupHud"),
    "JarvisVoiceHud": ("vision.ui.jarvis_startup_hud", "JarvisVoiceHud"),
    "NexusConsoleWindow": ("vision.ui.nexus_console", "NexusConsoleWindow"),
    "JarvisSystemStatsHud": ("vision.ui.system_stats_hud", "JarvisSystemStatsHud"),
    "LocalWebAssetServer": ("vision.viz.web_server", "LocalWebAssetServer"),
    "VisualEngine": ("vision.visual.visual_engine", "VisualEngine"),
    "SpeechPriority": ("vision.voice.speech_queue", "SpeechPriority"),
    "VoiceController": ("vision.voice.voice_controller", "VoiceController"),
}


def __getattr__(name: str) -> Any:
    spec = _LAZY_EXPORTS.get(name)
    if spec is not None:
        mod = importlib.import_module(spec[0])
        return getattr(mod, spec[1])
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def get_system_telemetry(workspace: WorkspaceManager, viz_manager: VisualizationManager) -> dict:
    """Gather lightweight host hardware & VISION runtime telemetry without extra dependencies."""
    mem_total_mb = 0
    mem_avail_mb = 0
    mem_pct = 0
    if sys.platform == "win32":
        try:
            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                mem_total_mb = int(stat.ullTotalPhys // (1024 * 1024))
                mem_avail_mb = int(stat.ullAvailPhys // (1024 * 1024))
                mem_pct = int(stat.dwMemoryLoad)
        except Exception:
            pass

    bounds = viz_manager.layout_engine.get_workspace_bounds()
    return {
        "ok": True,
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "cpu_cores": os.cpu_count() or 1,
        "python_version": platform.python_version(),
        "memory_total_mb": mem_total_mb,
        "memory_available_mb": mem_avail_mb,
        "memory_load_percent": mem_pct,
        "screen_width": workspace.screen_width,
        "screen_height": workspace.screen_height,
        "available_bounds": {
            "x": bounds.x(),
            "y": bounds.y(),
            "width": bounds.width(),
            "height": bounds.height(),
        },
        "active_visualizations": len(viz_manager.list_records()),
        "active_browsers": len(workspace.primary_browsers) + len(workspace.extra_browsers),
        "hud_settings": workspace.hud_settings.model_dump(),
    }


def _register_bridge_handlers(
    bridge: GuiCommandBridge,
    viz_manager: VisualizationManager,
    voice_controller: VoiceController | None = None,
) -> None:
    """Bind MCP/worker actions to main-thread VisualizationManager and VoiceController methods."""

    def handle_create(data: dict) -> dict:
        viz_type: VizType = data["viz_type"]
        title: str = data["title"]
        payload: dict = data["payload"]
        viz_id: str | None = data.get("viz_id")
        geo_dict = data.get("geometry")
        geometry = WindowGeometry.model_validate(geo_dict) if geo_dict else None
        window_mode: WindowMode | None = data.get("window_mode")
        res = viz_manager.create_or_replace(
            viz_type=viz_type,
            title=title,
            payload=payload,
            viz_id=viz_id,
            geometry=geometry,
            window_mode=window_mode,
        )
        res_dict = res.model_dump()
        if voice_controller is not None:
            voice_controller.on_hud_event("viz.create", data, res_dict)
        return res_dict

    def handle_update(data: dict) -> dict:
        geo_dict = data.get("geometry")
        geometry = WindowGeometry.model_validate(geo_dict) if geo_dict else None
        mode: PatchMode = data.get("mode", "merge")
        res = viz_manager.update_visualization(
            viz_id=data["viz_id"],
            mode=mode,
            title=data.get("title"),
            payload=data.get("payload"),
            geometry=geometry,
            focus=bool(data.get("focus", True)),
        )
        res_dict = res.model_dump()
        if voice_controller is not None:
            voice_controller.on_hud_event("viz.update", data, res_dict)
        return res_dict

    def handle_close(data: dict) -> dict:
        return viz_manager.close_visualization(
            viz_id=data.get("viz_id"),
            close_all=bool(data.get("close_all", False)),
        )

    def handle_status(data: dict) -> dict:
        res = viz_manager.get_status(include_payloads=bool(data.get("include_payloads", False)))
        return res.model_dump()

    def handle_arrange(data: dict) -> dict:
        return viz_manager.arrange_workspace(
            layout=data.get("layout", "grid"),
            placements=data.get("placements"),
            include_browsers=bool(data.get("include_browsers", True)),
        )

    def handle_list(data: dict) -> dict:
        items = viz_manager.list_visualizations(
            include_payloads=bool(data.get("include_payloads", False))
        )
        return {"ok": True, "count": len(items), "visualizations": items}

    def handle_viz_status(data: dict) -> dict:
        return viz_manager.get_visualization_status(
            viz_id=data["viz_id"],
            include_payload=bool(data.get("include_payload", False)),
        )

    def handle_viz_state(data: dict) -> dict:
        return viz_manager.set_window_state(
            viz_id=data["viz_id"],
            visible=data.get("visible"),
            minimized=data.get("minimized"),
            collapsed=data.get("collapsed"),
            pinned=data.get("pinned"),
            click_through=data.get("click_through"),
        )

    def handle_viz_expand(data: dict) -> dict:
        return viz_manager.set_density_state(
            viz_id=data["viz_id"],
            state=data.get("state", "expanded"),
        )

    def handle_viz_filter(data: dict) -> dict:
        return viz_manager.filter_visualization(
            viz_id=data["viz_id"],
            query=str(data.get("query") or ""),
            filters=data.get("filters"),
        )

    def handle_viz_update_section(data: dict) -> dict:
        return viz_manager.update_section(
            viz_id=data["viz_id"],
            section_key=str(data["section_key"]),
            content=data["content"],
            mode=data.get("mode", "merge"),
        ).model_dump()

    def handle_viz_switch_type(data: dict) -> dict:
        return viz_manager.switch_viz_type(
            viz_id=data["viz_id"],
            new_viz_type=data["new_viz_type"],
            payload=data.get("payload"),
            title=data.get("title"),
        ).model_dump()

    def handle_viz_capabilities(_data: dict) -> dict:
        from vision.presentation.visualization_registry import VisualizationRegistry

        reg = VisualizationRegistry()
        return {
            "ok": True,
            "viz_types": reg.list_viz_types(),
            "hud_categories": reg.list_hud_categories(),
            "density_states": ["compact", "expanded", "maximized"],
            "presentation_mode": viz_manager.workspace.info_preferences.presentation_mode,
        }

    def handle_present(data: dict) -> dict:
        req = PresentVisualizationRequest.model_validate(data)
        if req.plan_summary:
            bridge.log_event.emit("PLAN", f"{req.title}: {req.plan_summary}")
        out = viz_manager.present_visualization(req)
        if voice_controller is not None:
            voice_controller.on_hud_event("viz.present", data, out)
        return out

    def handle_show_webpages(data: dict) -> dict:
        return viz_manager.show_webpages(
            pages=list(data.get("pages") or []),
            layout=str(data.get("layout") or "grid"),
            window_mode=data.get("window_mode"),
        )

    def handle_browser_open_source(data: dict) -> dict:
        return viz_manager.open_source_in_browser(
            url=str(data.get("url") or ""),
            title=str(data.get("title") or ""),
            source_viz_id=data.get("source_viz_id"),
            originating_hud_id=data.get("originating_hud_id"),
            originating_hud_title=str(data.get("originating_hud_title") or ""),
            research_session_id=data.get("research_session_id"),
            source_id=str(data.get("source_id") or ""),
            new_window=bool(data.get("new_window", False)),
        )

    def handle_browser_control(data: dict) -> dict:
        geo_raw = data.get("geometry")
        geo = WindowGeometry.model_validate(geo_raw) if isinstance(geo_raw, dict) else None
        return viz_manager.control_browser_hud(
            action=str(data.get("action") or "navigate"),
            viz_id=data.get("viz_id"),
            originating_hud_id=data.get("originating_hud_id"),
            research_session_id=data.get("research_session_id"),
            source_id=str(data.get("source_id") or ""),
            tab_id=data.get("tab_id"),
            tab_index=int(data["tab_index"]) if data.get("tab_index") is not None else None,
            new_tab=bool(data.get("new_tab", False)),
            url=data.get("url"),
            query=data.get("query"),
            engine=str(data.get("engine") or "duckduckgo"),
            title=data.get("title"),
            zoom=float(data["zoom"]) if data.get("zoom") is not None else None,
            pinned=data.get("pinned"),
            collapsed=data.get("collapsed"),
            geometry=geo,
            window_mode=data.get("window_mode"),
        )

    def handle_browser_multi_search(data: dict) -> dict:
        return viz_manager.launch_multi_search(
            query=str(data.get("query") or ""),
            engines=list(data["engines"]) if data.get("engines") is not None else None,
            layout=str(data.get("layout") or "grid"),
            window_mode=data.get("window_mode"),
            use_existing_browsers=bool(data.get("use_existing_browsers", True)),
        )

    def handle_browser_state(data: dict) -> dict:
        return viz_manager.get_browser_state(
            viz_id=data.get("viz_id"),
            originating_hud_id=data.get("originating_hud_id"),
            research_session_id=data.get("research_session_id"),
            browser_id=data.get("browser_id"),
            include_content=bool(data.get("include_content", False)),
        )

    def handle_browser_registry(data: dict) -> dict:
        entries = viz_manager.browser_instance_manager.list_registry(
            research_session_id=data.get("research_session_id"),
        )
        return {"ok": True, "count": len(entries), "registry": entries}

    _active_toasts: list[Any] = []

    def handle_notify(data: dict) -> dict:
        note = NotificationPayload.model_validate(data)
        bridge.notification_requested.emit(note.title, note.message, note.level, note.duration_ms)
        if viz_manager.workspace.console_window is None and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            from vision.ui.hud_toast import HolographicToast

            toast = HolographicToast(note.title, note.message, note.level, note.duration_ms)
            _active_toasts.append(toast)
            toast.destroyed.connect(lambda *_, t=toast: _active_toasts.remove(t) if t in _active_toasts else None)
            toast.show()
            toast.raise_()
        if voice_controller is not None:
            voice_controller.on_hud_event("app.notify", note.model_dump())
        return {"ok": True, "notified": True, "title": note.title, "level": note.level}

    def _arm_clear_before_next_hud() -> None:
        viz_manager.arm_clear_before_next_hud()
        hc = getattr(viz_manager.workspace, "hud_coordinator", None)
        if hc is not None:
            hc._clear_floating_before_next_hud = True

    def handle_arm_clear(_data: dict) -> dict:
        _arm_clear_before_next_hud()
        return {"ok": True, "armed": True}

    def handle_voice_task_start(data: dict) -> dict:
        _arm_clear_before_next_hud()
        user_request = str(data.get("user_request") or "")
        plan_summary = str(data.get("plan_summary") or "")
        task_id = data.get("task_id")
        if data.get("show_hud"):
            bridge.notification_requested.emit(
                "TASK INITIALIZED",
                user_request or plan_summary or "Processing request...",
                "info",
                4000,
            )
        if voice_controller is None:
            return {"ok": True, "voice_active": False}
        tid = voice_controller.on_task_started(
            user_request,
            task_id=task_id,
            plan_summary=plan_summary,
            announce=bool(data.get("announce", True)),
            language=str(data.get("language") or "auto"),
        )
        return {"ok": True, "task_id": tid, "voice_enabled": voice_controller.settings.enabled}

    def handle_voice_task_progress(data: dict) -> dict:
        if voice_controller is None:
            return {"ok": True, "voice_active": False}
        voice_controller.on_task_progress(
            str(data.get("action") or "Processing"),
            result=data.get("result"),
            hud_title=data.get("hud_title"),
            viz_type=data.get("viz_type"),
            success=bool(data.get("success", True)),
            important=bool(data.get("important", False)),
            announce=bool(data.get("announce", True)),
        )
        return {"ok": True, "voice_enabled": voice_controller.settings.enabled}

    def handle_voice_task_complete(data: dict) -> dict:
        if voice_controller is None:
            return {"ok": True, "voice_active": False}
        if data.get("completed_actions"):
            for act in data["completed_actions"]:
                voice_controller.tracker.record_action(str(act), success=True)
        if data.get("failed_actions"):
            for act in data["failed_actions"]:
                voice_controller.tracker.record_action(str(act), success=False)
        voice_controller.on_task_completed(
            final_response=str(data.get("final_response") or ""),
            important_results=data.get("important_results"),
            status=data.get("task_status"),
            user_request=data.get("user_request"),
            spoken_summary=data.get("spoken_summary"),
            language=data.get("language"),
        )
        return {"ok": True, "voice_enabled": voice_controller.settings.enabled}

    def handle_voice_speak(data: dict) -> dict:
        if voice_controller is None:
            return {"ok": True, "spoken": False}
        from vision.voice.speech_queue import SpeechPriority

        prio_map = {
            "low": SpeechPriority.LOW,
            "medium": SpeechPriority.MEDIUM,
            "high": SpeechPriority.HIGH,
            "final": SpeechPriority.FINAL,
        }
        prio = prio_map.get(str(data.get("priority") or "medium").lower(), SpeechPriority.MEDIUM)
        if "task_context" in data and isinstance(data["task_context"], dict):
            ok = voice_controller.speak_task_context(data["task_context"], priority=prio)
        else:
            ok = voice_controller.speak_text(
                str(data.get("message") or ""),
                priority=prio,
                language=str(data.get("language") or "auto"),
            )
        return {"ok": True, "queued": ok}

    def handle_voice_stop(_data: dict) -> dict:
        if voice_controller is not None:
            voice_controller.stop_speaking()
        return {"ok": True, "stopped": True}

    def handle_voice_status(_data: dict) -> dict:
        if voice_controller is None:
            return {"ok": True, "available": False}
        active = voice_controller.tracker.active_context
        return {
            "ok": True,
            "available": True,
            "settings": voice_controller.settings.model_dump(),
            "is_busy": voice_controller.engine.is_busy(),
            "queue_length": len(voice_controller.queue),
            "active_task": active.to_dict() if active else None,
        }

    def handle_system_info(_data: dict) -> dict:
        return get_system_telemetry(viz_manager.workspace, viz_manager)

    def handle_agent_status(_data: dict) -> dict:
        ws = viz_manager.workspace
        sr = getattr(ws, "session_registry", None)
        return {
            "ok": True,
            "mcp_running": ws.mcp_running,
            "mcp_url": ws.mcp_url,
            "web_assets_url": ws.web_assets_url,
            "agent_active": bridge.mcp_connected_ever,
            "total_mcp_calls": bridge.total_mcp_calls,
            "last_mcp_tool": bridge.last_mcp_tool,
            "last_mcp_at": bridge.last_mcp_at,
            "active_visualizations": len(viz_manager.list_records()),
            "tool_metrics": bridge.metrics_snapshot(),
            "sessions": sr.list_sessions() if sr is not None else [],
        }

    def handle_visual_evaluate(data: dict) -> dict:
        ve = viz_manager.workspace.visual_engine
        if ve is None:
            return {"ok": True, "available": False}
        decision = ve.process_request(
            target_id=str(data.get("target_id") or "*"),
            user_request=str(data.get("user_request") or ""),
            entities=data.get("entities") or [],
            search_results=data.get("search_results") or [],
            page_urls=data.get("page_urls") or [],
            web_content=str(data.get("web_content") or ""),
            final_response=str(data.get("final_response") or ""),
        )
        return {"ok": True, "available": True, "decision": decision.model_dump()}

    def handle_visual_status(_data: dict) -> dict:
        ve = viz_manager.workspace.visual_engine
        if ve is None:
            return {"ok": True, "available": False}
        return {
            "ok": True,
            "available": True,
            "settings": ve.settings.model_dump(),
            "cache": ve.cache.stats(),
        }

    def handle_visual_clear_cache(_data: dict) -> dict:
        ve = viz_manager.workspace.visual_engine
        if ve is not None:
            ve.clear_cache()
        return {"ok": True, "cleared": ve is not None}

    def handle_agent_pending(data: dict) -> dict:
        ao = viz_manager.workspace.agent_orchestrator
        if ao is None:
            return {"ok": True, "requests": []}
        clear = bool(data.get("clear", True))
        items = ao.get_pending_requests(clear=clear)
        return {"ok": True, "count": len(items), "requests": items}

    def handle_agent_ask(data: dict) -> dict:
        ao = viz_manager.workspace.agent_orchestrator
        if ao is None:
            return {"ok": False, "error": "AgentOrchestrator unavailable"}
        query = str(data.get("query") or "").strip()
        if not query:
            return {"ok": False, "error": "Empty query"}
        req_id = ao.ask(query, source=str(data.get("source") or "mcp"))
        return {"ok": True, "request_id": req_id, "query": query}

    def _intel_or_err():
        ie = viz_manager.workspace.agent_intelligence
        return ie

    def handle_intel_envelope(data: dict) -> dict:
        ie = _intel_or_err()
        if ie is None:
            return {"ok": False, "error": "AgentIntelligenceEngine unavailable"}
        if str(data.get("event_type") or "") == "intent":
            tid = str(data.get("task_id") or "").strip()
            if tid and ie.get_task_snapshot(tid) is None:
                _arm_clear_before_next_hud()
        return ie.process_envelope(data)

    def handle_intel_activity_state(data: dict) -> dict:
        ie = _intel_or_err()
        if ie is None:
            return {"ok": True, "active_task": None, "tasks": []}
        tid = data.get("task_id")
        snap = ie.get_task_snapshot(tid)
        return {
            "ok": True,
            "active_task_id": ie.active_task_id,
            "task": snap,
            "tasks": ie.list_tasks(),
        }

    def handle_intel_context_state(data: dict) -> dict:
        ie = _intel_or_err()
        if ie is None:
            return {"ok": True, "items": []}
        return ie.get_context_state(data.get("task_id"))

    def handle_intel_execution_plan(data: dict) -> dict:
        ie = _intel_or_err()
        if ie is None:
            return {"ok": True, "steps": []}
        return ie.get_execution_plan(data.get("task_id"))

    def _knowledge_engine():
        ws = viz_manager.workspace
        ke = getattr(ws, "contextual_knowledge", None)
        if ke is None:
            from vision.core.contextual_knowledge import ContextualKnowledgeEngine

            ke = ContextualKnowledgeEngine(
                intent_router=getattr(ws, "intent_router", None),
                preference_engine=getattr(ws, "preference_engine", None),
                search_service=getattr(ws, "search_service", None),
                agent_intelligence=getattr(ws, "agent_intelligence", None),
            )
            ws.contextual_knowledge = ke
        return ke

    def handle_knowledge_plan(data: dict) -> dict:
        _arm_clear_before_next_hud()
        ke = _knowledge_engine()
        prefs = viz_manager.workspace.info_preferences
        plan = ke.plan_knowledge(
            query=str(data.get("query") or ""),
            domain=data.get("domain"),
            session_id=str(data.get("session_id") or "default"),
            task_id=data.get("task_id"),
            preferences=prefs,
            dimensions_override=data.get("dimensions_override"),
            sources=data.get("sources"),
            gather_evidence=bool(data.get("gather_evidence", False)),
        )
        return {"ok": True, **plan.model_dump()}

    def handle_knowledge_briefing(data: dict) -> dict:
        ke = _knowledge_engine()
        prefs = viz_manager.workspace.info_preferences
        q_or_id = str(data.get("query_or_plan_id") or data.get("query") or "")
        is_existing_plan = bool(q_or_id and ke.get_plan(q_or_id) is not None)
        if not is_existing_plan and bool(data.get("project_huds", True)):
            _arm_clear_before_next_hud()
        plan = ke.get_briefing(
            query_or_plan_id=q_or_id,
            domain=data.get("domain"),
            dimensions_override=data.get("dimensions_override"),
            sources=data.get("sources"),
            preferences=prefs,
            session_id=str(data.get("session_id") or "default"),
        )
        presentation: dict[str, Any] | None = None
        if bool(data.get("project_huds", True)):
            hud_req = dict(plan.hud_plan or {})
            if data.get("custom_panels"):
                hud_req["panels"] = list(data["custom_panels"])
            if data.get("layout"):
                hud_req["layout"] = data["layout"]
            if hud_req.get("panels"):
                validated = PresentVisualizationRequest.model_validate(hud_req)
                presentation = viz_manager.present_visualization(validated)
                plan.projected_viz_ids = [p["viz_id"] for p in presentation.get("panels", []) if "viz_id" in p]
                if voice_controller is not None:
                    voice_controller.on_hud_event("viz.present", hud_req, presentation)
        return {
            "ok": True,
            "plan_id": plan.plan_id,
            "subject": plan.subject,
            "domain": plan.domain,
            "should_open_briefing": plan.should_open_briefing,
            "briefing": plan.briefing.model_dump() if plan.briefing else None,
            "coverage": plan.coverage_metrics,
            "projected_viz_ids": plan.projected_viz_ids,
            "presentation": presentation,
        }

    def handle_knowledge_expand(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.expand_dimension(
            plan_id=data.get("plan_id"),
            dimension_id=str(data.get("dimension_id") or ""),
            level=int(data.get("level") or 2),
            detail_content=data.get("detail_content"),
            sources=data.get("sources"),
        )
        hud_res: dict[str, Any] | None = None
        if bool(data.get("open_hud", True)) and res.get("hud"):
            hud = res["hud"]
            from vision.core.models import validate_viz_payload

            clean = validate_viz_payload(hud["viz_type"], hud["content"])
            hud_res = viz_manager.create_or_replace(
                viz_type=hud["viz_type"],
                title=str(hud.get("title") or "Dimension"),
                payload=clean,
                viz_id=hud.get("viz_id"),
            ).model_dump()
        res["hud_result"] = hud_res
        return res

    def handle_knowledge_explore_concept(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.explore_related_concept(
            plan_id=data.get("plan_id"),
            concept=str(data.get("concept") or ""),
            node_id=data.get("node_id"),
            relation_label=str(data.get("relation_label") or "related_to"),
        )
        if bool(data.get("update_graph", True)) and res.get("updated_graph"):
            g_id = res.get("graph_viz_id")
            if g_id and g_id in viz_manager._windows:
                viz_manager.update_visualization(
                    viz_id=g_id,
                    mode="replace",
                    payload=res["updated_graph"],
                    focus=False,
                )
        hud_res: dict[str, Any] | None = None
        if bool(data.get("open_hud", True)) and res.get("concept_hud"):
            hud = res["concept_hud"]
            from vision.core.models import validate_viz_payload

            clean = validate_viz_payload(hud["viz_type"], hud["content"])
            hud_res = viz_manager.create_or_replace(
                viz_type=hud["viz_type"],
                title=str(hud.get("title") or res.get("concept") or "Concept"),
                payload=clean,
                viz_id=hud.get("viz_id"),
            ).model_dump()
        res["hud_result"] = hud_res
        return res

    def handle_knowledge_coverage(data: dict) -> dict:
        ke = _knowledge_engine()
        return ke.get_coverage(plan_id=data.get("plan_id"))

    def _apply_graph_action(res: dict, explicit_viz_id: str | None) -> dict:
        target_vid = explicit_viz_id or res.get("graph_viz_id")
        if target_vid and res.get("graph_action"):
            dispatched = viz_manager.run_graph_action(str(target_vid), res["graph_action"])
            res["dispatched_to_hud"] = dispatched
        return res

    def handle_kg_expand_cluster(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.expand_cluster(plan_id=data.get("plan_id"), cluster_id=str(data.get("cluster_id") or ""))
        return _apply_graph_action(res, data.get("viz_id"))

    def handle_kg_collapse_cluster(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.collapse_cluster(plan_id=data.get("plan_id"), cluster_id=str(data.get("cluster_id") or ""))
        return _apply_graph_action(res, data.get("viz_id"))

    def handle_kg_focus_node(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.focus_node(
            plan_id=data.get("plan_id"),
            node_id=str(data.get("node_id") or ""),
            isolate=bool(data.get("isolate", False)),
        )
        return _apply_graph_action(res, data.get("viz_id"))

    def handle_kg_search(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.search_nodes(plan_id=data.get("plan_id"), query=str(data.get("query") or ""))
        return _apply_graph_action(res, data.get("viz_id"))

    def handle_kg_filter(data: dict) -> dict:
        ke = _knowledge_engine()
        res = ke.filter_graph(
            plan_id=data.get("plan_id"),
            category=data.get("category"),
            layout=data.get("layout"),
            relation_type=data.get("relation_type"),
        )
        return _apply_graph_action(res, data.get("viz_id"))

    def handle_kg_state(data: dict) -> dict:
        ke = _knowledge_engine()
        return ke.get_graph_state(plan_id=data.get("plan_id"))

    _knowledge_engine()

    if voice_controller is not None:
        bridge.tool_error_recorded.connect(
            lambda action, err: voice_controller.on_hud_event(
                "tool.error", {"action": action, "error": err}
            )
        )

    bridge.register_handler("viz.create", handle_create)
    bridge.register_handler("viz.arm_clear", handle_arm_clear)
    bridge.register_handler("viz.update", handle_update)
    bridge.register_handler("viz.close", handle_close)
    bridge.register_handler("viz.arrange", handle_arrange)
    bridge.register_handler("viz.list", handle_list)
    bridge.register_handler("viz.status", handle_viz_status)
    bridge.register_handler("viz.state", handle_viz_state)
    bridge.register_handler("viz.expand", handle_viz_expand)
    bridge.register_handler("viz.filter", handle_viz_filter)
    bridge.register_handler("viz.update_section", handle_viz_update_section)
    bridge.register_handler("viz.switch_type", handle_viz_switch_type)
    bridge.register_handler("viz.capabilities", handle_viz_capabilities)
    bridge.register_handler("viz.show_webpages", handle_show_webpages)
    bridge.register_handler("viz.present", handle_present)
    bridge.register_handler("browser.open_source", handle_browser_open_source)
    bridge.register_handler("browser.control", handle_browser_control)
    bridge.register_handler("browser.multi_search", handle_browser_multi_search)
    bridge.register_handler("browser.state", handle_browser_state)
    bridge.register_handler("browser.registry", handle_browser_registry)
    bridge.register_handler("app.status", handle_status)
    bridge.register_handler("app.notify", handle_notify)
    bridge.register_handler("app.system_info", handle_system_info)
    bridge.register_handler("app.agent_status", handle_agent_status)
    bridge.register_handler("voice.task_start", handle_voice_task_start)
    bridge.register_handler("voice.task_progress", handle_voice_task_progress)
    bridge.register_handler("voice.task_complete", handle_voice_task_complete)
    bridge.register_handler("voice.speak", handle_voice_speak)
    bridge.register_handler("voice.stop", handle_voice_stop)
    bridge.register_handler("voice.status", handle_voice_status)
    bridge.register_handler("visual.evaluate", handle_visual_evaluate)
    bridge.register_handler("visual.status", handle_visual_status)
    bridge.register_handler("visual.clear_cache", handle_visual_clear_cache)
    bridge.register_handler("agent.pending_requests", handle_agent_pending)
    bridge.register_handler("agent.ask", handle_agent_ask)
    bridge.register_handler("intel.envelope", handle_intel_envelope)
    bridge.register_handler("intel.activity_state", handle_intel_activity_state)
    bridge.register_handler("intel.context_state", handle_intel_context_state)
    bridge.register_handler("intel.execution_plan", handle_intel_execution_plan)
    bridge.register_handler("knowledge.plan", handle_knowledge_plan)
    bridge.register_handler("knowledge.briefing", handle_knowledge_briefing)
    bridge.register_handler("knowledge.expand_dimension", handle_knowledge_expand)
    bridge.register_handler("knowledge.explore_concept", handle_knowledge_explore_concept)
    bridge.register_handler("knowledge.coverage", handle_knowledge_coverage)
    bridge.register_handler("knowledge.graph.expand_cluster", handle_kg_expand_cluster)
    bridge.register_handler("knowledge.graph.collapse_cluster", handle_kg_collapse_cluster)
    bridge.register_handler("knowledge.graph.focus_node", handle_kg_focus_node)
    bridge.register_handler("knowledge.graph.search", handle_kg_search)
    bridge.register_handler("knowledge.graph.filter", handle_kg_filter)
    bridge.register_handler("knowledge.graph.state", handle_kg_state)


def run_app(ui_mode: str = "nexus", argv: list[str] | None = None) -> int:
    """Launch the VISION Agentic Visual Intelligence Platform with non-blocking lazy bootstrap."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--hud", action="store_true", help="Launch directly into Floating Commander HUD")
    parser.add_argument("--console", action="store_true", help="Launch directly into Control Console Dashboard")
    parser.add_argument("--legacy", action="store_true", help="Launch legacy IntroWindow UI")
    args, qt_args = parser.parse_known_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication([sys.argv[0], *qt_args])

    perf = PerformanceManager()
    perf.mark_startup_milestone("qt_ready_ms")
    event_bus = EventBus()
    async_manager = AsyncManager.global_instance()

    config = VisionConfig()
    store = StateStore()

    workspace = WorkspaceManager(config=config, store=store)
    workspace.ui_mode = ui_mode
    workspace.event_bus = event_bus
    workspace.async_manager = async_manager
    workspace.performance_manager = perf

    screen = app.primaryScreen()
    if screen is not None:
        geom = screen.geometry()
        workspace.screen_width = geom.width()
        workspace.screen_height = geom.height()

    layout_engine = LayoutEngine(config=config)
    viz_manager = VisualizationManager(
        workspace=workspace,
        layout_engine=layout_engine,
        store=store,
        web_base_url=workspace.web_assets_url,
    )
    bridge = GuiCommandBridge()

    def _create_console():
        from vision.ui.nexus_console import NexusConsoleWindow

        c = NexusConsoleWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
        )
        workspace.console_window = c
        return c

    workspace.set_console_factory(_create_console)

    runtime: dict[str, Any] = {
        "initialized": False,
        "web_server": None,
        "mcp_runner": None,
        "voice_controller": None,
        "visual_engine": None,
        "agent_orchestrator": None,
        "hud_coordinator": None,
        "voice_hud": None,
        "system_stats_hud": None,
    }

    def _init_subsystems(*, start_mcp_wait: bool = False) -> None:
        if runtime["initialized"]:
            return
        runtime["initialized"] = True

        from vision.animations.animation_manager import AnimationManager
        from vision.core.agent_intelligence import AgentIntelligenceEngine
        from vision.core.agent_orchestrator import AgentOrchestrator
        from vision.hud.hud_coordinator import HudCoordinator
        from vision.mcp_server.server import McpServerRunner
        from vision.mcp_server.session_registry import AgentSessionRegistry
        from vision.ui.jarvis_startup_hud import JarvisVoiceHud
        from vision.ui.system_stats_hud import JarvisSystemStatsHud
        from vision.visual.visual_engine import VisualEngine
        from vision.viz.web_server import LocalWebAssetServer
        from vision.voice.voice_controller import VoiceController

        async_manager.submit(store.ensure_legacy_files, task_id="init-legacy-files")

        web_server = LocalWebAssetServer(host=config.web_host, port=config.web_port)
        web_base_url = web_server.start()
        workspace.web_assets_url = web_base_url
        viz_manager.web_base_url = web_base_url.rstrip("/")

        voice_controller = VoiceController(store=store)
        workspace.voice_controller = voice_controller
        voice_controller.voice_log.connect(bridge.log_event)
        voice_controller.bind_event_bus(event_bus)

        visual_engine = VisualEngine(store=store, voice_controller=voice_controller)
        workspace.visual_engine = visual_engine
        visual_engine.visual_log.connect(bridge.log_event)

        agent_orchestrator = AgentOrchestrator(
            store=store,
            bridge=bridge,
            voice_controller=voice_controller,
            visual_engine=visual_engine,
            event_bus=event_bus,
            performance_manager=perf,
            async_manager=async_manager,
            viz_manager=viz_manager,
        )
        agent_intelligence = AgentIntelligenceEngine(
            event_bus=event_bus,
            performance_manager=perf,
        )
        workspace.agent_orchestrator = agent_orchestrator
        workspace.antigravity_cli = agent_orchestrator.antigravity_cli
        workspace.antigravity_auth = agent_orchestrator.antigravity_auth
        workspace.antigravity_models = agent_orchestrator.antigravity_models
        workspace.antigravity_controller = agent_orchestrator.antigravity_controller
        agent_orchestrator.antigravity_auth.refresh_status_async()
        agent_orchestrator.antigravity_models.discover_async()
        workspace.agent_intelligence = agent_intelligence
        workspace.context_manager = agent_orchestrator.context_mgr
        workspace.intent_router = agent_orchestrator.intent_router
        workspace.search_service = agent_orchestrator.search_service
        workspace.presentation_engine = agent_orchestrator.presentation_engine
        workspace.hud_router = agent_orchestrator.hud_router
        workspace.preference_engine = agent_orchestrator.hud_router.preference_engine
        agent_orchestrator.knowledge_engine.agent_intelligence = agent_intelligence
        workspace.contextual_knowledge = agent_orchestrator.knowledge_engine
        agent_orchestrator.agent_log.connect(bridge.log_event)
        agent_orchestrator.settings_changed.connect(
            lambda ag_s: voice_controller.engine.set_agent_credentials(ag_s.provider, ag_s.api_key)
        )

        anim_mgr = AnimationManager(
            low_gpu_mode=workspace.hud_settings.low_gpu_mode,
            animations_enabled=workspace.hud_settings.animations_enabled and workspace.info_preferences.animations_enabled,
        )
        hud_coordinator = HudCoordinator(
            event_bus=event_bus,
            layout_engine=layout_engine,
            agent_orchestrator=agent_orchestrator,
            agent_intelligence=agent_intelligence,
            info_preferences=workspace.info_preferences,
            preference_engine=workspace.preference_engine,
            voice_controller=voice_controller,
            visual_engine=visual_engine,
            animation_manager=anim_mgr,
            source_opener=viz_manager.open_source_in_browser,
        )
        workspace.hud_coordinator = hud_coordinator

        _register_bridge_handlers(bridge, viz_manager, voice_controller=voice_controller)

        session_registry = AgentSessionRegistry(event_bus=event_bus)
        workspace.session_registry = session_registry
        mcp_runner = McpServerRunner(
            config=config,
            bridge=bridge,
            event_bus=event_bus,
            session_registry=session_registry,
        )
        mcp_runner.start(wait=start_mcp_wait)
        workspace.mcp_running = mcp_runner.last_error is None

        voice_hud = JarvisVoiceHud(on_stop_requested=voice_controller.stop_speaking)
        voice_controller.speaking_state_changed.connect(voice_hud.on_speaking_state_changed)

        system_stats_hud = JarvisSystemStatsHud()
        system_stats_hud.set_low_gpu_mode(workspace.hud_settings.low_gpu_mode)
        workspace.system_stats_hud = system_stats_hud

        def _open_profiler_from_stats() -> None:
            from vision.monitoring.performance_profiler import PerformanceProfilerHud

            prof = runtime.get("perf_hud")
            if prof is None:
                prof = PerformanceProfilerHud(perf)
                runtime["perf_hud"] = prof
            prof.show()
            prof.raise_()

        system_stats_hud.profiler_requested.connect(_open_profiler_from_stats)

        runtime.update(
            {
                "web_server": web_server,
                "mcp_runner": mcp_runner,
                "voice_controller": voice_controller,
                "visual_engine": visual_engine,
                "agent_orchestrator": agent_orchestrator,
                "hud_coordinator": hud_coordinator,
                "voice_hud": voice_hud,
                "system_stats_hud": system_stats_hud,
            }
        )
        perf.mark_startup_milestone("subsystems_ready_ms")

    def _shutdown() -> None:
        if runtime["agent_orchestrator"] is not None and runtime["agent_orchestrator"].antigravity_controller is not None:
            runtime["agent_orchestrator"].antigravity_controller.cancel()
        if runtime["hud_coordinator"] is not None:
            runtime["hud_coordinator"].shutdown()
        if runtime["system_stats_hud"] is not None:
            runtime["system_stats_hud"].close()
        if runtime["voice_hud"] is not None:
            runtime["voice_hud"].close()
        if runtime["visual_engine"] is not None:
            runtime["visual_engine"].shutdown()
        if runtime["voice_controller"] is not None:
            runtime["voice_controller"].shutdown()
        if runtime["mcp_runner"] is not None:
            runtime["mcp_runner"].stop()
        if runtime["web_server"] is not None:
            runtime["web_server"].stop()
        async_manager.shutdown()
        store.close()

    app.aboutToQuit.connect(_shutdown)

    if args.hud:
        _init_subsystems()
        from vision.ui.commander_window import CommanderWindow

        workspace.editor_active = False
        commander = CommanderWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
            restore_last_urls=False,
        )
        workspace.commander_window = commander
        commander.show()
        perf.mark_startup_milestone("first_window_ms")
    elif args.legacy or ui_mode in {"classic", "responsive"}:
        _init_subsystems()
        from vision.ui.intro_window import IntroWindow

        intro = IntroWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
            ui_mode="responsive" if ui_mode == "responsive" else "classic",
        )
        workspace.intro_window = intro
        intro.show()
        perf.mark_startup_milestone("first_window_ms")
    elif args.console:
        _init_subsystems()
        console = _create_console()
        console.show()
        perf.mark_startup_milestone("first_window_ms")
    else:
        workspace.editor_active = False

        def _ensure_commander():
            _init_subsystems()
            if workspace.commander_window is None:
                from vision.ui.commander_window import CommanderWindow

                workspace.commander_window = CommanderWindow(
                    workspace=workspace,
                    viz_manager=viz_manager,
                    bridge=bridge,
                    restore_last_urls=False,
                )
            return workspace.commander_window

        def _reveal_commander() -> None:
            cmd = _ensure_commander()
            vh = runtime["voice_hud"]
            sh = runtime["system_stats_hud"]
            if vh is not None:
                vh.set_suppressed(False)
            if sh is not None and workspace.agent_settings.show_system_hud:
                sh.show()
            cmd.show()
            cmd.raise_()
            cmd.activateWindow()
            cmd.form7.lineEdit.setFocus()

        if workspace.agent_settings.show_startup_hud:
            from vision.ui.jarvis_startup_hud import JarvisStartupHud

            startup_hud = JarvisStartupHud()
            startup_hud.finished.connect(_reveal_commander)
            startup_hud.show()
            perf.mark_startup_milestone("first_window_ms")

            def _deferred_boot() -> None:
                _init_subsystems()
                vc = runtime["voice_controller"]
                vh = runtime["voice_hud"]
                if vh is not None:
                    vh.set_suppressed(True)
                if vc is not None:
                    vc.speaking_state_changed.connect(startup_hud.set_speaking)
                    if (
                        vc.settings.enabled
                        and not vc.settings.muted
                        and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
                    ):
                        from vision.voice.speech_queue import SpeechPriority

                        vc.speak_text(
                            "J.A.R.V.I.S. online. Holographic interface ready.",
                            priority=SpeechPriority.HIGH,
                        )
                _ensure_commander()

            QTimer.singleShot(0, _deferred_boot)
        else:
            _reveal_commander()
            perf.mark_startup_milestone("first_window_ms")

    return app.exec()
