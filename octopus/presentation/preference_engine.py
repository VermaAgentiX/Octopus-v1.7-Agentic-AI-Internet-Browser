"""InformationPreferenceEngine selecting essential vs. relevant vs. optional intelligence per request."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from octopus.core.intent_router import IntentClassification
from octopus.core.models import InformationPreferences

PolicyLevel = Literal["ESSENTIAL", "RELEVANT", "OPTIONAL"]

_REQ_TERMINAL_RE = re.compile(r"\b(logs?|terminal|trace|events?|stream)\b", re.IGNORECASE)
_REQ_CONTEXT_RE = re.compile(r"\b(context|files?\s+used|sources?\s+used|what\s+context)\b", re.IGNORECASE)
_REQ_GRAPH_RE = re.compile(r"\b(graph|topology|neural\s+graph|workflow\s+graph)\b", re.IGNORECASE)
_REQ_PLAN_RE = re.compile(r"\b(plan|steps|execution|progress)\b", re.IGNORECASE)
_REQ_PERF_RE = re.compile(r"\b(latency|tokens?|performance|benchmark|cpu|ram|gpu)\b", re.IGNORECASE)


@dataclass
class PreferenceEvaluation:
    """Result of InformationPreferenceEngine deciding what to display immediately vs. on demand."""

    presentation_mode: str
    policy: dict[str, PolicyLevel] = field(default_factory=dict)
    selected_intel_huds: list[str] = field(default_factory=list)
    omitted_huds: list[str] = field(default_factory=list)
    rationale: str = ""

    def level_for(self, key: str) -> PolicyLevel:
        return self.policy.get(key, "OPTIONAL")


class InformationPreferenceEngine:
    """Filters and prioritizes agent intelligence according to user intent and InformationPreferences."""

    def evaluate(
        self,
        *,
        user_request: str,
        intent: IntentClassification,
        preferences: InformationPreferences,
        has_sources: bool = False,
        has_tools: bool = False,
        has_findings: bool = False,
        has_errors: bool = False,
    ) -> PreferenceEvaluation:
        q = user_request or ""
        cat = intent.category
        mode = preferences.presentation_mode

        policy: dict[str, PolicyLevel] = {
            "final_result": "ESSENTIAL",
            "intent": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "execution_plan": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "context": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "tool_activity": "RELEVANT" if (mode == "developer" or has_tools) else "OPTIONAL",
            "tool_inputs": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "tool_outputs": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "findings": "RELEVANT" if (has_findings or mode == "developer") else "OPTIONAL",
            "sources": "RELEVANT" if (has_sources or mode == "developer") else "OPTIONAL",
            "evidence_verification": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "execution_timeline": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "errors_and_recovery": "ESSENTIAL" if has_errors else ("RELEVANT" if mode == "developer" else "OPTIONAL"),
            "neural_graph": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "terminal_logs": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "performance_metrics": "RELEVANT" if mode == "developer" else "OPTIONAL",
            "research_dashboard": "OPTIONAL",
            "technical_diagram": "OPTIONAL",
            "code_panel": "OPTIONAL",
        }

        # Category-aware baseline relevance (Examples A–E)
        if cat == "greeting":
            pass
        elif cat == "system_monitoring":
            policy["performance_metrics"] = "ESSENTIAL"
            policy["findings"] = "RELEVANT"
        elif cat == "technical":
            policy["technical_diagram"] = "ESSENTIAL"
            policy["code_panel"] = "ESSENTIAL"
            policy["context"] = "RELEVANT"
            policy["tool_activity"] = "RELEVANT" if has_tools else "OPTIONAL"
            policy["research_dashboard"] = "OPTIONAL"  # Never auto-open large research dashboard for technical Qs
        elif cat in {"research", "comparison"}:
            policy["findings"] = "ESSENTIAL"
            policy["sources"] = "ESSENTIAL" if has_sources else "RELEVANT"
            policy["intent"] = "RELEVANT"
            policy["context"] = "RELEVANT"
            policy["research_dashboard"] = "ESSENTIAL"
            if getattr(intent, "needs_knowledge_briefing", False):
                policy["knowledge_graph"] = "ESSENTIAL"
                policy["technical_diagram"] = "ESSENTIAL"
                policy["neural_graph"] = "RELEVANT"
        elif cat == "agent_task":
            policy["intent"] = "ESSENTIAL"
            policy["execution_plan"] = "ESSENTIAL"
            policy["tool_activity"] = "ESSENTIAL"
            policy["context"] = "RELEVANT"
            policy["neural_graph"] = "RELEVANT"
        elif cat in {"factual", "visual", "navigation", "analytics"}:
            policy["intent"] = "RELEVANT"
            if has_sources:
                policy["sources"] = "RELEVANT"

        if has_errors:
            policy["tool_activity"] = "ESSENTIAL"
            policy["terminal_logs"] = "RELEVANT"

        # Explicit user request overrides always take top priority
        if _REQ_TERMINAL_RE.search(q):
            policy["terminal_logs"] = "ESSENTIAL"
        if _REQ_CONTEXT_RE.search(q):
            policy["context"] = "ESSENTIAL"
        if _REQ_GRAPH_RE.search(q):
            policy["neural_graph"] = "ESSENTIAL"
        if _REQ_PLAN_RE.search(q):
            policy["execution_plan"] = "ESSENTIAL"
        if _REQ_PERF_RE.search(q):
            policy["performance_metrics"] = "ESSENTIAL"

        # Apply user presentation mode & individual toggle preferences
        selected: list[str] = []
        omitted: list[str] = []

        if not preferences.auto_open_huds or cat == "greeting":
            return PreferenceEvaluation(
                presentation_mode=mode,
                policy=policy,
                selected_intel_huds=[],
                omitted_huds=["intent", "execution", "context", "neural_graph", "terminal", "agent_performance"],
                rationale="Compact/manual mode: no extra intelligence HUDs auto-opened.",
            )

        def _consider(pref_flag: bool, policy_key: str, hud_name: str) -> None:
            lvl = policy.get(policy_key, "OPTIONAL")
            if mode == "focus":
                # Focus mode shows ONLY ESSENTIAL items (unless explicitly requested)
                allow = pref_flag and lvl == "ESSENTIAL"
            elif mode == "developer":
                allow = pref_flag and lvl in {"ESSENTIAL", "RELEVANT", "OPTIONAL"}
            else:  # balanced
                allow = pref_flag and lvl in {"ESSENTIAL", "RELEVANT"}

            if allow:
                selected.append(hud_name)
            else:
                omitted.append(hud_name)

        _consider(preferences.show_intent, "intent", "intent")
        _consider(preferences.show_execution_plan or preferences.show_tool_activity, "execution_plan", "execution")
        _consider(preferences.show_context, "context", "context")
        _consider(preferences.show_findings, "findings", "research")
        _consider(preferences.show_terminal_logs, "terminal_logs", "terminal")
        _consider(preferences.show_performance_metrics, "performance_metrics", "agent_performance")

        if mode == "developer" or policy["neural_graph"] == "ESSENTIAL" or (
            mode == "balanced" and cat == "agent_task"
        ):
            selected.append("neural_graph")
        else:
            omitted.append("neural_graph")

        # Keep balanced/focus clean: cap auto-opened auxiliary intel HUDs
        max_huds = 2 if mode == "focus" else (4 if mode == "balanced" else 7)
        deduped: list[str] = []
        for h in selected:
            if h not in deduped:
                deduped.append(h)

        return PreferenceEvaluation(
            presentation_mode=mode,
            policy=policy,
            selected_intel_huds=deduped[:max_huds],
            omitted_huds=omitted + deduped[max_huds:],
            rationale=f"mode={mode}, category={cat}, selected={deduped[:max_huds]}",
        )
