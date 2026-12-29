"""Intelligent context-aware Visual HUD and image rendering subsystem for Octopus."""

from octopus.visual.image_cache import CachedImageEntry, ImageCache
from octopus.visual.image_loader import ImageLoader
from octopus.visual.image_search import (
    ImageMetadata,
    ImageSearchClient,
    canonical_image_key,
    deduplicate_images,
    extract_images_from_html,
    extract_images_from_search_results,
    is_supported_image_content_type,
    validate_image_url,
)
from octopus.visual.visual_decision import VisualCategory, VisualContext, VisualDecisionEngine
from octopus.visual.visual_engine import VisualEngine
from octopus.visual.widgets import (
    ImageCardWidget,
    ImageGalleryWidget,
    ImagePreviewDialog,
    SourceAttributionWidget,
)

__all__ = [
    "CachedImageEntry",
    "ImageCache",
    "ImageCardWidget",
    "ImageGalleryWidget",
    "ImageLoader",
    "ImageMetadata",
    "ImagePreviewDialog",
    "ImageSearchClient",
    "SourceAttributionWidget",
    "VisualCategory",
    "VisualContext",
    "VisualDecisionEngine",
    "VisualEngine",
    "canonical_image_key",
    "deduplicate_images",
    "extract_images_from_html",
    "extract_images_from_search_results",
    "is_supported_image_content_type",
    "validate_image_url",
]
