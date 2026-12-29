"""D. Technical HUD — code panels, architecture diagrams, file diffs, and diagnostics."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtWidgets import QLabel, QTabWidget, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.components.architecture_view import ArchitectureViewWidget
from octopus.components.code_panel import CodePanelWidget
from octopus.components.diff_panel import DiffPanelWidget
from octopus.hud.base_hud import BaseHoloHud


class TechnicalHud(BaseHoloHud):
    """Specialized HUD for programming, architecture, code analysis, diffs, and debugging."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-technical",
        title: str = "TECHNICAL & ARCHITECTURE",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="technical",
            title=title,
            accent_color="#00FF91",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(660, 520)

        self._tabs = QTabWidget(self._body_host)
        self._tabs.setStyleSheet(
            "QTabWidget::pane { border: 1px solid #13475E; background: #05131F; border-radius: 6px; }"
            "QTabBar::tab { background: #071622; color: #83BFCB; padding: 5px 12px; border: 1px solid #13475E; margin-right: 3px; }"
            "QTabBar::tab:selected { color: #00FFD1; border-color: #00E5FF; background: #0B1E2E; }"
        )

        self._code_panel = CodePanelWidget(self._tabs)
        self._arch_view = ArchitectureViewWidget(self._tabs)
        self._diff_panel = DiffPanelWidget(self._tabs)
        self._diag_label = QLabel("No diagnostic errors recorded.", self._tabs)
        self._diag_label.setWordWrap(True)
        self._diag_label.setStyleSheet(
            "color: #DFFCF8; padding: 12px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px;"
        )

        self._tabs.addTab(self._code_panel, "CODE")
        self._tabs.addTab(self._arch_view, "ARCHITECTURE")
        self._tabs.addTab(self._diff_panel, "DIFF / APPROVAL")
        self._tabs.addTab(self._diag_label, "DIAGNOSTICS")
        self._body_layout.addWidget(self._tabs, 1)

    def set_code(self, files: list[dict[str, Any]]) -> None:
        self._code_panel.set_files(files)
        if files:
            self.set_copy_text(str(files[0].get("code") or ""))
            self._tabs.setCurrentWidget(self._code_panel)
        self.set_status("READY", "#00FF91")

    def set_architecture(
        self,
        *,
        nodes: list[dict[str, Any]] | None = None,
        edges: list[dict[str, Any]] | None = None,
        mermaid_code: str = "",
        title: str = "ARCHITECTURE",
    ) -> None:
        self._arch_view.set_graph(nodes=nodes, edges=edges, mermaid_code=mermaid_code, title=title)
        self._tabs.setCurrentWidget(self._arch_view)
        self.set_status("MAPPED", "#00FFD1")

    def set_diff(self, diff_text: str, *, require_approval: bool = False, action_id: str = "") -> None:
        self._diff_panel.set_diff(diff_text, require_approval=require_approval, action_id=action_id)
        self._tabs.setCurrentWidget(self._diff_panel)

    def set_diagnostic(self, message: str, *, traceback_text: str = "") -> None:
        full = message if not traceback_text else f"{message}\n\n{traceback_text}"
        self._diag_label.setText(full)
        self._diag_label.setStyleSheet(
            "color: #FF5263; padding: 12px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px;"
        )
        self._tabs.setCurrentWidget(self._diag_label)
        self.set_status("ERROR", "#FF5263")
