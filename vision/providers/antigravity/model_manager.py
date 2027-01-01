"""Dynamic Antigravity CLI model discovery (`agy models`) and validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, Signal

from vision.core.async_manager import AsyncManager
from vision.providers.antigravity.cli_manager import AntigravityCliManager

_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{1,127}$")

FALLBACK_ANTIGRAVITY_MODELS: tuple[tuple[str, str], ...] = (
    ("gemini-helium-medium", "Gemini Helium (Medium)"),
    ("gemini-helium-high", "Gemini Helium (High)"),
    ("gemini-helium-xhigh", "Gemini Helium (XHigh)"),
    ("gemini-helium-low", "Gemini Helium (Low)"),
    ("gemini-4-hydrogen-medium", "Gemini Hydrogen (Medium)"),
    ("gemini-4-hydrogen-high", "Gemini Hydrogen (High)"),
    ("gemini-4-hydrogen-xhigh", "Gemini Hydrogen (XHigh)"),
    ("gemini-4-hydrogen-low", "Gemini Hydrogen (Low)"),
)


@dataclass(frozen=True)
class AntigravityModelInfo:
    """Represents a single selectable Antigravity model."""

    model_id: str
    display_name: str
    is_medium: bool = False
    from_cli: bool = True


def is_valid_model_id(model_id: str) -> bool:
    """Validate model identifier format before passing it to CLI `--model`."""
    cleaned = (model_id or "").strip()
    return bool(cleaned and _MODEL_ID_RE.match(cleaned))


def _humanize_model_id(model_id: str) -> str:
    tokens = model_id.replace("_", "-").split("-")
    tier_map = {"xhigh": "(XHigh)", "high": "(High)", "medium": "(Medium)", "low": "(Low)"}
    out: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in tier_map:
            out.append(tier_map[low])
        elif low.isdigit():
            continue
        else:
            out.append(tok.capitalize())
    return " ".join(out) if out else model_id


def parse_models_output(stdout: str) -> list[AntigravityModelInfo]:
    """Parse tab/space-separated `agy models` output into validated AntigravityModelInfo items."""
    models: list[AntigravityModelInfo] = []
    seen: set[str] = set()
    for raw_line in (stdout or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith(("fetching ", "available models", "error:", "warning:", "usage:")):
            continue

        if "\t" in line:
            parts = [p.strip() for p in line.split("\t", 1)]
            model_id = parts[0]
            display_name = parts[1] if len(parts) > 1 and parts[1] else _humanize_model_id(model_id)
        else:
            parts = line.split(None, 1)
            model_id = parts[0].strip()
            display_name = parts[1].strip() if len(parts) > 1 and parts[1].strip() else _humanize_model_id(model_id)

        if not is_valid_model_id(model_id):
            continue
        if model_id in seen:
            continue
        seen.add(model_id)
        is_med = ("-medium" in model_id.lower()) or ("(medium)" in display_name.lower())
        models.append(
            AntigravityModelInfo(
                model_id=model_id,
                display_name=display_name,
                is_medium=is_med,
                from_cli=True,
            )
        )
    return models


def fallback_models() -> list[AntigravityModelInfo]:
    """Return sensible fallback models when CLI discovery is temporarily unavailable."""
    return [
        AntigravityModelInfo(
            model_id=mid,
            display_name=label,
            is_medium=("-medium" in mid.lower()),
            from_cli=False,
        )
        for mid, label in FALLBACK_ANTIGRAVITY_MODELS
    ]


def resolve_model_selection(
    models: list[AntigravityModelInfo],
    preferred_id: str = "",
) -> tuple[str, str]:
    """Select preferred model if available, otherwise default gracefully to an available medium model."""
    pref = (preferred_id or "").strip()
    available_ids = {m.model_id for m in models}
    if pref and pref in available_ids:
        return pref, ""

    default_id = ""
    for m in models:
        if m.model_id == "gemini-helium-medium":
            default_id = m.model_id
            break
    if not default_id:
        for m in models:
            if m.is_medium:
                default_id = m.model_id
                break
    if not default_id and models:
        default_id = models[0].model_id
    if not default_id:
        default_id = "gemini-helium-medium"

    if pref and pref not in available_ids:
        return (
            default_id,
            f"Saved model '{pref}' is currently unavailable; switched to '{default_id}'.",
        )
    return default_id, ""


class AntigravityModelManager(QObject):
    """Discovers available Antigravity CLI models and resolves defaults safely."""

    models_updated = Signal(list, bool, str)  # models, from_cli, notice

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
        self._models: list[AntigravityModelInfo] = fallback_models()
        self._from_cli = False

    @property
    def models(self) -> list[AntigravityModelInfo]:
        return list(self._models)

    @property
    def discovered_from_cli(self) -> bool:
        return self._from_cli

    def discover_sync(self) -> tuple[list[AntigravityModelInfo], bool, str]:
        """Run `agy models` synchronously off the GUI thread."""
        if not self.cli.is_installed():
            self._models = fallback_models()
            self._from_cli = False
            return list(self._models), False, "Antigravity CLI not found; using fallback model list."

        res = self.cli.run_command(["models"], timeout=20.0)
        parsed = parse_models_output(res.stdout)
        if res.ok and parsed:
            self._models = parsed
            self._from_cli = True
            return list(self._models), True, ""

        notice = res.error or res.stderr.strip() or "Could not discover models from `agy models`; using fallback list."
        if not self._from_cli:
            self._models = fallback_models()
        return list(self._models), self._from_cli, notice

    def discover_async(self) -> None:
        """Discover models on a worker thread and emit `models_updated`."""
        def _worker() -> None:
            models, from_cli, notice = self.discover_sync()
            try:
                self.models_updated.emit(models, from_cli, notice)
            except RuntimeError:
                pass

        self.async_mgr.submit(_worker, task_id="agy-model-discovery")
