"""Antigravity CLI discovery and safe subprocess execution."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True)
class CliResult:
    """Captured result of a non-interactive Antigravity CLI command."""

    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.error


class AntigravityCliManager:
    """Locates the installed `agy` CLI executable and runs commands safely without shell=True."""

    def __init__(self, explicit_path: str | None = None) -> None:
        self._explicit_path = (explicit_path or "").strip() or None
        self._cached_exe: str | None = None

    @staticmethod
    def build_creation_flags() -> int:
        if sys.platform == "win32":
            return int(getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        return 0

    def refresh_executable(self) -> str | None:
        self._cached_exe = None
        return self.find_executable()

    def find_executable(self) -> str | None:
        """Locate the installed `agy` executable across PATH and standard Windows install dirs."""
        if self._cached_exe and Path(self._cached_exe).exists():
            return self._cached_exe

        candidates: list[str] = []
        if self._explicit_path:
            candidates.append(self._explicit_path)

        for name in ("agy", "agy.exe", "agy.cmd"):
            found = shutil.which(name)
            if found:
                candidates.append(found)

        if sys.platform == "win32":
            local_app = os.environ.get("LOCALAPPDATA", "")
            user_profile = os.environ.get("USERPROFILE", "")
            prog_files = os.environ.get("ProgramFiles", "")
            win_paths = [
                Path(local_app) / "agy" / "bin" / "agy.exe" if local_app else None,
                Path(user_profile) / "AppData" / "Local" / "agy" / "bin" / "agy.exe" if user_profile else None,
                Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe",
                Path(prog_files) / "agy" / "bin" / "agy.exe" if prog_files else None,
                Path(prog_files) / "Antigravity" / "agy.exe" if prog_files else None,
            ]
            for p in win_paths:
                if p is not None:
                    candidates.append(str(p))

        for cand in candidates:
            if not cand:
                continue
            p = Path(cand)
            if p.is_file():
                self._cached_exe = str(p)
                return self._cached_exe

        self._cached_exe = None
        return None

    def is_installed(self) -> bool:
        return self.find_executable() is not None

    def run_command(
        self,
        args: Sequence[str],
        *,
        timeout: float = 30.0,
        cwd: str | Path | None = None,
    ) -> CliResult:
        """Execute `[agy, *args]` synchronously with separated stdout/stderr and no shell."""
        exe = self.find_executable()
        if not exe:
            return CliResult(
                returncode=-1,
                stdout="",
                stderr="",
                error="Antigravity CLI (`agy`) executable was not found on PATH or standard install locations.",
            )

        cmd = [exe, *[str(a) for a in args]]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=str(cwd) if cwd else None,
                shell=False,
                creationflags=self.build_creation_flags(),
            )
            return CliResult(
                returncode=int(proc.returncode),
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
            )
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return CliResult(
                returncode=-1,
                stdout=out,
                stderr=err,
                timed_out=True,
                error=f"Antigravity CLI command timed out after {int(timeout)}s.",
            )
        except FileNotFoundError:
            self._cached_exe = None
            return CliResult(
                returncode=-1,
                stdout="",
                stderr="",
                error="Antigravity CLI (`agy`) executable not found.",
            )
        except OSError as exc:
            return CliResult(
                returncode=-1,
                stdout="",
                stderr="",
                error=f"Failed to launch Antigravity CLI: {exc}",
            )

    def popen_command(
        self,
        args: Sequence[str],
        *,
        cwd: str | Path | None = None,
    ) -> subprocess.Popen[str]:
        """Launch `[agy, *args]` for line-buffered streaming without shell=True."""
        exe = self.find_executable()
        if not exe:
            raise FileNotFoundError("Antigravity CLI (`agy`) executable not found.")

        cmd = [exe, *[str(a) for a in args]]
        return subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=str(cwd) if cwd else None,
            shell=False,
            creationflags=self.build_creation_flags(),
        )
