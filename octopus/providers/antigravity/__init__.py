"""Native Google Antigravity CLI provider package for Octopus."""

from octopus.providers.antigravity.agent_controller import (
    AntigravityAgentController,
    AntigravityExecutionResult,
)
from octopus.providers.antigravity.auth_manager import (
    AntigravityAuthManager,
    AntigravityAuthStatus,
    parse_login_status_output,
)
from octopus.providers.antigravity.cli_manager import AntigravityCliManager, CliResult
from octopus.providers.antigravity.model_manager import (
    FALLBACK_ANTIGRAVITY_MODELS,
    AntigravityModelInfo,
    AntigravityModelManager,
    is_valid_model_id,
    parse_models_output,
    resolve_model_selection,
)
from octopus.providers.antigravity.streaming import (
    AntigravityStreamEvent,
    format_permission_guidance,
    is_permission_error_text,
    parse_ndjson_line,
)

__all__ = [
    "AntigravityAgentController",
    "AntigravityAuthManager",
    "AntigravityAuthStatus",
    "AntigravityCliManager",
    "AntigravityExecutionResult",
    "AntigravityModelInfo",
    "AntigravityModelManager",
    "AntigravityStreamEvent",
    "CliResult",
    "FALLBACK_ANTIGRAVITY_MODELS",
    "format_permission_guidance",
    "is_permission_error_text",
    "is_valid_model_id",
    "parse_login_status_output",
    "parse_models_output",
    "parse_ndjson_line",
    "resolve_model_selection",
]
