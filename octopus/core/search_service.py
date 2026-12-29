"""Fast, deduplicated, cached parallel web search & snippet retrieval service."""

from __future__ import annotations

import concurrent.futures
import html
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, unquote, urlparse

from octopus.core.async_manager import AsyncManager


@dataclass
class SearchSourceItem:
    """Normalized attributed search result item."""

    title: str
    url: str
    snippet: str = ""
    source: str = ""
    credibility: str = "web"  # official | encyclopedia | news | web
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "credibility": self.credibility,
            "verified": self.verified,
        }


@dataclass
class SearchResponse:
    """Structured search outcome with cache/timing/error metadata."""

    query: str
    results: list[SearchSourceItem] = field(default_factory=list)
    from_cache: bool = False
    deduplicated_inflight: bool = False
    elapsed_ms: float = 0.0
    error: Optional[str] = None


_DDG_LINK_RE = re.compile(
    r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_DDG_SNIPPET_RE = re.compile(
    r'<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>|<div[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</div>',
    flags=re.IGNORECASE | re.DOTALL,
)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _clean_html_text(raw: str) -> str:
    txt = _TAG_STRIP_RE.sub("", raw or "")
    return " ".join(html.unescape(txt).split())


def _resolve_ddg_href(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg:
            return unquote(uddg[0])
    return href


def _credibility_for_domain(domain: str) -> tuple[str, bool]:
    d = (domain or "").lower()
    if any(d.endswith(sfx) for sfx in (".gov", ".edu", ".org")):
        return ("official", True)
    if "wikipedia.org" in d or "britannica.com" in d:
        return ("encyclopedia", True)
    if any(k in d for k in ("arxiv.org", "github.com", "python.org", "nvidia.com", "microsoft.com", "google.com", "amd.com")):
        return ("official", True)
    return ("web", False)


SearchProviderFn = Callable[[str, int, float], list[SearchSourceItem]]


class SearchService:
    """Parallel, cached, deduplicated web search service using pooled HTTP connections."""

    def __init__(
        self,
        *,
        async_manager: Optional[AsyncManager] = None,
        cache_ttl_sec: float = 180.0,
        timeout_sec: float = 6.0,
        provider_fn: Optional[SearchProviderFn] = None,
    ) -> None:
        self._async = async_manager or AsyncManager.global_instance()
        self._cache_ttl = max(10.0, float(cache_ttl_sec))
        self._timeout_sec = max(1.5, float(timeout_sec))
        self._provider_fn = provider_fn

        self._lock = threading.RLock()
        self._cache: dict[str, tuple[float, list[SearchSourceItem]]] = {}
        self._inflight: dict[str, concurrent.futures.Future[SearchResponse]] = {}

    @staticmethod
    def _normalize_key(query: str, max_results: int) -> str:
        norm = " ".join((query or "").lower().split())
        return f"{norm}::{max_results}"

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def search(self, query: str, *, max_results: int = 6) -> SearchResponse:
        """Execute a cached, inflight-deduplicated search across parallel open sources."""
        cleaned = " ".join((query or "").split()).strip()
        if not cleaned:
            return SearchResponse(query="")

        cap = max(1, min(12, int(max_results)))
        key = self._normalize_key(cleaned, cap)
        now = time.monotonic()

        with self._lock:
            cached = self._cache.get(key)
            if cached is not None and (now - cached[0]) < self._cache_ttl:
                return SearchResponse(
                    query=cleaned,
                    results=list(cached[1]),
                    from_cache=True,
                    elapsed_ms=0.1,
                )
            existing_fut = self._inflight.get(key)
            if existing_fut is not None:
                is_owner = False
            else:
                existing_fut = concurrent.futures.Future()
                self._inflight[key] = existing_fut
                is_owner = True

        if not is_owner:
            res = existing_fut.result(timeout=self._timeout_sec + 2.0)
            return SearchResponse(
                query=res.query,
                results=list(res.results),
                from_cache=res.from_cache,
                deduplicated_inflight=True,
                elapsed_ms=res.elapsed_ms,
                error=res.error,
            )

        t0 = time.perf_counter()
        try:
            if self._provider_fn is not None:
                items = self._provider_fn(cleaned, cap, self._timeout_sec)
                err = None
            else:
                items, err = self._run_parallel_sources(cleaned, cap)

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            resp = SearchResponse(
                query=cleaned,
                results=items[:cap],
                from_cache=False,
                elapsed_ms=elapsed_ms,
                error=err if not items else None,
            )
            if items:
                with self._lock:
                    self._cache[key] = (time.monotonic(), list(items[:cap]))
                    if len(self._cache) > 128:
                        oldest = min(self._cache.items(), key=lambda kv: kv[1][0])[0]
                        self._cache.pop(oldest, None)
            existing_fut.set_result(resp)
            return resp
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            resp = SearchResponse(query=cleaned, results=[], elapsed_ms=elapsed_ms, error=str(exc))
            existing_fut.set_result(resp)
            return resp
        finally:
            with self._lock:
                self._inflight.pop(key, None)

    def _run_parallel_sources(
        self, query: str, cap: int
    ) -> tuple[list[SearchSourceItem], Optional[str]]:
        errors: list[str] = []
        collected: list[SearchSourceItem] = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_ddg = pool.submit(self._search_ddg_html, query, cap)
            f_wiki = pool.submit(self._search_wikipedia_opensearch, query, min(4, cap))
            for fut in (f_ddg, f_wiki):
                try:
                    collected.extend(fut.result())
                except Exception as exc:
                    errors.append(str(exc))

        # Deduplicate by normalized URL
        seen_urls: set[str] = set()
        deduped: list[SearchSourceItem] = []
        for item in collected:
            norm_url = item.url.rstrip("/").lower()
            if norm_url in seen_urls or not item.url.startswith(("http://", "https://")):
                continue
            seen_urls.add(norm_url)
            deduped.append(item)

        err_msg = "; ".join(errors) if (errors and not deduped) else None
        return deduped[:cap], err_msg

    def _search_ddg_html(self, query: str, cap: int) -> list[SearchSourceItem]:
        client = self._async.http_client(timeout_sec=self._timeout_sec)
        resp = client.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            timeout=self._timeout_sec,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"DuckDuckGo HTTP {resp.status_code}")

        body = resp.text
        links = _DDG_LINK_RE.findall(body)
        snippets = _DDG_SNIPPET_RE.findall(body)
        out: list[SearchSourceItem] = []
        for idx, (raw_href, raw_title) in enumerate(links[: cap * 2]):
            url = _resolve_ddg_href(raw_href)
            if not url.startswith(("http://", "https://")):
                continue
            title = _clean_html_text(raw_title)
            if not title:
                continue
            snip_pair = snippets[idx] if idx < len(snippets) else ("", "")
            snippet = _clean_html_text(snip_pair[0] or snip_pair[1])
            domain = urlparse(url).netloc.replace("www.", "")
            cred, verified = _credibility_for_domain(domain)
            out.append(
                SearchSourceItem(
                    title=title,
                    url=url,
                    snippet=snippet,
                    source=domain,
                    credibility=cred,
                    verified=verified,
                )
            )
            if len(out) >= cap:
                break
        return out

    def _search_wikipedia_opensearch(self, query: str, cap: int) -> list[SearchSourceItem]:
        client = self._async.http_client(timeout_sec=self._timeout_sec)
        resp = client.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "opensearch",
                "search": query,
                "limit": cap,
                "namespace": 0,
                "format": "json",
            },
            timeout=self._timeout_sec,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Wikipedia HTTP {resp.status_code}")
        data = resp.json()
        if not isinstance(data, list) or len(data) < 4:
            return []
        titles, descs, urls = data[1], data[2], data[3]
        out: list[SearchSourceItem] = []
        for t, d, u in zip(titles, descs, urls):
            if not str(u).startswith("http"):
                continue
            out.append(
                SearchSourceItem(
                    title=str(t),
                    url=str(u),
                    snippet=str(d or ""),
                    source="en.wikipedia.org",
                    credibility="encyclopedia",
                    verified=True,
                )
            )
        return out
