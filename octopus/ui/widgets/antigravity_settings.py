"""Reusable Antigravity CLI account and model settings widget for SettingsPage."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from octopus.providers.antigravity.auth_manager import (
    AntigravityAuthManager,
    AntigravityAuthStatus,
)
from octopus.providers.antigravity.model_manager import (
    AntigravityModelInfo,
    AntigravityModelManager,
    resolve_model_selection,
)
from octopus.ui.console_components import SettingsSection, make_button, make_label


class AntigravitySettingsWidget(SettingsSection):
    """Console settings card for managing Antigravity CLI auth, account, model, and timeout."""

    def __init__(
        self,
        *,
        selected_model: str = "",
        conversation_id: str = "",
        timeout_sec: int = 300,
        auth_manager: Optional[AntigravityAuthManager] = None,
        model_manager: Optional[AntigravityModelManager] = None,
        on_model_changed: Optional[Callable[[str], None]] = None,
        on_reset_conversation: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            "Antigravity Intelligence (CLI)",
            "Authenticate via browser OAuth (`agy login`), manage connected account, and select your default Antigravity model.",
            parent=parent,
        )
        self._auth_mgr = auth_manager
        self._model_mgr = model_manager
        self._on_model_changed = on_model_changed
        self._on_reset_conversation = on_reset_conversation
        self._preferred_model = selected_model
        self._syncing = False

        form = QGridLayout()
        form.setSpacing(8)

        form.addWidget(make_label("CLI Executable", "muted"), 0, 0)
        self.lbl_cli_path = make_label("Detecting `agy`...", "secondary", wrap=True)
        form.addWidget(self.lbl_cli_path, 0, 1)

        form.addWidget(make_label("Auth Status", "muted"), 1, 0)
        self.lbl_auth_status = make_label("Checking...", "online")
        form.addWidget(self.lbl_auth_status, 1, 1)

        form.addWidget(make_label("Account", "muted"), 2, 0)
        self.lbl_account = make_label("—", "secondary")
        form.addWidget(self.lbl_account, 2, 1)

        form.addWidget(make_label("Default Model", "muted"), 3, 0)
        self.combo_model = QComboBox()
        self.combo_model.currentIndexChanged.connect(self._handle_model_changed)
        form.addWidget(self.combo_model, 3, 1)

        form.addWidget(make_label("Conversation", "muted"), 4, 0)
        self.lbl_conversation = make_label(conversation_id or "New session (auto-created on prompt)", "muted")
        form.addWidget(self.lbl_conversation, 4, 1)

        form.addWidget(make_label("Timeout (sec)", "muted"), 5, 0)
        self.spin_timeout = QSpinBox()
        self.spin_timeout.setRange(15, 1800)
        self.spin_timeout.setValue(int(timeout_sec or 300))
        form.addWidget(self.spin_timeout, 5, 1)

        self.body.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_connect = make_button("Connect Antigravity", "primary", icon="spark")
        self.btn_disconnect = make_button("Disconnect", "danger")
        self.btn_refresh = make_button("Refresh CLI", "accent", icon="refresh")
        self.btn_new_chat = make_button("New Conversation", "accent")

        btn_row.addWidget(self.btn_connect)
        btn_row.addWidget(self.btn_disconnect)
        btn_row.addWidget(self.btn_refresh)
        btn_row.addWidget(self.btn_new_chat)
        self.body.addLayout(btn_row)

        if self._auth_mgr is not None:
            self.btn_connect.clicked.connect(self._auth_mgr.login_async)
            self.btn_disconnect.clicked.connect(self._auth_mgr.logout_async)
            self.btn_refresh.clicked.connect(self._refresh_all)
            self._auth_mgr.auth_status_changed.connect(self.apply_auth_status)
            self.apply_auth_status(self._auth_mgr.current_status)
        if self._model_mgr is not None:
            self._model_mgr.models_updated.connect(self._on_models_updated)
            self.apply_models(self._model_mgr.models, selected_model)
        else:
            from octopus.providers.antigravity.model_manager import fallback_models

            self.apply_models(fallback_models(), selected_model)
        if on_reset_conversation is not None:
            self.btn_new_chat.clicked.connect(on_reset_conversation)

    def _refresh_all(self) -> None:
        if self._auth_mgr is not None:
            self._auth_mgr.refresh_status_async()
        if self._model_mgr is not None:
            self._model_mgr.discover_async()

    def _handle_model_changed(self, _idx: int) -> None:
        if self._syncing:
            return
        mid = str(self.combo_model.currentData() or "").strip()
        if mid:
            self._preferred_model = mid
            if self._on_model_changed is not None:
                self._on_model_changed(mid)

    def _on_models_updated(self, models: list[AntigravityModelInfo], _from_cli: bool, _notice: str) -> None:
        self.apply_models(models, self._preferred_model)

    def apply_models(self, models: list[AntigravityModelInfo], preferred_id: str = "") -> str:
        self._syncing = True
        try:
            self.combo_model.clear()
            for m in models:
                self.combo_model.addItem(m.display_name, m.model_id)
            chosen, _ = resolve_model_selection(models, preferred_id or self._preferred_model)
            idx = self.combo_model.findData(chosen)
            if idx >= 0:
                self.combo_model.setCurrentIndex(idx)
            self._preferred_model = chosen
            return chosen
        finally:
            self._syncing = False

    def apply_auth_status(self, status: AntigravityAuthStatus) -> None:
        if not status.cli_installed:
            self.lbl_cli_path.setText("Not found (`agy` not detected)")
            self.lbl_auth_status.setText("CLI Missing")
            self.lbl_account.setText("—")
            self.btn_connect.setEnabled(False)
            self.btn_disconnect.setVisible(False)
            return

        self.lbl_cli_path.setText(status.executable_path or "Detected on PATH")
        if status.authenticated:
            self.lbl_auth_status.setText("Connected")
            self.lbl_account.setText(status.account or "Authenticated")
            self.btn_connect.setVisible(False)
            self.btn_disconnect.setVisible(True)
        else:
            self.lbl_auth_status.setText("Disconnected")
            self.lbl_account.setText(status.error or "Sign in via browser")
            self.btn_connect.setVisible(True)
            self.btn_connect.setEnabled(True)
            self.btn_disconnect.setVisible(False)

    def selected_model_id(self) -> str:
        return str(self.combo_model.currentData() or "").strip()

    def set_conversation_id(self, conversation_id: str) -> None:
        self.lbl_conversation.setText(conversation_id or "New session (auto-created on prompt)")
