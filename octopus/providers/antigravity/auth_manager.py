"""Antigravity CLI authentication manager (`agy login`, `--status`, `logout`)."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, Signal

from octopus.core.async_manager import AsyncManager
from octopus.providers.antigravity.cli_manager import AntigravityCliManager

_SIGNED_IN_RE = re.compile(
    r"Signed\s+in\s+as\s+([^\s(]+)(?:\s*\(([^)]+)\))?",
    flags=re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")


@dataclass(frozen=True)
class AntigravityAuthStatus:
    """Normalized authentication state obtained from `agy login --status`."""

    cli_installed: bool
    authenticated: bool
    account: str = ""
    auth_method: str = ""
    raw_status: str = ""
    error: str = ""
    checking: bool = False
    executable_path: str = ""


def parse_login_status_output(
    returncode: int,
    stdout: str,
    stderr: str = "",
    *,
    cli_installed: bool = True,
    executable_path: str = "",
    cli_error: str = "",
) -> AntigravityAuthStatus:
    """Parse verified `agy login --status` output and exit code."""
    if not cli_installed:
        return AntigravityAuthStatus(
            cli_installed=False,
            authenticated=False,
            error=cli_error or "Antigravity CLI (`agy`) is not installed.",
            executable_path=executable_path,
        )

    combined = "\n".join(p.strip() for p in (stdout, stderr) if p and p.strip()).strip()
    if cli_error:
        return AntigravityAuthStatus(
            cli_installed=True,
            authenticated=False,
            raw_status=combined,
            error=cli_error,
            executable_path=executable_path,
        )

    if returncode == 0:
        account = ""
        method = ""
        m = _SIGNED_IN_RE.search(combined)
        if m:
            account = (m.group(1) or "").strip().rstrip(".")
            method = (m.group(2) or "").strip()
        else:
            em = _EMAIL_RE.search(combined)
            if em:
                account = em.group(1).strip()
        return AntigravityAuthStatus(
            cli_installed=True,
            authenticated=True,
            account=account,
            auth_method=method,
            raw_status=combined or "Signed in.",
            executable_path=executable_path,
        )

    return AntigravityAuthStatus(
        cli_installed=True,
        authenticated=False,
        raw_status=combined,
        error=combined if returncode not in (0, 1) else "",
        executable_path=executable_path,
    )


class AntigravityAuthManager(QObject):
    """Manages Antigravity browser OAuth login, logout, and status via the `agy` CLI."""

    auth_status_changed = Signal(object)  # AntigravityAuthStatus
    login_started = Signal()
    login_finished = Signal(bool, str)    # ok, message
    logout_finished = Signal(bool, str)   # ok, message

    def __init__(
        self,
        cli_manager: AntigravityCliManager,
        *,
        async_manager: Optional[AsyncManager] = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.cli = cli_manager
        self.async_mgr = async_manager or AsyncManager.global_instance()
        self._lock = threading.Lock()
        self._auth_in_progress = False
        self._status = AntigravityAuthStatus(
            cli_installed=self.cli.is_installed(),
            authenticated=False,
            executable_path=self.cli.find_executable() or "",
        )

    @property
    def current_status(self) -> AntigravityAuthStatus:
        return self._status

    def is_auth_in_progress(self) -> bool:
        with self._lock:
            return self._auth_in_progress

    def check_status_sync(self) -> AntigravityAuthStatus:
        """Query `agy login --status` synchronously (must be called off the GUI thread)."""
        exe = self.cli.find_executable()
        if not exe:
            status = parse_login_status_output(
                -1,
                "",
                "",
                cli_installed=False,
                cli_error="Antigravity CLI (`agy`) not found.",
            )
            self._status = status
            return status

        res = self.cli.run_command(["login", "--status"], timeout=15.0)
        status = parse_login_status_output(
            res.returncode,
            res.stdout,
            res.stderr,
            cli_installed=True,
            executable_path=exe,
            cli_error=res.error,
        )
        self._status = status
        return status

    def refresh_status_async(self) -> None:
        """Refresh authentication status in the background and emit `auth_status_changed`."""
        def _worker() -> None:
            status = self.check_status_sync()
            self.auth_status_changed.emit(status)

        self.async_mgr.submit(_worker, task_id="agy-auth-status")

    def login_async(self) -> bool:
        """Launch `agy login` browser flow if not already authenticated."""
        with self._lock:
            if self._auth_in_progress:
                return False
            self._auth_in_progress = True

        self.login_started.emit()

        def _worker() -> None:
            try:
                pre_status = self.check_status_sync()
                self.auth_status_changed.emit(pre_status)
                if not pre_status.cli_installed:
                    self.login_finished.emit(False, pre_status.error or "Antigravity CLI not found.")
                    return
                if pre_status.authenticated:
                    acct = pre_status.account or "authenticated account"
                    self.login_finished.emit(True, f"Already connected as {acct}.")
                    return

                res = self.cli.run_command(["login"], timeout=180.0)
                post_status = self.check_status_sync()
                self.auth_status_changed.emit(post_status)
                if post_status.authenticated:
                    acct = post_status.account or "Antigravity"
                    self.login_finished.emit(True, f"Connected as {acct}.")
                else:
                    msg = res.error or res.stderr.strip() or res.stdout.strip() or "Sign-in was not completed."
                    self.login_finished.emit(False, msg)
            finally:
                with self._lock:
                    self._auth_in_progress = False

        self.async_mgr.submit(_worker, task_id="agy-auth-login")
        return True

    def logout_async(self) -> bool:
        """Run `agy logout` in the background and refresh status."""
        with self._lock:
            if self._auth_in_progress:
                return False
            self._auth_in_progress = True

        def _worker() -> None:
            try:
                if not self.cli.is_installed():
                    status = self.check_status_sync()
                    self.auth_status_changed.emit(status)
                    self.logout_finished.emit(False, "Antigravity CLI not found.")
                    return

                res = self.cli.run_command(["logout"], timeout=20.0)
                post_status = self.check_status_sync()
                self.auth_status_changed.emit(post_status)
                if res.ok or not post_status.authenticated:
                    self.logout_finished.emit(True, "Disconnected from Antigravity.")
                else:
                    msg = res.error or res.stderr.strip() or res.stdout.strip() or "Logout failed."
                    self.logout_finished.emit(False, msg)
            finally:
                with self._lock:
                    self._auth_in_progress = False

        self.async_mgr.submit(_worker, task_id="agy-auth-logout")
        return True
