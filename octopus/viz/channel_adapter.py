"""QWebChannel adapter for Python <-> JavaScript visualization communication."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot


class VizChannelAdapter(QObject):
    """Exposed inside JS as `octopusBridge` via QWebChannel."""

    ready = Signal(str)
    ui_event = Signal(dict)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

    @Slot(str)
    def notifyReady(self, viz_id: str) -> None:
        self.ready.emit(viz_id)

    @Slot(str)
    def onUiEvent(self, raw_json: str) -> None:
        try:
            data: dict[str, Any] = json.loads(raw_json)
            if isinstance(data, dict):
                self.ui_event.emit(data)
        except Exception:
            pass
