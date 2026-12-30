"""Registry mapping all 33 visualization types and HUD categories to descriptors and zones."""

from __future__ import annotations

from dataclasses import dataclass

from octopus.core.models import ALL_VIZ_TYPES


@dataclass(frozen=True)
class HudDescriptor:
    category: str
    title: str
    preferred_zone: str
    supports_streaming: bool = True
    fallback_viz_type: str = "information"


@dataclass(frozen=True)
class VizTypeDescriptor:
    viz_type: str
    category: str
    title: str
    preferred_zone: str
    native_hud: str | None = None
    supports_hover_expansion: bool = True
    supports_density_states: bool = True
    accent_color: str = "#00E5FF"


class VisualizationRegistry:
    """Central registry of supported information types, 33 VizTypes, and HUD categories."""

    _HUD_SPECS: dict[str, HudDescriptor] = {
        "command": HudDescriptor("command", "J.A.R.V.I.S. Command HUD", "center", True, "information"),
        "research": HudDescriptor("research", "Intelligence Research HUD", "left", True, "research"),
        "analytics": HudDescriptor("analytics", "Analytics & Telemetry HUD", "right", True, "chart"),
        "technical": HudDescriptor("technical", "Engineering & Code HUD", "center", True, "code"),
        "monitoring": HudDescriptor("monitoring", "System Telemetry HUD", "top_right", True, "dashboard"),
        "image": HudDescriptor("image", "Visual Recon HUD", "bottom_right", True, "image_gallery"),
        "agent_activity": HudDescriptor("agent_activity", "Agent Execution HUD", "top_left", True, "agent_activity"),
        "navigation": HudDescriptor("navigation", "Spatial Navigation HUD", "center", True, "geospatial_map"),
        "voice": HudDescriptor("voice", "Voice Intelligence HUD", "bottom_right", True, "circular_scanner"),
        "intent": HudDescriptor("intent", "Agent Intent HUD", "top_left", True, "agent_intent"),
        "execution": HudDescriptor("execution", "Execution Plan HUD", "left", True, "execution_plan"),
        "context": HudDescriptor("context", "Context Explorer HUD", "bottom_left", True, "context_explorer"),
        "neural_graph": HudDescriptor("neural_graph", "Agent Neural Graph HUD", "center", True, "agent_neural_graph"),
        "terminal": HudDescriptor("terminal", "Live Execution Terminal HUD", "bottom_right", True, "terminal"),
        "agent_performance": HudDescriptor("agent_performance", "Agent Performance HUD", "top_center", True, "agent_performance"),
    }

    _VIZ_SPECS: dict[str, VizTypeDescriptor] = {
        # Existing 13
        "information": VizTypeDescriptor("information", "command", "Information Dossier", "left", "command", True, True, "#00E5FF"),
        "circular_scanner": VizTypeDescriptor("circular_scanner", "voice", "Circular Scanner", "center", None, False, True, "#00FFD1"),
        "dashboard": VizTypeDescriptor("dashboard", "monitoring", "Telemetry Dashboard", "center", "monitoring", True, True, "#FF9D35"),
        "chart": VizTypeDescriptor("chart", "analytics", "Interactive Chart", "bottom_right", "analytics", True, True, "#FF9D35"),
        "comparison": VizTypeDescriptor("comparison", "analytics", "Comparison Matrix", "left", "analytics", True, True, "#00E5FF"),
        "diagram": VizTypeDescriptor("diagram", "technical", "Mermaid Diagram", "bottom_left", "technical", True, True, "#00FFD1"),
        "knowledge_graph": VizTypeDescriptor("knowledge_graph", "research", "Knowledge Graph", "right", None, True, True, "#7C8CFF"),
        "timeline": VizTypeDescriptor("timeline", "research", "Interactive Timeline", "bottom", None, True, True, "#00FFD1"),
        "research": VizTypeDescriptor("research", "research", "Research Intelligence", "top_left", "research", True, True, "#00FFD1"),
        "code": VizTypeDescriptor("code", "technical", "Code Inspector", "center", "technical", True, True, "#00FF91"),
        "image_gallery": VizTypeDescriptor("image_gallery", "image", "Image Gallery", "bottom_right", "image", True, True, "#00FFD1"),
        "webpage": VizTypeDescriptor("webpage", "navigation", "Live Webpage", "center", None, False, False, "#00E5FF"),
        "custom_hud": VizTypeDescriptor("custom_hud", "command", "Custom Holographic HUD", "center", None, True, True, "#00E5FF"),
        # A. Agent Intelligence (7)
        "agent_intent": VizTypeDescriptor("agent_intent", "intent", "Agent Intent HUD", "top_left", "intent", True, True, "#00E5FF"),
        "execution_plan": VizTypeDescriptor("execution_plan", "execution", "Execution Plan HUD", "left", "execution", True, True, "#00FFD1"),
        "agent_activity": VizTypeDescriptor("agent_activity", "agent_activity", "Live Agent Activity", "top_left", "agent_activity", True, True, "#00E5FF"),
        "context_explorer": VizTypeDescriptor("context_explorer", "context", "Context Explorer", "bottom_left", "context", True, True, "#7C8CFF"),
        "agent_neural_graph": VizTypeDescriptor("agent_neural_graph", "neural_graph", "Agent Neural Graph", "center", "neural_graph", True, True, "#7C8CFF"),
        "terminal": VizTypeDescriptor("terminal", "terminal", "Live Execution Terminal", "bottom_right", "terminal", True, True, "#00FF91"),
        "agent_performance": VizTypeDescriptor("agent_performance", "agent_performance", "Agent Performance Metrics", "top_center", "agent_performance", True, True, "#FF9D35"),
        # B. Developer & Software Engineering (7)
        "api_explorer": VizTypeDescriptor("api_explorer", "technical", "API Explorer", "right", None, True, True, "#00E5FF"),
        "database_explorer": VizTypeDescriptor("database_explorer", "technical", "Database Explorer", "left", None, True, True, "#00FFD1"),
        "file_explorer": VizTypeDescriptor("file_explorer", "technical", "File Explorer", "left", None, True, True, "#00FF91"),
        "code_diff": VizTypeDescriptor("code_diff", "technical", "Side-by-Side Code Diff", "center", "technical", True, True, "#00FF91"),
        "debugger": VizTypeDescriptor("debugger", "technical", "Debugger & Stack Trace", "center", "technical", True, True, "#FF5263"),
        "architecture_map": VizTypeDescriptor("architecture_map", "technical", "Architecture Map", "center", "technical", True, True, "#7C8CFF"),
        "network_monitor": VizTypeDescriptor("network_monitor", "monitoring", "Network Monitor", "top_right", None, True, True, "#FF9D35"),
        # C. Data & Information (6)
        "data_table": VizTypeDescriptor("data_table", "analytics", "Interactive Data Table", "center", None, True, True, "#00E5FF"),
        "geospatial_map": VizTypeDescriptor("geospatial_map", "navigation", "Geospatial Map", "center", "navigation", True, True, "#00FFD1"),
        "workflow_simulator": VizTypeDescriptor("workflow_simulator", "technical", "Workflow Simulator", "center", None, True, True, "#7C8CFF"),
        "document_viewer": VizTypeDescriptor("document_viewer", "research", "Document Viewer", "left", None, True, True, "#00E5FF"),
        "media_inspector": VizTypeDescriptor("media_inspector", "image", "Media Inspector", "bottom_right", "image", True, True, "#00FFD1"),
        "decision_matrix": VizTypeDescriptor("decision_matrix", "analytics", "Weighted Decision Matrix", "right", "analytics", True, True, "#FF9D35"),
    }

    _DATA_TO_HUD: dict[str, str] = {
        "text": "command",
        "code": "technical",
        "diff": "technical",
        "code_diff": "technical",
        "diagram": "technical",
        "flow": "technical",
        "architecture": "technical",
        "architecture_map": "technical",
        "error": "technical",
        "debugger": "technical",
        "api_explorer": "technical",
        "database_explorer": "technical",
        "file_explorer": "technical",
        "workflow_simulator": "technical",
        "kpi": "analytics",
        "comparison": "analytics",
        "chart": "analytics",
        "data_table": "analytics",
        "decision_matrix": "analytics",
        "sources": "research",
        "timeline": "research",
        "document_viewer": "research",
        "image_gallery": "image",
        "media_inspector": "image",
        "navigation": "navigation",
        "map": "navigation",
        "geospatial_map": "navigation",
        "activity": "agent_activity",
        "agent_activity": "agent_activity",
        "agent_intent": "intent",
        "execution_plan": "execution",
        "context_explorer": "context",
        "agent_neural_graph": "neural_graph",
        "terminal": "terminal",
        "agent_performance": "agent_performance",
        "system_metrics": "monitoring",
        "network_monitor": "monitoring",
    }

    def descriptor(self, hud_category: str) -> HudDescriptor:
        return self._HUD_SPECS.get(hud_category, self._HUD_SPECS["command"])

    def viz_descriptor(self, viz_type: str) -> VizTypeDescriptor:
        return self._VIZ_SPECS.get(viz_type, self._VIZ_SPECS["information"])

    def hud_for_data_type(self, data_type: str) -> str:
        return self._DATA_TO_HUD.get(data_type.lower(), "command")

    def list_hud_categories(self) -> list[str]:
        return list(self._HUD_SPECS.keys())

    def list_viz_types(self) -> list[str]:
        return [vt for vt in ALL_VIZ_TYPES if vt in self._VIZ_SPECS]
