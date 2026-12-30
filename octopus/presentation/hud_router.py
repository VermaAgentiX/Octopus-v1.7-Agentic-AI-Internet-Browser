"""Intelligent HUDPresentationRouter selecting the optimal specialized HUD(s) per context."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from octopus.core.intent_router import HudCategory, IntentClassification
from octopus.core.models import InformationPreferences
from octopus.presentation.information_engine import PresentationBundle
from octopus.presentation.preference_engine import InformationPreferenceEngine
from octopus.presentation.visualization_registry import VisualizationRegistry


@dataclass
class RoutingDecision:
    """Result of HUDPresentationRouter choosing one or more HUDs for a response."""

    primary_hud: HudCategory
    secondary_huds: list[HudCategory] = field(default_factory=list)
    intel_huds: list[str] = field(default_factory=list)
    compact_text_only: bool = False
    rationale: str = ""

    def all_huds(self) -> list[HudCategory]:
        ordered: list[HudCategory] = [self.primary_hud]
        for h in self.secondary_huds:
            if h not in ordered:
                ordered.append(h)
        return ordered


class HUDPresentationRouter:
    """Routes requests, data bundles, sources, and visuals to the best specialized HUD(s)."""

    def __init__(
        self,
        registry: VisualizationRegistry | None = None,
        preference_engine: InformationPreferenceEngine | None = None,
    ) -> None:
        self.registry = registry or VisualizationRegistry()
        self.preference_engine = preference_engine or InformationPreferenceEngine()

    def route(
        self,
        *,
        user_request: str,
        intent: IntentClassification,
        bundle: PresentationBundle | None = None,
        preferences: InformationPreferences | None = None,
        has_sources: bool = False,
        has_images: bool = False,
        has_tool_activity: bool = False,
        has_findings: bool = False,
        has_errors: bool = False,
    ) -> RoutingDecision:
        """Select optimal primary, secondary, and agent-intelligence HUDs without crowding."""
        prefs = preferences or InformationPreferences()
        pref_eval = self.preference_engine.evaluate(
            user_request=user_request,
            intent=intent,
            preferences=prefs,
            has_sources=has_sources,
            has_tools=has_tool_activity,
            has_findings=has_findings,
            has_errors=has_errors,
        )

        if intent.compact_only and not intent.needs_knowledge_briefing and not (has_sources or has_images) and (
            bundle is None or len(bundle.blocks) <= 1
        ):
            return RoutingDecision(
                primary_hud="command",
                secondary_huds=[],
                intel_huds=[],
                compact_text_only=True,
                rationale="Concise query answered cleanly via compact Command HUD.",
            )

        selected: list[HudCategory] = list(intent.recommended_huds or ["command"])

        # Enrich HUD selection based on verified runtime artifacts
        if bundle is not None:
            block_types = {b.block_type for b in bundle.blocks}
            if block_types & {"chart", "kpi", "comparison", "data_table", "decision_matrix"} and "analytics" not in selected:
                selected.append("analytics")
            if block_types & {
                "code",
                "diff",
                "code_diff",
                "diagram",
                "error",
                "debugger",
                "api_explorer",
                "database_explorer",
                "file_explorer",
                "architecture_map",
                "workflow_simulator",
            } and "technical" not in selected:
                selected.append("technical")
            if block_types & {"network_monitor"} and "monitoring" not in selected:
                selected.append("monitoring")
            if block_types & {"navigation", "geospatial_map"} and "navigation" not in selected:
                selected.insert(0, "navigation")
            if block_types & {"document_viewer"} and "research" not in selected:
                selected.append("research")
            if block_types & {"media_inspector"} and "image" not in selected:
                selected.append("image")

        if (
            has_sources
            and "research" not in selected
            and intent.category not in {"technical", "system_monitoring"}
        ):
            selected.insert(0, "research")

        if has_images and "image" not in selected:
            selected.append("image")

        if has_tool_activity and prefs.show_tool_activity and "agent_activity" not in selected:
            selected.append("agent_activity")

        # Keep layout focused: primary + at most 2 complementary result HUDs
        deduped: list[HudCategory] = []
        for h in selected:
            if h not in deduped:
                deduped.append(h)

        primary = deduped[0] if deduped else "command"
        secondary = deduped[1:3]
        return RoutingDecision(
            primary_hud=primary,
            secondary_huds=secondary,
            intel_huds=pref_eval.selected_intel_huds,
            compact_text_only=False,
            rationale=f"Routed intent='{intent.category}' ({intent.execution_mode}) to {deduped[:3]} | {pref_eval.rationale}",
        )
