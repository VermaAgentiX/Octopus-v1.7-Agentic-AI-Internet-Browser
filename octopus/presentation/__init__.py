"""Information presentation engine, data validation, and intelligent HUD routing."""

from octopus.presentation.data_validator import DataValidator, ValidationResult
from octopus.presentation.hud_router import HUDPresentationRouter, RoutingDecision
from octopus.presentation.information_engine import (
    InformationPresentationEngine,
    PresentationBlock,
    PresentationBundle,
)
from octopus.presentation.preference_engine import InformationPreferenceEngine, PreferenceEvaluation
from octopus.presentation.visualization_registry import VisualizationRegistry

__all__ = [
    "DataValidator",
    "HUDPresentationRouter",
    "InformationPreferenceEngine",
    "InformationPresentationEngine",
    "PreferenceEvaluation",
    "PresentationBlock",
    "PresentationBundle",
    "RoutingDecision",
    "ValidationResult",
    "VisualizationRegistry",
]
