"""Central configuration for the Octopus Agentic Visual Intelligence Platform."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PACKAGE_DIR / "assets"
WEB_ASSETS_DIR = ASSETS_DIR / "web"
IMAGES_DIR = ROOT_DIR / "images"
SCREENSHOTS_DIR = ROOT_DIR / "screenshots"

DB_PATH = ROOT_DIR / "octopus_state.db"
LAYOUTS_JSON_PATH = ROOT_DIR / "layouts.json"
DATA_URL_JSON_PATH = ROOT_DIR / "data_url.json"
SEARCHES_CSV_PATH = ROOT_DIR / "searches_list.csv"

DEFAULT_URLS = [
    "https://www.google.com/search?q={query}",
    "https://www.google.com/search?q={query}&udm=2",
    "https://en.wikipedia.org/w/index.php?fulltext=1&search={query}&title=Special%3ASearch&ns0=1",
    "https://www.youtube.com/results?search_query={query}",
    "https://www.google.com/search?tbm=bks&q={query}",
]

ALLOWED_WEB_SCHEMES = {"http", "https"}


@dataclass(frozen=True)
class OctopusConfig:
    """Runtime server and security configuration."""

    mcp_host: str = os.environ.get("OCTOPUS_MCP_HOST", "127.0.0.1")
    mcp_port: int = int(os.environ.get("OCTOPUS_MCP_PORT", "8765"))
    web_host: str = "127.0.0.1"
    web_port: int = int(os.environ.get("OCTOPUS_WEB_PORT", "8766"))
    mcp_auth_token: str | None = os.environ.get("OCTOPUS_MCP_TOKEN") or None
    ollama_url: str = os.environ.get("OCTOPUS_OLLAMA_URL", "http://127.0.0.1:11434")
    ollama_model: str = os.environ.get("OCTOPUS_OLLAMA_MODEL", "qwen2.5:7b")
    command_timeout_sec: float = float(os.environ.get("OCTOPUS_CMD_TIMEOUT", "15.0"))
    commander_reserved_height: int = 90
    app_icon_path: str = str(IMAGES_DIR / "Designer 128.ico")
    wallpaper_path: str = str(IMAGES_DIR / "wall2.jpg")
    intro_image_path: str = str(IMAGES_DIR / "intro.jpg")
    logo_512_path: str = str(IMAGES_DIR / "Designer 512.png")
