"""G. Agent Activity HUD — observable task, tool execution timeline, and workspace state."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from PySide6.QtWidgets import QLabel, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.components.activity_timeline import ActivityTimelineWidget
from octopus.config import ROOT_DIR
from octopus.hud.base_hud import BaseHoloHud


class AgentActivityHud(BaseHoloHud):
    """Displays observable agent execution activity (never private reasoning)."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-activity",
        title: str = "AGENT ACTIVITY MONITOR",
        workspace_root: Path = ROOT_DIR,
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="agent_activity",
            title=title,
            accent_color="#7C8CFF",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(520, 440)
        self._events: list[dict[str, Any]] = []

        self._lbl_agent = QLabel(
            f"AGENT: STANDBY  ·  WORKSPACE: {workspace_root}",
            self._body_host,
        )
        self._lbl_agent.setWordWrap(True)
        self._lbl_agent.setStyleSheet(
            "color: #00E5FF; background: rgba(7, 22, 34, 210); border: 1px solid #13475E; "
            "border-radius: 5px; padding: 6px 10px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px;"
        )
        self._body_layout.addWidget(self._lbl_agent)

        self._timeline = ActivityTimelineWidget(self._body_host)
        self._body_layout.addWidget(self._timeline, 1)

    def set_active_task(self, agent_name: str, task_text: str, *, workspace_path: str = "") -> None:
        ws = workspace_path or str(ROOT_DIR)
        self._lbl_agent.setText(f"AGENT: {agent_name.upper()}  ·  TASK: {task_text[:80]}\nWORKSPACE: {ws}")
        self.set_status("RUNNING", "#FF9D35")

    def add_tool_event(self, event: dict[str, Any]) -> None:
        self._events.append(dict(event))
        self._timeline.add_event(
            title=str(event.get("tool") or event.get("action") or "Operation"),
            status=str(event.get("status") or "running"),
            timestamp=str(event.get("timestamp") or ""),
            detail=str(event.get("detail") or ""),
        )
        self.set_copy_text("\n".join(str(e) for e in self._events))

    def clear_events(self) -> None:
        self._events.clear()
        self._timeline.clear()
