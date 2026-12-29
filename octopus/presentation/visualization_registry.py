"""Registry mapping data types and HUD categories to native HUD classes and WebEngine fallbacks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class HudDescriptor:
    category: str
    title: str
    preferred_zone: str
    supports_streaming: bool = True
    fallback_viz_type: str = "information"


class VisualizationRegistry:
    """Central registry of supported information types and specialized HUD categories."""

    _HUD_SPECS: dict[str, HudDescriptor] = {
        "command": HudDescriptor("command", "J.A.R.V.I.S. Command HUD", "center", True, "information"),
        "research": HudDescriptor("research", "Intelligence Research HUD", "left", True, "research"),
        "analytics": HudDescriptor("analytics", "Analytics & Telemetry HUD", "right", True, "chart"),
        "technical": HudDescriptor("technical", "Engineering & Code HUD", "center", True, "code"),
        "monitoring": HudDescriptor("monitoring", "System Telemetry HUD", "top_right", True, "dashboard"),
        "image": HudDescriptor("image", "Visual Recon HUD", "bottom_right", True, "image_gallery"),
        "agent_activity": HudDescriptor("agent_activity", "Agent Execution HUD", "top_left", True, "timeline"),
        "navigation": HudDescriptor("navigation", "Spatial Navigation HUD", "center", True, "information"),
        "voice": HudDescriptor("voice", "Voice Intelligence HUD", "bottom_right", True, "circular_scanner"),
    }

    _DATA_TO_HUD: dict[str, str] = {
        "text": "command",
        "code": "technical",
        "diff": "technical",
        "diagram": "technical",
        "flow": "technical",
        "architecture": "technical",
        "error": "technical",
        "kpi": "analytics",
        "comparison": "analytics",
        "chart": "analytics",
        "sources": "research",
        "timeline": "research",
        "image_gallery": "image",
        "navigation": "navigation",
        "map": "navigation",
        "activity": "agent_activity",
        "system_metrics": "monitoring",
    }

    def descriptor(self, hud_category: str) -> HudDescriptor:
        return self._HUD_SPECS.get(hud_category, self._HUD_SPECS["command"])

    def hud_for_data_type(self, data_type: str) -> str:
        return self._DATA_TO_HUD.get(data_type.lower(), "command")

    def list_hud_categories(self) -> list[str]:
        return list(self._HUD_SPECS.keys())
