"""Intelligent context-aware Visual HUD and image rendering subsystem for VISION."""

from vision.visual.image_cache import CachedImageEntry, ImageCache
from vision.visual.image_loader import ImageLoader
from vision.visual.image_search import (
    ImageMetadata,
    ImageSearchClient,
    canonical_image_key,
    deduplicate_images,
    extract_images_from_html,
    extract_images_from_search_results,
    is_supported_image_content_type,
    validate_image_url,
)
from vision.visual.visual_decision import VisualCategory, VisualContext, VisualDecisionEngine
from vision.visual.visual_engine import VisualEngine
from vision.visual.widgets import (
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
