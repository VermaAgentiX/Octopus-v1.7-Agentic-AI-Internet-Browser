"""Context-aware image retrieval, validation, HTML extraction, and deduplication."""

from __future__ import annotations

import concurrent.futures
import html
import math
import re
from html.parser import HTMLParser
from typing import Any, Callable, Iterable, Optional
from urllib.parse import parse_qs, parse_qsl, unquote, urlencode, urljoin, urlparse, urlunparse

import httpx
from pydantic import BaseModel, Field

from vision.config import ALLOWED_WEB_SCHEMES
from vision.core.async_manager import AsyncManager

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
    r"(favicon|sprite|spacer|1x1|blank\.gif|pixel\.gif|/ads/|doubleclick|googlesyndication|"
    r"comic_image_missing|thank_you_from_user|barnstar|default[-_]avatar|marvel_comics_logo|"
    r"\.svg($|\?)|\.ico($|\?))",
    flags=re.IGNORECASE,
)
_NOISE_IMAGE_TEXT_RE = re.compile(
    r"\b(logo|wordmark|favicon|placeholder|avatar|badge|app\s*icon|subscribe|advertisement|cookie\s*banner)\b",
    flags=re.IGNORECASE,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STOPWORDS = frozenset(
    {
        "the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "by",
        "is", "are", "was", "were", "be", "with", "from", "as", "how", "what",
        "who", "where", "when", "why", "does", "do", "did", "can", "about",
        "explain", "show", "tell", "describe", "me", "diagram", "architecture",
        "image", "images", "photo", "photos", "picture", "pictures", "visual",
        "overview", "summary", "dossier", "master", "briefing", "profile",
        "von", "van", "de", "del", "la", "le", "el", "der", "die", "das",
    }
)

_USER_AGENT = "VisionVisualHUD/1.71 (Desktop Assistant; +https://github.com/vermaagentix)"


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
    netloc = parsed.netloc.lower()
    # Collapse Wikimedia thumbnail & upload paths across upload.wikimedia.org / thumb.wikimedia.org
    if "wikimedia.org" in netloc:
        netloc = "upload.wikimedia.org"
        if "/thumb/" in path:
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2:
                path = "/" + parts[-2]
        elif "/wikipedia/" in path:
            parts = [p for p in path.split("/") if p]
            if parts:
                path = "/" + parts[-1]
    return urlunparse(
        (
            parsed.scheme.lower(),
            netloc,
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


def _clean_description_text(raw: str, max_len: int = 360) -> str:
    txt = _HTML_TAG_RE.sub(" ", raw or "")
    txt = " ".join(html.unescape(txt).split()).strip()
    if len(txt) > max_len:
        txt = txt[: max_len - 3].rstrip() + "..."
    return txt


def _extract_query_tokens(queries: list[str]) -> tuple[list[str], list[str]]:
    """Return (primary_tokens, clean_phrases) for topical relevance filtering."""
    tokens: list[str] = []
    phrases: list[str] = []
    for q in queries:
        collapsed = re.sub(r"\b(?:[A-Za-z]\.){2,}", lambda m: m.group(0).replace(".", ""), q or "")
        norm = " ".join(re.findall(r"[a-z0-9]+", collapsed.lower()))
        if norm and norm not in phrases:
            phrases.append(norm)
        for tok in norm.split():
            if len(tok) >= 2 and tok not in _STOPWORDS and tok not in tokens:
                tokens.append(tok)
    return tokens, phrases


def _score_relevance(
    item: ImageMetadata,
    tokens: list[str],
    phrases: list[str],
    *,
    extra_context: str = "",
) -> float:
    """Compute topical relevance score for an ImageMetadata item against the user's query."""
    if not tokens:
        return 0.0
    hay_title = " ".join(re.findall(r"[a-z0-9]+", f"{item.title} {item.alt_text}".lower()))
    hay_url = " ".join(re.findall(r"[a-z0-9]+", f"{item.source_url} {item.url}".lower()))
    hay_ctx = " ".join(re.findall(r"[a-z0-9]+", extra_context.lower()))
    hay_all = f"{hay_title} {hay_url} {hay_ctx}".strip()
    if not hay_all:
        return 0.0

    if _NOISE_IMAGE_TEXT_RE.search(f"{item.title} {item.url}"):
        return 0.0

    score = 0.0
    for phrase in phrases:
        if len(phrase) >= 4:
            if phrase in hay_title:
                score += 6.0
            elif phrase in hay_all:
                score += 4.5

    matched = [t for t in tokens if re.search(rf"\b{re.escape(t)}\b", hay_all)]
    if not matched:
        return 0.0

    ratio = len(matched) / len(tokens)
    # Require strong match for multi-word queries so single common-word matches (e.g. "Victor" or "Master") are rejected
    if len(tokens) >= 2 and score == 0.0:
        min_needed = 2 if len(tokens) <= 3 else max(2, math.ceil(len(tokens) * 0.5))
        if len(matched) < min_needed:
            return 0.0

    title_hits = sum(1 for t in tokens if re.search(rf"\b{re.escape(t)}\b", hay_title))
    score += ratio * 3.0 + (title_hits / len(tokens)) * 2.0
    return score


class _HtmlImageParser(HTMLParser):
    """Lightweight HTML parser extracting og:image, twitter:image, <img>, <figcaption>, and robots directives."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.robots_blocked = False
        self.page_title = ""
        self.page_description = ""
        self._in_title = False
        self._in_figure = False
        self._in_figcaption = False
        self._fig_imgs: list[int] = []
        self._figcaption_buf: list[str] = []
        self.candidates: list[ImageMetadata] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "title":
            self._in_title = True
            return

        if t == "figure":
            self._in_figure = True
            self._fig_imgs = []
            self._figcaption_buf = []
            return

        if t == "figcaption" and self._in_figure:
            self._in_figcaption = True
            self._figcaption_buf = []
            return

        if t == "meta":
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            content = attr_map.get("content", "")
            if name == "robots" and any(tok in content.lower() for tok in ("noindex", "noimageindex")):
                self.robots_blocked = True
                return
            if (name == "description" or prop == "og:description") and content.strip() and not self.page_description:
                self.page_description = _clean_description_text(content, max_len=280)
            if prop in {"og:image", "twitter:image"} or name in {"twitter:image", "og:image"}:
                resolved = urljoin(self.base_url, content.strip())
                self._add_candidate(resolved, alt=self.page_description or self.page_title)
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
            alt = attr_map.get("alt") or attr_map.get("title") or ""
            idx = self._add_candidate(resolved, alt=alt, width=w, height=h)
            if self._in_figure and idx is not None:
                self._fig_imgs.append(idx)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "figcaption":
            self._in_figcaption = False
            cap = _clean_description_text("".join(self._figcaption_buf), max_len=360)
            if cap and self._fig_imgs:
                for idx in self._fig_imgs:
                    cur = self.candidates[idx]
                    if not cur.alt_text or len(cap) > len(cur.alt_text):
                        self.candidates[idx] = cur.model_copy(update={"alt_text": cap})
        elif t == "figure":
            self._in_figure = False
            self._in_figcaption = False
            self._fig_imgs = []
            self._figcaption_buf = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.page_title += data
        elif self._in_figcaption:
            self._figcaption_buf.append(data)

    def _add_candidate(
        self,
        url: str,
        *,
        alt: str = "",
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> Optional[int]:
        try:
            clean = validate_image_url(url)
        except ValueError:
            return None
        host = urlparse(self.base_url).netloc or urlparse(clean).netloc
        clean_alt = _clean_description_text(alt, max_len=360)
        clean_title = _clean_description_text(alt, max_len=90) or _clean_description_text(self.page_title, max_len=90) or host
        self.candidates.append(
            ImageMetadata(
                url=clean,
                title=clean_title,
                source_url=self.base_url,
                source_name=host,
                alt_text=clean_alt or self.page_description,
                width=width,
                height=height,
            )
        )
        return len(self.candidates) - 1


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
        max_images: int = 7,
        existing_results: list[dict[str, Any]] | None = None,
        page_urls: list[str] | None = None,
    ) -> list[ImageMetadata]:
        """Retrieve up to `max_images` deduplicated, relevant, attributed ImageMetadata entries."""
        cap = max(0, min(10, int(max_images)))
        if cap == 0:
            return []

        per_query_tokens = [
            _extract_query_tokens([q])
            for q in queries
            if (q or "").strip()
        ]
        per_query_tokens = [(qt, qp) for qt, qp in per_query_tokens if qt]
        scored: list[tuple[float, ImageMetadata]] = []

        def _accept_items(items: list[ImageMetadata], *, base_boost: float = 0.0) -> None:
            if not per_query_tokens:
                return
            for item in items:
                s = max(
                    (_score_relevance(item, qt, qp) for qt, qp in per_query_tokens),
                    default=0.0,
                )
                if s <= 0.0:
                    continue
                # Boost items that carry a meaningful description
                desc_bonus = 0.4 if (item.alt_text and item.alt_text.lower() != item.title.lower()) else 0.0
                scored.append((s + base_boost + desc_bonus, item))

        # Priority 1: Images already available in search results
        if existing_results:
            _accept_items(extract_images_from_search_results(existing_results), base_boost=2.0)

        # Priority 2: Images from explicitly provided web pages (fetched in parallel)
        if page_urls:
            urls_to_fetch = list(page_urls[:4])
            if len(urls_to_fetch) == 1:
                _accept_items(self._fetch_page_images(urls_to_fetch[0], max_per_page=cap), base_boost=1.2)
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=len(urls_to_fetch)) as pool:
                    for imgs in pool.map(lambda u: self._fetch_page_images(u, max_per_page=cap), urls_to_fetch):
                        _accept_items(imgs, base_boost=1.2)

        # Priority 3: Reputable open image APIs in parallel (Wikipedia + Wikimedia + Openverse)
        for query in queries:
            q = " ".join((query or "").split())
            if not q:
                continue
            cur_unique = deduplicate_images([it for _, it in sorted(scored, key=lambda x: x[0], reverse=True)])
            if len(cur_unique) >= cap:
                break
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                f_wiki = pool.submit(self._search_wikipedia, q, cap)
                f_commons = pool.submit(self._search_wikimedia_commons, q, cap)
                f_open = pool.submit(self._search_openverse, q, cap)
                for fut in (f_wiki, f_commons, f_open):
                    try:
                        _accept_items(fut.result())
                    except Exception:
                        pass

        # Priority 4: If APIs yielded fewer than `cap` relevant images (e.g. copyrighted/fictional topics),
        # discover top relevant web pages via Wikipedia opensearch + DuckDuckGo HTML and extract on-topic images.
        cur_unique = deduplicate_images([it for _, it in sorted(scored, key=lambda x: x[0], reverse=True)])
        if len(cur_unique) < cap and queries and self._http_get is _default_http_get:
            for q in queries:
                primary_q = " ".join((q or "").split())
                if not primary_q:
                    continue
                discovered_urls = self._discover_relevant_page_urls(primary_q, max_urls=5)
                if discovered_urls:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(discovered_urls))) as pool:
                        for imgs in pool.map(lambda u: self._fetch_page_images(u, max_per_page=5), discovered_urls):
                            _accept_items(imgs, base_boost=0.6)
                cur_unique = deduplicate_images([it for _, it in sorted(scored, key=lambda x: x[0], reverse=True)])
                if len(cur_unique) >= cap:
                    break

        ranked = [it for _, it in sorted(scored, key=lambda x: x[0], reverse=True)]
        return deduplicate_images(ranked)[:cap]

    def _discover_relevant_page_urls(self, query: str, max_urls: int = 5) -> list[str]:
        """Discover top authoritative page URLs for `query` using Wikipedia opensearch & DDG HTML."""
        urls: list[str] = []

        def _fetch_wiki_opensearch() -> list[str]:
            try:
                resp = self._http_get(
                    "https://en.wikipedia.org/w/api.php",
                    {"action": "opensearch", "search": query, "limit": 4, "namespace": 0, "format": "json"},
                    self._timeout_sec,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if isinstance(data, list) and len(data) >= 4:
                        return [str(u) for u in data[3] if str(u).startswith("http")]
            except Exception:
                pass
            return []

        def _fetch_ddg_urls() -> list[str]:
            try:
                client = AsyncManager.global_instance().http_client(timeout_sec=self._timeout_sec)
                resp = client.get(
                    "https://html.duckduckgo.com/html/",
                    params={"q": query},
                    timeout=self._timeout_sec,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    },
                )
                if resp.status_code != 200:
                    return []
                hrefs = re.findall(r'class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"', resp.text)
                out: list[str] = []
                for raw_href in hrefs:
                    href = html.unescape(raw_href)
                    if href.startswith("//"):
                        href = "https:" + href
                    parsed = urlparse(href)
                    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
                        uddg = parse_qs(parsed.query).get("uddg")
                        if uddg:
                            href = unquote(uddg[0])
                    if href.startswith(("http://", "https://")) and "fandom.com" not in href:
                        out.append(href)
                return out[:max_urls]
            except Exception:
                return []

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fw = pool.submit(_fetch_wiki_opensearch)
            fd = pool.submit(_fetch_ddg_urls)
            for u in fw.result() + fd.result():
                if u not in urls:
                    urls.append(u)
        return urls[:max_urls]

    def _fetch_page_images(self, page_url: str, max_per_page: int = 5) -> list[ImageMetadata]:
        try:
            if self._http_get is _default_http_get:
                client = AsyncManager.global_instance().http_client(timeout_sec=self._timeout_sec)
                resp = client.get(
                    page_url,
                    timeout=self._timeout_sec,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    },
                )
            else:
                resp = self._http_get(page_url, {}, self._timeout_sec)
            if resp.status_code != 200:
                return []
            ctype = resp.headers.get("content-type", "").lower()
            if "html" not in ctype:
                return []
            return extract_images_from_html(resp.text, str(resp.url or page_url))[:max_per_page]
        except Exception:
            return []

    def _search_wikipedia(self, query: str, limit: int = 7) -> list[ImageMetadata]:
        try:
            resp = self._http_get(
                "https://en.wikipedia.org/w/api.php",
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrlimit": max(6, limit * 2),
                    "prop": "pageimages|info|extracts",
                    "inprop": "url",
                    "piprop": "thumbnail",
                    "pithumbsize": 800,
                    "exintro": 1,
                    "explaintext": 1,
                    "exsentences": 3,
                    "exlimit": "max",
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
                extract = _clean_description_text(str(page.get("extract") or ""), max_len=360)
                out.append(
                    ImageMetadata(
                        url=img_url,
                        title=title,
                        source_url=page_url,
                        source_name="Wikipedia",
                        alt_text=extract or title,
                        width=thumb.get("width"),
                        height=thumb.get("height"),
                    )
                )
            return out
        except Exception:
            return []

    def _search_wikimedia_commons(self, query: str, limit: int = 7) -> list[ImageMetadata]:
        try:
            resp = self._http_get(
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrnamespace": 6,
                    "gsrlimit": max(8, limit * 2),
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
                ext = info.get("extmetadata") or {}
                raw_desc = (ext.get("ImageDescription") or {}).get("value") or ""
                clean_desc = _clean_description_text(str(raw_desc), max_len=360)
                desc_url = str(info.get("descriptionurl") or img_url)
                out.append(
                    ImageMetadata(
                        url=img_url,
                        title=clean_title or query,
                        source_url=desc_url,
                        source_name="Wikimedia Commons",
                        alt_text=clean_desc or clean_title or query,
                        content_type=mime,
                        width=info.get("thumbwidth") or info.get("width"),
                        height=info.get("thumbheight") or info.get("height"),
                    )
                )
            return out
        except Exception:
            return []

    def _search_openverse(self, query: str, limit: int = 7) -> list[ImageMetadata]:
        try:
            resp = self._http_get(
                "https://api.openverse.org/v1/images/",
                {"q": query, "page_size": max(6, limit * 2)},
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
                tags = [str(t.get("name") or "") for t in (row.get("tags") or [])[:5] if isinstance(t, dict) and t.get("name")]
                creator = str(row.get("creator") or "").strip()
                desc_parts = [title]
                if creator:
                    desc_parts.append(f"By {creator}")
                if tags:
                    desc_parts.append(f"Tags: {', '.join(tags)}")
                out.append(
                    ImageMetadata(
                        url=img_url,
                        title=title,
                        source_url=src_url,
                        source_name=f"Openverse ({source})",
                        alt_text=_clean_description_text(". ".join(desc_parts), max_len=360),
                        width=row.get("width"),
                        height=row.get("height"),
                    )
                )
            return out
        except Exception:
            return []
