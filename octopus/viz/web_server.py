"""Local read-only HTTP static asset server for Octopus Qt WebEngine visualizations."""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

from octopus.config import WEB_ASSETS_DIR


class _QuietHandler(SimpleHTTPRequestHandler):
    """Static file handler with suppressed console logs and no-cache headers."""

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


class LocalWebAssetServer:
    """Serves octopus/assets/web on 127.0.0.1 for reliable origin & ES/script loading."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8766,
        directory: Path = WEB_ASSETS_DIR,
    ) -> None:
        self.host = host
        self.requested_port = port
        self.directory = Path(directory)
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.actual_port: int = port

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.actual_port}"

    def start(self) -> str:
        if self._httpd is not None:
            return self.base_url
        self.directory.mkdir(parents=True, exist_ok=True)
        handler = functools.partial(_QuietHandler, directory=str(self.directory))
        try:
            self._httpd = ThreadingHTTPServer((self.host, self.requested_port), handler)
        except OSError:
            # Fallback to ephemeral free port if configured port is occupied
            self._httpd = ThreadingHTTPServer((self.host, 0), handler)
        self.actual_port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="OctopusWebAssetServer",
            daemon=True,
        )
        self._thread.start()
        return self.base_url

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
            self._thread = None
