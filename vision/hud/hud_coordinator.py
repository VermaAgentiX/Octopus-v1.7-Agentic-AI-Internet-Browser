"""HudCoordinator connecting EventBus + AgentOrchestrator + VisualEngine to the 9 HUDs."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import QObject, Signal

from vision.animations.animation_manager import AnimationManager
from vision.core.agent_intelligence import AgentIntelligenceEngine
from vision.core.event_bus import BusEvent, EventBus
from vision.core.intent_router import IntentClassification, IntentRouter
from vision.core.layout_engine import LayoutEngine
from vision.core.models import InformationPreferences
from vision.hud.agent_activity_hud import AgentActivityHud
from vision.hud.agent_performance_hud import AgentPerformanceHud
from vision.hud.analytics_hud import AnalyticsHud
from vision.hud.base_hud import BaseHoloHud
from vision.hud.command_hud import CommandHud
from vision.hud.context_hud import ContextExplorerHud
from vision.hud.execution_hud import ExecutionPlanHud
from vision.hud.image_hud import ImageHud
from vision.hud.intent_hud import AgentIntentHud
from vision.hud.monitoring_hud import MonitoringHud
from vision.hud.navigation_hud import NavigationHud
from vision.hud.neural_graph_hud import AgentNeuralGraphHud
from vision.hud.research_hud import ResearchHud
from vision.hud.technical_hud import TechnicalHud
from vision.hud.terminal_hud import LiveAgentTerminalHud
from vision.hud.voice_hud import VoiceHud
from vision.presentation.information_engine import PresentationBundle
from vision.presentation.preference_engine import InformationPreferenceEngine


class HudCoordinator(QObject):
    """Coordinates progressive multi-HUD rendering, spatial placement, and interactive actions."""

    hud_opened = Signal(str, str)  # hud_id, category

    TABBED_INTEL_CATEGORIES: tuple[str, ...] = (
        "intent",
        "agent_performance",
        "terminal",
        "context",
        "neural_graph",
    )

    def __init__(
        self,
        *,
        event_bus: EventBus,
        layout_engine: LayoutEngine,
        agent_orchestrator: Any = None,
        agent_intelligence: Optional[AgentIntelligenceEngine] = None,
        info_preferences: Optional[InformationPreferences] = None,
        preference_engine: Optional[InformationPreferenceEngine] = None,
        voice_controller: Any = None,
        visual_engine: Any = None,
        animation_manager: Optional[AnimationManager] = None,
        source_opener: Any = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.event_bus = event_bus
        self.layout_engine = layout_engine
        self.agent_orchestrator = agent_orchestrator
        self.agent_intelligence = agent_intelligence
        self.info_preferences = info_preferences or InformationPreferences()
        self.preference_engine = preference_engine or InformationPreferenceEngine()
        self._intent_router = IntentRouter()
        self.voice_controller = voice_controller
        self.visual_engine = visual_engine
        self.anim = animation_manager or AnimationManager(parent=self)
        self._source_opener = source_opener

        self._huds: dict[str, BaseHoloHud] = {}
        self._tab_host: Any = None
        self._clear_floating_before_next_hud: bool = False
        self._last_request_id: str = ""
        self._last_query: str = ""
        self._last_bundle: Optional[PresentationBundle] = None
        self._last_sources: list[dict[str, Any]] = []
        self._enabled = True

        self._unsubs = [
            self.event_bus.subscribe("query.submitted", self._on_query_submitted),
            self.event_bus.subscribe("query.intent", self._on_query_intent),
            self.event_bus.subscribe("agent.tool", self._on_agent_tool),
            self.event_bus.subscribe("agent.partial_text", self._on_partial_text),
            self.event_bus.subscribe("agent.sources", self._on_sources),
            self.event_bus.subscribe("agent.final", self._on_final),
            self.event_bus.subscribe("agent.error", self._on_error),
            self.event_bus.subscribe("agent.cancelled", self._on_cancelled),
        ]
        if self.agent_intelligence is not None:
            self.agent_intelligence.task_state_updated.connect(self._on_intel_task_updated)
            self.agent_intelligence.terminal_entry_added.connect(self._on_intel_terminal_entry)
            if hasattr(self.agent_intelligence, "terminal_entries_batched"):
                self.agent_intelligence.terminal_entries_batched.connect(self._on_intel_terminal_batch)
            self.agent_intelligence.neural_graph_updated.connect(self._on_intel_graph_updated)

    def apply_preferences(self, prefs: InformationPreferences) -> None:
        self.info_preferences = prefs
        self.anim.set_preferences(
            animations_enabled=prefs.animations_enabled,
            low_gpu_mode=self.anim.low_gpu_mode,
        )
        exec_hud = self._huds.get("execution")
        if isinstance(exec_hud, ExecutionPlanHud):
            exec_hud.set_detail_visibility(
                show_inputs=prefs.show_tool_inputs,
                show_outputs=prefs.show_tool_outputs,
            )

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def set_tab_host(self, host: Any) -> None:
        """Bind BottomSearchBarWidget (or compatible tab host) for embedded intel HUDs."""
        self._tab_host = host
        if host is None:
            return
        cmd_hud = self._huds.get("command")
        if cmd_hud is not None and cmd_hud.isVisible():
            cmd_hud.hide()
        for cat in self.TABBED_INTEL_CATEGORIES:
            hud = self._huds.get(cat)
            if hud is not None:
                self._attach_to_tab_host(cat, hud)

    def is_tabbed_category(self, category: str) -> bool:
        return self._tab_host is not None and category in self.TABBED_INTEL_CATEGORIES

    def _attach_to_tab_host(self, category: str, hud: BaseHoloHud) -> None:
        if self._tab_host is None or category not in self.TABBED_INTEL_CATEGORIES:
            return
        if hud.isWindow() and hud.isVisible():
            hud.hide()
        if hasattr(self._tab_host, "attach_intel_hud_tab"):
            self._tab_host.attach_intel_hud_tab(category, hud)

    def _present_hud(self, category: str, hud: BaseHoloHud) -> None:
        if self.is_tabbed_category(category):
            self._attach_to_tab_host(category, hud)
        elif not hud.isVisible():
            hud.animated_show()

    def get_hud(self, category: str, *, create: bool = True) -> Optional[BaseHoloHud]:
        hud = self._huds.get(category)
        if hud is not None:
            return hud
        if not create:
            return None

        cls_map: dict[str, type[BaseHoloHud]] = {
            "command": CommandHud,
            "intent": AgentIntentHud,
            "execution": ExecutionPlanHud,
            "context": ContextExplorerHud,
            "neural_graph": AgentNeuralGraphHud,
            "terminal": LiveAgentTerminalHud,
            "research": ResearchHud,
            "analytics": AnalyticsHud,
            "technical": TechnicalHud,
            "monitoring": MonitoringHud,
            "agent_performance": AgentPerformanceHud,
            "image": ImageHud,
            "agent_activity": AgentActivityHud,
            "navigation": NavigationHud,
        }
        cls = cls_map.get(category, CommandHud)
        hud = cls(hud_id=f"native-{category}", animation_manager=self.anim)
        if isinstance(hud, ExecutionPlanHud):
            hud.set_detail_visibility(
                show_inputs=self.info_preferences.show_tool_inputs,
                show_outputs=self.info_preferences.show_tool_outputs,
            )
            if self.agent_intelligence is not None:
                hud.pause_updates_toggled.connect(self.agent_intelligence.set_paused)
        elif isinstance(hud, LiveAgentTerminalHud) and self.agent_intelligence is not None:
            hud.pause_toggled.connect(self.agent_intelligence.set_paused)
        hud.set_peer_rects_provider(self._get_peer_rects_for)
        self._wire_hud_controls(hud)
        self._huds[category] = hud
        if self.is_tabbed_category(category):
            self._attach_to_tab_host(category, hud)
        else:
            self._place_hud(category, hud)
        self.hud_opened.emit(hud.hud_id, category)
        return hud

    def _get_peer_rects_for(self, self_hud_id: str) -> list[tuple[Any, bool]]:
        peers: list[tuple[Any, bool]] = []
        for h in self._huds.values():
            if h.hud_id == self_hud_id:
                continue
            try:
                if h.isVisible():
                    peers.append((h.geometry(), bool(getattr(h, "_pinned", False))))
            except RuntimeError:
                continue
        return peers

    def _wire_hud_controls(self, hud: BaseHoloHud) -> None:
        if self.agent_orchestrator is not None:
            hud.retry_requested.connect(lambda rid: self.agent_orchestrator.retry(rid or self._last_request_id))
            hud.stop_requested.connect(lambda rid: self.agent_orchestrator.cancel(rid or self._last_request_id))
            hud.continue_requested.connect(lambda rid: self.agent_orchestrator.continue_task(rid or self._last_request_id))
            hud.followup_submitted.connect(
                lambda _rid, txt: self.agent_orchestrator.ask(txt, source="hud_followup")
            )
        if self.voice_controller is not None:
            hud.voice_toggled.connect(
                lambda: self.voice_controller.set_muted(not self.voice_controller.settings.muted)
            )
        if self.visual_engine is not None:
            hud.visuals_toggled.connect(self._toggle_visuals)
        hud.source_link_clicked.connect(self._on_source_link_clicked)
        hud.hud_switch_requested.connect(self._on_switch_hud)
        hud.closed_with_id.connect(lambda hid: self._cleanup_closed(hid))

    def set_source_opener(self, opener: Any) -> None:
        self._source_opener = opener

    def _on_source_link_clicked(self, payload: dict[str, Any]) -> None:
        url = str(payload.get("source_url") or "")
        title = str(payload.get("source_title") or "")
        hud_id = str(payload.get("originating_hud_id") or "")
        hud_title = str(payload.get("originating_hud_title") or "")
        session_id = str(payload.get("research_session_id") or "default")
        source_id = str(payload.get("source_id") or "")
        if callable(self._source_opener):
            self._source_opener(
                url,
                title=title,
                source_viz_id=hud_id,
                originating_hud_id=hud_id,
                originating_hud_title=hud_title,
                research_session_id=session_id,
                source_id=source_id,
            )
            return
        from vision.core.workspace_manager import WorkspaceManager

        WorkspaceManager.dispatch_active_source_url(
            url,
            title=title,
            source_viz_id=hud_id,
            originating_hud_id=hud_id,
            originating_hud_title=hud_title,
            research_session_id=session_id,
            source_id=source_id,
        )

    def _on_source_clicked(self, url: str, title: str, hud_id: str) -> None:
        hud = next((h for h in self._huds.values() if h.hud_id == hud_id), None)
        self._on_source_link_clicked(
            {
                "source_url": url,
                "source_title": title,
                "originating_hud_id": hud_id,
                "originating_hud_title": getattr(hud, "_title", "") if hud is not None else "",
                "research_session_id": getattr(hud, "research_session_id", "default") if hud is not None else "default",
                "source_id": "",
            }
        )

    def _toggle_visuals(self) -> None:
        if self.visual_engine is None:
            return
        cur = self.visual_engine.settings
        self.visual_engine.apply_settings(cur.model_copy(update={"enabled": not cur.enabled}))

    def _cleanup_closed(self, hud_id: str) -> None:
        removed_hud = None
        for k, v in list(self._huds.items()):
            if v.hud_id == hud_id:
                removed_hud = self._huds.pop(k, None)
        owner = getattr(self._source_opener, "__self__", None)
        bim = getattr(owner, "browser_instance_manager", None)
        if bim is not None:
            bim.on_hud_destroyed(
                hud_id,
                research_session_id=getattr(removed_hud, "research_session_id", None) if removed_hud else None,
            )

    def _place_hud(self, category: str, hud: BaseHoloHud) -> None:
        zone_map = {
            "command": "center",
            "intent": "top_left",
            "execution": "left",
            "context": "bottom_left",
            "neural_graph": "center",
            "terminal": "bottom_right",
            "research": "left",
            "analytics": "right",
            "technical": "center",
            "monitoring": "right",
            "agent_performance": "top_center",
            "image": "bottom_right",
            "agent_activity": "top_left",
            "navigation": "center",
        }
        zone = zone_map.get(category, "auto")
        geo = self.layout_engine.resolve_spatial_geometry(
            viz_type="information",
            zone=zone,  # type: ignore[arg-type]
            emphasis="primary" if category in {"command", "research", "technical"} else "secondary",
        )
        hud.setGeometry(geo.x or 80, geo.y or 80, max(360, geo.width), max(260, geo.height))

    def _on_switch_hud(self, hud_id: str, target_category: str) -> None:
        if target_category == "command" and self._tab_host is not None:
            if hasattr(self._tab_host, "focus_summary_tab"):
                self._tab_host.focus_summary_tab()
            return
        target = self.get_hud(target_category, create=True)
        if target is None:
            return
        target.request_id = self._last_request_id
        if self._last_bundle is not None:
            self._populate_hud_from_bundle(target_category, target, self._last_bundle, self._last_sources)
        if self.is_tabbed_category(target_category):
            self._attach_to_tab_host(target_category, target)
            if hasattr(self._tab_host, "focus_intel_hud_tab"):
                self._tab_host.focus_intel_hud_tab(target_category)
        else:
            target.animated_show()
            target.raise_()

    def _on_query_submitted(self, evt: BusEvent) -> None:
        if not self._enabled:
            return
        self._clear_floating_before_next_hud = True
        self._last_request_id = evt.request_id
        self._last_query = str(evt.payload.get("query") or "")
        self._last_session_id = str(evt.payload.get("session_id") or "default").strip() or "default"
        self._last_sources = []

    def _consume_clear_floating_huds(self) -> None:
        if not self._clear_floating_before_next_hud:
            return
        self._clear_floating_before_next_hud = False
        self.close_floating_huds()

    def _has_open_floating_huds(self) -> bool:
        return any(not self.is_tabbed_category(cat) for cat in self._huds)

    def _on_query_intent(self, evt: BusEvent) -> None:
        if not self._enabled:
            return
        cat = str(evt.payload.get("category") or "factual")
        mode = str(evt.payload.get("execution_mode") or "direct_answer")
        huds = list(evt.payload.get("recommended_huds") or ["command"])
        primary = huds[0] if huds else "command"

        if primary == "monitoring":
            self._consume_clear_floating_huds()
            hud = self.get_hud("monitoring", create=True)
            if isinstance(hud, MonitoringHud):
                hud.request_id = evt.request_id
                hud.set_research_session_id(getattr(self, "_last_session_id", "default"))
                hud.animated_show()
            return

        # Keep existing floating HUDs untouched while the agent is still thinking.
        if self._clear_floating_before_next_hud and self._has_open_floating_huds():
            if self._tab_host is not None and hasattr(self._tab_host, "prepare_summary") and not getattr(self._tab_host, "_acc_text", ""):
                self._tab_host.prepare_summary(self._last_query)
            return

        if primary == "research":
            hud = self.get_hud("research", create=True)
            if isinstance(hud, ResearchHud):
                hud.request_id = evt.request_id
                hud.set_research_session_id(getattr(self, "_last_session_id", "default"))
                hud.set_topic(self._last_query, mode=mode)
                hud.animated_show()
        elif self._tab_host is None:
            hud = self.get_hud("command", create=True)
            if isinstance(hud, CommandHud):
                hud.request_id = evt.request_id
                hud.set_research_session_id(getattr(self, "_last_session_id", "default"))
                hud.set_query_context(self._last_query, cat, mode)
                hud.animated_show()
        else:
            if hasattr(self._tab_host, "prepare_summary") and not getattr(self._tab_host, "_acc_text", ""):
                self._tab_host.prepare_summary(self._last_query)

    def _on_agent_tool(self, evt: BusEvent) -> None:
        if not self._enabled:
            return
        hud = self.get_hud("agent_activity", create=True)
        if isinstance(hud, AgentActivityHud):
            hud.request_id = evt.request_id
            hud.set_active_task("Agent", self._last_query)
            hud.add_tool_event(evt.payload)
            if not hud.isVisible():
                hud.animated_show()

    def _on_partial_text(self, evt: BusEvent) -> None:
        if not self._enabled:
            return
        text = str(evt.payload.get("text") or "")
        if self._tab_host is not None:
            if text and hasattr(self._tab_host, "append_stream_text") and not getattr(self._tab_host, "_acc_text", ""):
                self._tab_host.append_stream_text(text)
        else:
            cmd = self._huds.get("command")
            if isinstance(cmd, CommandHud) and cmd.isVisible():
                cmd.set_streaming_text(text, is_final=False)
        res = self._huds.get("research")
        if isinstance(res, ResearchHud) and res.isVisible():
            res.set_findings(text, is_final=False)

    def _on_sources(self, evt: BusEvent) -> None:
        if not self._enabled:
            return
        sources = list(evt.payload.get("sources") or [])
        self._last_sources = sources
        if not sources:
            return
        self._consume_clear_floating_huds()
        res = self.get_hud("research", create=True)
        if isinstance(res, ResearchHud):
            res.request_id = evt.request_id
            res.set_sources(sources)
            if not res.isVisible():
                res.animated_show()

    def _on_final(self, evt: BusEvent) -> None:
        if not self._enabled:
            return
        bundle = evt.payload.get("bundle")
        sources = list(evt.payload.get("sources") or self._last_sources)
        if isinstance(bundle, PresentationBundle):
            self._last_bundle = bundle
            routing = evt.payload.get("routing")
            targets = routing.all_huds() if hasattr(routing, "all_huds") else ["command"]
            will_show_floating = any(
                cat not in {"voice", "image"} and not (cat == "command" and self._tab_host is not None)
                for cat in targets
            )
            if will_show_floating:
                self._consume_clear_floating_huds()
            for cat in targets:
                if cat in {"voice", "image"}:
                    continue
                if cat == "command" and self._tab_host is not None:
                    if bundle.summary_text and hasattr(self._tab_host, "set_summary"):
                        if not getattr(self._tab_host, "_acc_text", ""):
                            self._tab_host.set_summary(
                                bundle.summary_text,
                                title=f"AGENT SUMMARY // {bundle.title[:44]}",
                                show_drawer=False,
                            )
                    continue
                hud = self.get_hud(cat, create=True)
                if hud is not None:
                    hud.request_id = evt.request_id
                    self._populate_hud_from_bundle(cat, hud, bundle, sources)
                    if not hud.isVisible():
                        hud.animated_show()

    def _populate_hud_from_bundle(
        self,
        category: str,
        hud: BaseHoloHud,
        bundle: PresentationBundle,
        sources: list[dict[str, Any]],
    ) -> None:
        effective_sources = list(sources or bundle.sources or [])
        if isinstance(hud, CommandHud):
            hud.set_title(bundle.title)
            hud.set_streaming_text(bundle.summary_text, is_final=True)
            hud.set_sources(effective_sources)
        elif isinstance(hud, ResearchHud):
            hud.set_title(bundle.title)
            if effective_sources:
                hud.set_sources(effective_sources)
            findings = []
            for b in bundle.blocks:
                if b.block_type == "text" and b.data.get("findings"):
                    findings.extend(b.data["findings"])
            hud.set_findings(bundle.summary_text, findings=findings, is_final=True)
        elif isinstance(hud, AnalyticsHud):
            hud.set_title(bundle.title)
            hud.set_sources(effective_sources)
            for b in bundle.blocks:
                if b.block_type == "kpi":
                    hud.set_kpis(b.data.get("items") or [])
                elif b.block_type == "chart":
                    hud.set_chart(
                        chart_type=str(b.data.get("chart_type") or "bar"),
                        series=b.data.get("series") or [],
                        title=b.title,
                    )
                elif b.block_type == "comparison":
                    hud.set_comparison_table(
                        b.data.get("entities") or [],
                        b.data.get("criteria") or [],
                        b.data.get("values") or {},
                    )
        elif isinstance(hud, TechnicalHud):
            hud.set_title(bundle.title)
            hud.set_sources(effective_sources)
            for b in bundle.blocks:
                if b.block_type == "code":
                    hud.set_code(b.data.get("files") or [])
                elif b.block_type == "diagram":
                    hud.set_architecture(
                        nodes=b.data.get("nodes"),
                        edges=b.data.get("edges"),
                        mermaid_code=str(b.data.get("mermaid_code") or ""),
                        title=b.title,
                    )
                elif b.block_type == "diff":
                    hud.set_diff(str(b.data.get("diff") or ""))
        elif isinstance(hud, NavigationHud):
            hud.set_title(bundle.title)
            hud.set_navigation_data(
                destination=self._last_query,
                summary_markdown=bundle.summary_text,
                sources=effective_sources,
            )
        elif isinstance(hud, MonitoringHud):
            hud.refresh_metrics(include_gpu=True)

    def _on_error(self, evt: BusEvent) -> None:
        err = str(evt.payload.get("error") or "Error")
        if self._tab_host is not None and hasattr(self._tab_host, "show_error"):
            self._tab_host.show_error(err)
            return
        cmd = self._huds.get("command")
        if isinstance(cmd, CommandHud):
            cmd.set_status("ERROR", "#FF5263")
            cmd.set_streaming_text(f"**Error:** {err}", is_final=True)

    def _on_cancelled(self, evt: BusEvent) -> None:
        for hud in self._huds.values():
            if hud.request_id == evt.request_id:
                hud.set_status("CANCELLED", "#FFB547")

    # --- Real-Time AgentIntelligenceEngine Event Handlers ---

    def _on_intel_task_updated(self, task_id: str, task: dict[str, Any]) -> None:
        if not self._enabled or not task:
            return
        self._last_request_id = task_id
        intent_dict = task.get("intent") or {}
        req_text = str(task.get("user_request") or intent_dict.get("user_request") or self._last_query or "")
        cat = str(intent_dict.get("category") or "research")
        mode = str(intent_dict.get("execution_mode") or "parallel_search_and_llm")
        huds_hint = list(intent_dict.get("recommended_huds") or ["research"])

        try:
            ic = IntentClassification(
                category=cat if cat in {
                    "greeting", "factual", "research", "comparison", "analytics",
                    "technical", "system_monitoring", "visual", "navigation", "agent_task", "command"
                } else "research",  # type: ignore[arg-type]
                execution_mode=mode if mode in {
                    "direct_answer", "web_research", "parallel_search_and_llm",
                    "technical_analysis", "system_telemetry", "navigation_search", "mcp_delegate"
                } else "parallel_search_and_llm",  # type: ignore[arg-type]
                recommended_huds=[h for h in huds_hint if h in {
                    "command", "research", "analytics", "technical", "monitoring",
                    "image", "agent_activity", "navigation", "voice"
                }] or ["command"],  # type: ignore[arg-type]
                compact_only=(cat == "greeting"),
            )
        except Exception:
            ic = self._intent_router.classify(req_text)

        pref_eval = self.preference_engine.evaluate(
            user_request=req_text,
            intent=ic,
            preferences=self.info_preferences,
            has_sources=bool(task.get("sources") or task.get("context_items")),
            has_tools=bool(task.get("tool_calls")),
            has_findings=bool(task.get("findings")),
            has_errors=bool(task.get("errors")),
        )
        allowed = set(pref_eval.selected_intel_huds)

        # Update any already-open HUDs incrementally, and open only preference-approved HUDs
        if intent_dict and ("intent" in allowed or "intent" in self._huds):
            ihud = self.get_hud("intent", create=("intent" in allowed))
            if isinstance(ihud, AgentIntentHud):
                ihud.update_intent(intent_dict, task_status=str(task.get("status") or "running"))
                if "intent" in allowed:
                    self._present_hud("intent", ihud)

        if (task.get("plan_steps") or task.get("tool_calls")) and ("execution" in allowed or "execution" in self._huds):
            ehud = self.get_hud("execution", create=("execution" in allowed))
            if isinstance(ehud, ExecutionPlanHud):
                ehud.update_from_task(task)
                if "execution" in allowed and not ehud.isVisible():
                    ehud.animated_show()

        ctx_items = list(task.get("context_items") or [])
        if ctx_items and ("context" in allowed or "context" in self._huds):
            chud = self.get_hud("context", create=("context" in allowed))
            if isinstance(chud, ContextExplorerHud):
                chud.set_context_items(ctx_items, task_id=task_id)
                if "context" in allowed:
                    self._present_hud("context", chud)

        findings = list(task.get("findings") or [])
        if (findings or task.get("final_summary")) and ("research" in allowed or "research" in self._huds):
            if "research" in allowed and bool(findings):
                self._consume_clear_floating_huds()
            rhud = self.get_hud("research", create=("research" in allowed and bool(findings)))
            if isinstance(rhud, ResearchHud):
                rhud.request_id = task_id
                if task.get("sources"):
                    rhud.set_sources(task["sources"])
                rhud.set_findings(
                    str(task.get("final_summary") or req_text),
                    findings=findings,
                    is_final=(task.get("status") == "completed"),
                )
                if "research" in allowed and not rhud.isVisible():
                    rhud.animated_show()

        if "agent_performance" in allowed or "agent_performance" in self._huds:
            phud = self.get_hud("agent_performance", create=("agent_performance" in allowed))
            if isinstance(phud, AgentPerformanceHud):
                phud.update_from_task(task, include_gpu=False)
                if "agent_performance" in allowed:
                    self._present_hud("agent_performance", phud)

    def _on_intel_terminal_entry(self, task_id: str, entry: dict[str, Any]) -> None:
        if not self._enabled:
            return
        thud = self._huds.get("terminal")
        if thud is None and self.info_preferences.auto_open_huds and self.info_preferences.show_terminal_logs:
            thud = self.get_hud("terminal", create=True)
            if thud is not None:
                self._present_hud("terminal", thud)
        if isinstance(thud, LiveAgentTerminalHud):
            thud.request_id = task_id
            thud.append_entry(entry)

    def _on_intel_terminal_batch(self, task_id: str, entries: list[dict[str, Any]]) -> None:
        if not self._enabled or not entries:
            return
        thud = self._huds.get("terminal")
        if thud is None and self.info_preferences.auto_open_huds and self.info_preferences.show_terminal_logs:
            thud = self.get_hud("terminal", create=True)
            if thud is not None:
                self._present_hud("terminal", thud)
        if isinstance(thud, LiveAgentTerminalHud):
            thud.request_id = task_id
            thud.append_entries(entries)

    def _on_intel_graph_updated(self, task_id: str, graph: dict[str, Any]) -> None:
        if not self._enabled:
            return
        ghud = self._huds.get("neural_graph")
        if ghud is None and self.info_preferences.auto_open_huds and self.info_preferences.presentation_mode == "developer":
            ghud = self.get_hud("neural_graph", create=True)
            if ghud is not None:
                self._present_hud("neural_graph", ghud)
        if isinstance(ghud, AgentNeuralGraphHud):
            ghud.update_graph(graph)

    def close_floating_huds(self) -> list[str]:
        """Close all floating (non-tabbed) native HUDs while preserving embedded tab widgets."""
        self._clear_floating_before_next_hud = False
        closed: list[str] = []
        for cat, hud in list(self._huds.items()):
            if self.is_tabbed_category(cat):
                continue
            self._huds.pop(cat, None)
            closed.append(cat)
            try:
                hud.close()
            except RuntimeError:
                pass
        return closed

    def close_all(self) -> None:
        for hud in list(self._huds.values()):
            try:
                hud.close()
            except RuntimeError:
                pass
        self._huds.clear()

    def shutdown(self) -> None:
        for unsub in self._unsubs:
            try:
                unsub()
            except Exception:
                pass
        self._unsubs.clear()
        self.close_all()
