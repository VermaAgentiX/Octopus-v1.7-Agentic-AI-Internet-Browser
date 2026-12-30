"""Information presentation engine, data validation, and intelligent HUD routing."""

from vision.presentation.data_validator import DataValidator, ValidationResult
from vision.presentation.hud_router import HUDPresentationRouter, RoutingDecision
from vision.presentation.information_engine import (
    InformationPresentationEngine,
    PresentationBlock,
    PresentationBundle,
)
from vision.presentation.preference_engine import InformationPreferenceEngine, PreferenceEvaluation
from vision.presentation.visualization_registry import VisualizationRegistry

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
