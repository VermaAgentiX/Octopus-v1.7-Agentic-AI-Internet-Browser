"""HUD 1 — Agent Intent Intelligence HUD."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.hud.base_hud import BaseHoloHud


class AgentIntentHud(BaseHoloHud):
    """Displays what the AI agent understood from the user's request and planned deliverables."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-intent",
        title: str = "AGENT INTENT IDENTIFIED",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="intent",
            title=title,
            accent_color="#00E5FF",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(520, 420)

        self._lbl_req = QLabel("Awaiting user request...", self._body_host)
        self._lbl_req.setWordWrap(True)
        self._lbl_req.setStyleSheet(
            "color: #E8FCFF; background: rgba(7, 22, 34, 215); border: 1px solid #13475E; "
            "border-left: 3px solid #00FFD1; border-radius: 5px; padding: 8px 10px; "
            "font-family: 'Segoe UI', sans-serif; font-size: 12px; font-weight: 600;"
        )
        self._body_layout.addWidget(self._lbl_req)

        meta_card = QFrame(self._body_host)
        meta_card.setStyleSheet(
            "QFrame { background: rgba(5, 18, 28, 215); border: 1px solid #13475E; border-radius: 6px; }"
        )
        grid = QGridLayout(meta_card)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setSpacing(6)

        def _row(r: int, key: str) -> QLabel:
            lk = QLabel(key, meta_card)
            lk.setStyleSheet(
                "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; "
                "font-size: 9.5px; font-weight: 700; border: none; background: transparent;"
            )
            lv = QLabel("—", meta_card)
            lv.setWordWrap(True)
            lv.setStyleSheet(
                "color: #DFFCF8; font-family: 'Segoe UI', sans-serif; font-size: 11.5px; border: none; background: transparent;"
            )
            grid.addWidget(lk, r, 0)
            grid.addWidget(lv, r, 1)
            return lv

        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        self._val_category = _row(0, "CATEGORY")
        self._val_mode = _row(1, "EXEC MODE")
        self._val_interpreted = _row(2, "INTERPRETED")
        self._val_objective = _row(3, "OBJECTIVE")
        self._val_deliverables = _row(4, "DELIVERABLES")
        self._val_capabilities = _row(5, "CAPABILITIES")
        self._val_info_needed = _row(6, "INFO NEEDED")
        self._val_constraints = _row(7, "CONSTRAINTS")
        self._val_huds = _row(8, "PRESENTATION")
        self._body_layout.addWidget(meta_card)

        self._lbl_rev = QLabel("REVISION: 1  ·  TASK STATE: IDLE", self._body_host)
        self._lbl_rev.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; background: transparent;"
        )
        self._body_layout.addWidget(self._lbl_rev)

    def update_intent(self, intent: dict[str, Any], *, task_status: str = "running") -> None:
        if not intent:
            return
        self.request_id = str(intent.get("task_id") or self.request_id)
        req = str(intent.get("user_request") or "")
        cat = str(intent.get("category") or "general").upper()
        mode = str(intent.get("execution_mode") or "direct_answer")
        interp = str(intent.get("interpreted_intent") or "—")
        obj = str(intent.get("main_objective") or interp)
        deliv = ", ".join(str(x) for x in (intent.get("expected_deliverables") or [])) or "—"
        caps = ", ".join(str(x) for x in (intent.get("required_capabilities") or [])) or "—"
        needed = ", ".join(str(x) for x in (intent.get("info_needed") or [])) or "None"
        const = ", ".join(str(x) for x in (intent.get("constraints") or [])) or "None"
        huds = " + ".join(str(x).replace("_", " ").title() for x in (intent.get("recommended_huds") or [])) or "Auto"
        rev = int(intent.get("revision") or 1)

        self._lbl_req.setText(f"REQUEST: {req}" if req else "REQUEST: —")
        self._val_category.setText(cat)
        self._val_mode.setText(mode)
        self._val_interpreted.setText(interp)
        self._val_objective.setText(obj)
        self._val_deliverables.setText(deliv)
        self._val_capabilities.setText(caps)
        self._val_info_needed.setText(needed)
        self._val_constraints.setText(const)
        self._val_huds.setText(huds)
        self._lbl_rev.setText(f"REVISION: v{rev}  ·  TASK STATE: {task_status.upper()}")
        self.set_status(task_status.upper(), "#00FF91" if task_status == "completed" else "#00FFD1")
        self.set_copy_text(f"Intent [{cat}]\nRequest: {req}\nObjective: {obj}\nDeliverables: {deliv}")

    def apply_search_filter(self, query: str) -> None:
        q = (query or "").strip().lower()
        for lbl in (
            self._val_category,
            self._val_interpreted,
            self._val_objective,
            self._val_deliverables,
            self._val_capabilities,
        ):
            txt = lbl.text()
            lbl.setStyleSheet(
                "color: #00FFD1; font-family: 'Segoe UI', sans-serif; font-size: 11.5px; font-weight: 700; border: none; background: transparent;"
                if q and q in txt.lower()
                else "color: #DFFCF8; font-family: 'Segoe UI', sans-serif; font-size: 11.5px; border: none; background: transparent;"
            )
