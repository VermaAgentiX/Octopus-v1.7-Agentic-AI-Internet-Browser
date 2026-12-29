"""Context-aware image retrieval, validation, HTML extraction, and deduplication."""

from __future__ import annotations

import concurrent.futures
import re
from html.parser import HTMLParser
from typing import Any, Callable, Iterable, Optional
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from pydantic import BaseModel, Field

from octopus.config import ALLOWED_WEB_SCHEMES
from octopus.core.async_manager import AsyncManager

SUPPORTED_IMAGE_CONTENT_TYPES = frozenset(
    {
        "image/jpeg",
        "image/jpg",
        "image/png",
        "image/webp",
        "image/gif",
        "image/bmp",
    }
)

_BLOCKED_URL_PATTERNS = re.compile(
    r"(favicon|sprite|spacer|1x1|blank\.gif|pixel\.gif|/ads/|doubleclick|googlesyndication|\.svg($|\?)|\.ico($|\?))",
    flags=re.IGNORECASE,
)

_USER_AGENT = "OctopusVisualHUD/1.71 (Desktop Assistant; +https://github.com/vermaagentix)"


class ImageMetadata(BaseModel):
    """Validated metadata and source attribution for a retrieved image."""

    url: str
    title: str = ""
    source_url: str = ""
    source_name: str = ""
    alt_text: str = ""
    content_type: str = "image/jpeg"
    width: Optional[int] = None
    height: Optional[int] = None


def validate_image_url(url: str) -> str:
    """Validate that an image URL uses http/https and is not a tracker/icon/unsafe scheme."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("Empty image URL")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ALLOWED_WEB_SCHEMES or not parsed.netloc:
        raise ValueError(f"Unsupported or invalid image URL scheme: {cleaned!r}")
    if _BLOCKED_URL_PATTERNS.search(cleaned):
        raise ValueError(f"Rejected icon/tracker/unsupported image URL: {cleaned!r}")
    return cleaned


def is_supported_image_content_type(content_type: str) -> bool:
    """Check whether HTTP Content-Type is a supported raster image MIME type."""
    mime = (content_type or "").split(";")[0].strip().lower()
    return mime in SUPPORTED_IMAGE_CONTENT_TYPES


def canonical_image_key(url: str) -> str:
    """Normalize image URL to detect duplicates across tracking params and sizes."""
    parsed = urlparse((url or "").strip())
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in {"utm_source", "utm_medium", "utm_campaign", "w", "h", "width", "height", "fit"}
    ]
    path = parsed.path
    # Collapse Wikimedia thumbnail path (/thumb/a/ab/Name.jpg/800px-Name.jpg -> Name.jpg)
    if "wikimedia.org" in parsed.netloc.lower() and "/thumb/" in path:
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2:
            path = "/" + parts[-2]
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path.rstrip("/"),
            "",
            urlencode(kept_params),
            "",
        )
    )


def deduplicate_images(items: Iterable[ImageMetadata]) -> list[ImageMetadata]:
    """Return unique ImageMetadata items preserving original priority order."""
    seen: set[str] = set()
    out: list[ImageMetadata] = []
    for item in items:
        try:
            clean_url = validate_image_url(item.url)
        except ValueError:
            continue
        key = canonical_image_key(clean_url)
        if key in seen:
            continue
        seen.add(key)
        item_copy = item.model_copy(update={"url": clean_url})
        if not item_copy.source_name and item_copy.source_url:
            item_copy.source_name = urlparse(item_copy.source_url).netloc or "Web Source"
        elif not item_copy.source_name:
            item_copy.source_name = urlparse(clean_url).netloc or "Web Source"
        out.append(item_copy)
    return out


class _HtmlImageParser(HTMLParser):
    """Lightweight HTML parser extracting og:image, twitter:image, <img>, and robots directives."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.robots_blocked = False
        self.page_title = ""
        self._in_title = False
        self.candidates: list[ImageMetadata] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "title":
            self._in_title = True
            return

        if t == "meta":
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            content = attr_map.get("content", "")
            if name == "robots" and any(tok in content.lower() for tok in ("noindex", "noimageindex")):
                self.robots_blocked = True
                return
            if prop in {"og:image", "twitter:image"} or name in {"twitter:image", "og:image"}:
                resolved = urljoin(self.base_url, content.strip())
                self._add_candidate(resolved, alt=self.page_title)
            return

        if t == "img":
            src = attr_map.get("src") or attr_map.get("data-src") or ""
            if not src.strip():
                return
            w = _safe_int(attr_map.get("width"))
            h = _safe_int(attr_map.get("height"))
            if (w is not None and w < 64) or (h is not None and h < 64):
                return
            resolved = urljoin(self.base_url, src.strip())
            self._add_candidate(
                resolved,
                alt=attr_map.get("alt") or attr_map.get("title") or "",
                width=w,
                height=h,
            )

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.page_title += data

    def _add_candidate(
        self,
        url: str,
        *,
        alt: str = "",
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> None:
        try:
            clean = validate_image_url(url)
        except ValueError:
            return
        host = urlparse(self.base_url).netloc or urlparse(clean).netloc
        self.candidates.append(
            ImageMetadata(
                url=clean,
                title=alt.strip() or self.page_title.strip() or host,
                source_url=self.base_url,
                source_name=host,
                alt_text=alt.strip(),
                width=width,
                height=height,
            )
        )


def _safe_int(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    try:
        return int(re.sub(r"[^0-9]", "", raw))
    except ValueError:
        return None


def extract_images_from_html(html: str, base_url: str) -> list[ImageMetadata]:
    """Extract attributed image candidates from HTML while respecting robots meta tags."""
    if not html or not base_url:
        return []
    parser = _HtmlImageParser(base_url)
    try:
        parser.feed(html)
    except Exception:
        return []
    if parser.robots_blocked:
        return []
    return deduplicate_images(parser.candidates)


def extract_images_from_search_results(results: list[dict[str, Any]]) -> list[ImageMetadata]:
    """Extract image metadata already present inside search results or HUD payloads."""
    items: list[ImageMetadata] = []
    for res in results or []:
        if not isinstance(res, dict):
            continue
        source_url = str(res.get("source_url") or res.get("url") or "")
        source_name = str(res.get("source") or res.get("source_name") or "")
        title = str(res.get("title") or res.get("claim") or "")
        alt = str(res.get("alt_text") or res.get("caption") or res.get("snippet") or title)

        # Direct image fields
        for key in ("image_url", "thumbnail", "media_url", "image"):
            raw_img = res.get(key)
            if isinstance(raw_img, str) and raw_img.strip():
                items.append(
                    ImageMetadata(
                        url=raw_img.strip(),
                        title=title,
                        source_url=source_url,
                        source_name=source_name,
                        alt_text=alt[:180],
                    )
                )
        # If the item itself looks like an image record (has url ending in image ext + no nested key)
        raw_url = str(res.get("url") or "")
        if re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", raw_url, flags=re.IGNORECASE):
            items.append(
                ImageMetadata(
                    url=raw_url,
                    title=title,
                    source_url=source_url or raw_url,
                    source_name=source_name,
                    alt_text=alt[:180],
                )
            )
    return deduplicate_images(items)


HttpGetFn = Callable[[str, dict[str, Any], float], httpx.Response]


def _default_http_get(url: str, params: dict[str, Any], timeout: float) -> httpx.Response:
    client = AsyncManager.global_instance().http_client(timeout_sec=timeout)
    return client.get(
        url,
        params=params,
        timeout=timeout,
        headers={"User-Agent": _USER_AGENT, "Accept": "application/json,text/html,*/*"},
    )


class ImageSearchClient:
    """Retrieves genuine, attributed images from search results, pages, and open APIs."""

    def __init__(
        self,
        *,
        http_get: Optional[HttpGetFn] = None,
        timeout_sec: float = 6.0,
    ) -> None:
        self._http_get = http_get or _default_http_get
        self._timeout_sec = max(1.5, float(timeout_sec))

    def search_images(
        self,
        queries: list[str],
        *,
        max_images: int = 3,
        existing_results: list[dict[str, Any]] | None = None,
        page_urls: list[str] | None = None,
    ) -> list[ImageMetadata]:
        """Retrieve up to `max_images` deduplicated, attributed ImageMetadata entries."""
        cap = max(0, min(8, int(max_images)))
        if cap == 0:
            return []

        collected: list[ImageMetadata] = []

        # Priority 1: Images already available in search results
        if existing_results:
            collected.extend(extract_images_from_search_results(existing_results))

        # Priority 2: Images from relevant web pages (fetched in parallel)
        if len(collected) < cap and page_urls:
            urls_to_fetch = list(page_urls[:3])
            if len(urls_to_fetch) == 1:
                collected.extend(self._fetch_page_images(urls_to_fetch[0]))
                collected = deduplicate_images(collected)
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=len(urls_to_fetch)) as pool:
                    for imgs in pool.map(self._fetch_page_images, urls_to_fetch):
                        collected.extend(imgs)
                collected = deduplicate_images(collected)

        # Priority 3: Reputable open image APIs in parallel (Wikipedia + Wikimedia + Openverse)
        for query in queries:
            q = " ".join((query or "").split())
            if not q:
                continue
            if len(deduplicate_images(collected)) >= cap:
                break
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                f_wiki = pool.submit(self._search_wikipedia, q, cap)
                f_commons = pool.submit(self._search_wikimedia_commons, q, cap)
                f_open = pool.submit(self._search_openverse, q, cap)
                for fut in (f_wiki, f_commons, f_open):
                    try:
                        collected.extend(fut.result())
                    except Exception:
                        pass
            collected = deduplicate_images(collected)

        return deduplicate_images(collected)[:cap]

    def _fetch_page_images(self, page_url: str) -> list[ImageMetadata]:
        try:
            resp = self._http_get(page_url, {}, self._timeout_sec)
            if resp.status_code != 200:
                return []
            ctype = resp.headers.get("content-type", "").lower()
            if "html" not in ctype:
                return []
            return extract_images_from_html(resp.text, str(resp.url or page_url))[:3]
        except Exception:
            return []

    def _search_wikipedia(self, query: str, limit: int = 3) -> list[ImageMetadata]:
        try:
            resp = self._http_get(
                "https://en.wikipedia.org/w/api.php",
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrlimit": max(3, limit * 2),
                    "prop": "pageimages|info",
                    "inprop": "url",
                    "piprop": "thumbnail",
                    "pithumbsize": 800,
                    "format": "json",
                },
                self._timeout_sec,
            )
            if resp.status_code != 200:
                return []
            pages = (resp.json().get("query") or {}).get("pages") or {}
            out: list[ImageMetadata] = []
            for page in pages.values():
                thumb = page.get("thumbnail") or {}
                img_url = thumb.get("source")
                if not img_url:
                    continue
                page_url = page.get("fullurl") or f"https://en.wikipedia.org/?curid={page.get('pageid', '')}"
                title = str(page.get("title") or query)
                out.append(
                    ImageMetadata(
                        url=img_url,
                        title=title,
                        source_url=page_url,
                        source_name="Wikipedia",
                        alt_text=title,
                        width=thumb.get("width"),
                        height=thumb.get("height"),
                    )
                )
            return out
        except Exception:
            return []

    def _search_wikimedia_commons(self, query: str, limit: int = 3) -> list[ImageMetadata]:
        try:
            resp = self._http_get(
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrnamespace": 6,
                    "gsrlimit": max(4, limit * 2),
                    "prop": "imageinfo",
                    "iiprop": "url|mime|size|extmetadata",
                    "iiurlwidth": 900,
                    "format": "json",
                },
                self._timeout_sec,
            )
            if resp.status_code != 200:
                return []
            pages = (resp.json().get("query") or {}).get("pages") or {}
            out: list[ImageMetadata] = []
            for page in pages.values():
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = str(info.get("mime") or "")
                if not is_supported_image_content_type(mime):
                    continue
                img_url = info.get("thumburl") or info.get("url")
                if not img_url:
                    continue
                raw_title = str(page.get("title") or "").replace("File:", "")
                clean_title = re.sub(r"\.[a-zA-Z0-9]+$", "", raw_title).replace("_", " ")
                desc_url = str(info.get("descriptionurl") or img_url)
                out.append(
                    ImageMetadata(
                        url=img_url,
                        title=clean_title or query,
                        source_url=desc_url,
                        source_name="Wikimedia Commons",
                        alt_text=clean_title or query,
                        content_type=mime,
                        width=info.get("thumbwidth") or info.get("width"),
                        height=info.get("thumbheight") or info.get("height"),
                    )
                )
            return out
        except Exception:
            return []

    def _search_openverse(self, query: str, limit: int = 3) -> list[ImageMetadata]:
        try:
            resp = self._http_get(
                "https://api.openverse.org/v1/images/",
                {"q": query, "page_size": max(3, limit * 2)},
                self._timeout_sec,
            )
            if resp.status_code != 200:
                return []
            results = resp.json().get("results") or []
            out: list[ImageMetadata] = []
            for row in results:
                img_url = row.get("thumbnail") or row.get("url")
                if not img_url:
                    continue
                src_url = row.get("foreign_landing_url") or row.get("url") or img_url
                source = row.get("source") or "Openverse"
                title = str(row.get("title") or query)
                out.append(
                    ImageMetadata(
                        url=img_url,
                        title=title,
                        source_url=src_url,
                        source_name=f"Openverse ({source})",
                        alt_text=title,
                        width=row.get("width"),
                        height=row.get("height"),
                    )
                )
            return out
        except Exception:
            return []
