"""Context-aware Visual Decision Engine determining when images genuinely aid comprehension."""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Literal, Optional

from pydantic import BaseModel, Field

VisualCategory = Literal[
    "none",
    "product",
    "landmark",
    "person",
    "diagram",
    "scientific",
    "chart",
    "location",
    "general",
]


class VisualContext(BaseModel):
    """Structured decision output controlling whether and what visuals to retrieve."""

    should_show_images: bool = False
    visual_type: VisualCategory = "none"
    reason: str = ""
    search_queries: list[str] = Field(default_factory=list)
    max_images: int = Field(default=7, ge=0, le=10)


_PURE_CODE_TEXT_RE = re.compile(
    r"\b("
    r"difference between|vs\.?|syntax|compile error|typeerror|valueerror|traceback|"
    r"recursion|polymorphism|encapsulation|closure|decorator|async\s+await|"
    r"list\s+and\s+tuple|tuple\s+and\s+list|dictionary|hashmap|sql\s+join|"
    r"big\s*o|time\s+complexity|refactor|unit\s+test|regex|regular\s+expression"
    r")\b",
    flags=re.IGNORECASE,
)
_EXPLICIT_VISUAL_RE = re.compile(
    r"\b(photo|photos|picture|pictures|image|images|diagram|architecture|flowchart|illustration|visual|look\s+like|appearance|show\s+me)\b",
    flags=re.IGNORECASE,
)
_DIAGRAM_CONCEPT_RE = re.compile(
    r"\b(transformer|attention\s+mechanism|neural\s+network|cnn|rnn|lstm|diffusion\s+model|"
    r"tcp\/ip|http\s+handshake|kubernetes|microservices|compiler|pipeline|architecture|how\s+.+\s+works)\b",
    flags=re.IGNORECASE,
)
_PRODUCT_RE = re.compile(
    r"\b(rtx\s*\d+|gtx\s*\d+|radeon|rx\s*\d+|gpu|graphics\s+card|cpu|processor|ryzen|intel\s+core|"
    r"iphone|ipad|macbook|pixel\s*\d+|galaxy\s*s\d+|oneplus|oppo|coloros|laptop|smartphone|"
    r"3d\s+printer|drone|camera|headphone|earbuds|monitor|keyboard|tesla|car|robot)\b",
    flags=re.IGNORECASE,
)
_LANDMARK_RE = re.compile(
    r"\b(eiffel\s+tower|taj\s+mahal|statue\s+of\s+liberty|colosseum|great\s+wall|"
    r"mount\s+everest|machu\s+picchu|pyramids|golden\s+gate|burj\s+khalifa|"
    r"bhopal|paris|tokyo|london|temple|palace|fort|monument|cathedral|museum|waterfall|canyon)\b",
    flags=re.IGNORECASE,
)
_PERSON_RE = re.compile(
    r"\b(who\s+is|biography|albert\s+einstein|alan\s+turing|ada\s+lovelace|nikola\s+tesla|"
    r"marie\s+curie|isaac\s+newton|stephen\s+hawking|elon\s+musk|jensen\s+huang|"
    r"sam\s+altman|sundar\s+pichai|satya\s+nadella|apj\s+abdul\s+kalam|cv\s+raman)\b",
    flags=re.IGNORECASE,
)
_SCIENTIFIC_RE = re.compile(
    r"\b(solar\s+system|black\s+hole|nebula|galaxy|dna|rna|chromosome|mitochondria|"
    r"human\s+heart|brain\s+anatomy|volcano|tectonic|photosynthesis|molecule|periodic\s+table)\b",
    flags=re.IGNORECASE,
)
_TRIVIAL_CHAT_RE = re.compile(
    r"^(?:hi+|hello+|hey+|yo+|sup|ok(?:ay)?|thanks?|thank\s+you|test(?:ing)?|ping)$",
    flags=re.IGNORECASE,
)
_LEADING_FILLER_RE = re.compile(
    r"^(?:explain|tell\s+me\s+about|what\s+is|what\s+are|who\s+is|show\s+me|describe|how\s+does|how\s+do|find)\s+",
    flags=re.IGNORECASE,
)
_HUD_PREFIX_NOISE_RE = re.compile(
    r"^(?:j\.?\s*a\.?\s*r\.?\s*v\.?\s*i\.?\s*s\.?|jarvis|vision|agent|hud|command|info|information|research|summary|dossier)$",
    flags=re.IGNORECASE,
)
_HUD_SUFFIX_NOISE_RE = re.compile(
    r"\b(?:master\s+dossier|dossier|overview|summary|briefing|knowledge\s+graph|comparison|profile|architecture\s+map|neural\s+graph|live\s+cutaway|animation)\b",
    flags=re.IGNORECASE,
)
_CORRECTION_RE = re.compile(
    r"(?:thinking\s+of|did\s+you\s+mean|mean|referring\s+to|likely|probably)\s+\*{0,2}([A-Z][A-Za-z0-9.'-]+(?:\s+[A-Z][A-Za-z0-9.'-]+){0,3})\*{0,2}",
)
_LEADING_BOLD_ENTITY_RE = re.compile(
    r"^\s*(?:[^\n*]{0,50}?\*\*([A-Z][A-Za-z0-9.'-]+(?:\s+[A-Z][A-Za-z0-9.'-]+){0,3})\*\*)"
)


def _clean_query_phrase(text: str) -> str:
    raw = " ".join((text or "").split())
    # Strip HUD prefix/subheader segments like "J.A.R.V.I.S. // who is john fabreau" or "VICTOR VON DOOM // MASTER DOSSIER"
    if "//" in raw:
        parts = [p.strip() for p in raw.split("//") if p.strip()]
        kept = [
            p
            for p in parts
            if not _HUD_PREFIX_NOISE_RE.match(p.strip(" -:|"))
            and _HUD_SUFFIX_NOISE_RE.sub("", p).strip(" -:|")
        ]
        raw = kept[0] if kept else parts[-1]
    cleaned = raw.strip(" ?!.,:-")
    cleaned = _LEADING_FILLER_RE.sub("", cleaned).strip(" ?!.,:-")
    cleaned = _HUD_SUFFIX_NOISE_RE.sub("", cleaned)
    cleaned = " ".join(cleaned.split()).strip(" ?!.,:-")
    return cleaned[:100]


def _extract_corrected_subject(topic: str, final_response: str, entities: list[str]) -> str | None:
    """Extract an explicitly corrected or primary proper-noun subject from the response/entities."""
    text = (final_response or "").strip()
    topic_norm = " ".join(re.findall(r"[a-z0-9]+", (topic or "").lower()))
    candidates: list[str] = []
    if text:
        m = _CORRECTION_RE.search(text[:300])
        if m:
            candidates.append(m.group(1).strip())
        m2 = _LEADING_BOLD_ENTITY_RE.match(text[:240])
        if m2:
            candidates.append(m2.group(1).strip())
    for ent in entities or []:
        s = (ent or "").strip()
        if 3 <= len(s) <= 50:
            candidates.append(s)
    for cand in candidates:
        cand_norm = " ".join(re.findall(r"[a-z0-9]+", cand.lower()))
        if cand_norm and cand_norm != topic_norm and not _HUD_PREFIX_NOISE_RE.match(cand):
            return cand
    return None


class VisualDecisionEngine:
    """Determines whether visual content improves understanding for a given request."""

    def __init__(
        self,
        llm_decider: Optional[Callable[[dict[str, Any]], Any]] = None,
    ) -> None:
        self._llm_decider = llm_decider

    def set_llm_decider(
        self, fn: Optional[Callable[[dict[str, Any]], Any]]
    ) -> None:
        self._llm_decider = fn

    def decide(
        self,
        user_request: str,
        *,
        task_context: dict[str, Any] | None = None,
        entities: list[str] | None = None,
        search_results: list[dict[str, Any]] | None = None,
        web_content: str = "",
        final_response: str = "",
        max_images: int = 7,
    ) -> VisualContext:
        """Evaluate request, context, and results to return a validated VisualContext."""
        cap = max(0, min(10, int(max_images)))
        if cap == 0:
            return VisualContext(
                should_show_images=False,
                visual_type="none",
                reason="Maximum images configured to 0.",
                max_images=0,
            )

        decision_input = {
            "user_request": user_request,
            "task_context": task_context or {},
            "entities": entities or [],
            "search_results_count": len(search_results or []),
            "web_content_preview": (web_content or "")[:400],
            "final_response_preview": (final_response or "")[:400],
            "max_images": cap,
        }

        if self._llm_decider is not None:
            try:
                raw = self._llm_decider(decision_input)
                if isinstance(raw, str):
                    raw = json.loads(raw)
                if isinstance(raw, dict):
                    parsed = VisualContext.model_validate(raw)
                    parsed.max_images = min(cap, parsed.max_images) if parsed.should_show_images else 0
                    if not parsed.should_show_images:
                        parsed.search_queries = []
                        parsed.visual_type = "none"
                    return parsed
            except Exception:
                pass

        return self._heuristic_decide(
            user_request=user_request,
            entities=entities or [],
            search_results=search_results or [],
            final_response=final_response,
            max_images=cap,
        )

    def _heuristic_decide(
        self,
        *,
        user_request: str,
        entities: list[str],
        search_results: list[dict[str, Any]],
        final_response: str,
        max_images: int,
    ) -> VisualContext:
        req = " ".join((user_request or "").split())
        combined = " ".join(
            [
                req,
                " ".join(entities),
                " ".join(str(r.get("title") or "") for r in search_results[:5]),
                (final_response or "")[:240],
            ]
        )
        explicit_visual = bool(_EXPLICIT_VISUAL_RE.search(req))
        pure_code_text = bool(_PURE_CODE_TEXT_RE.search(req))
        topic = _clean_query_phrase(req)
        corrected = _extract_corrected_subject(topic, final_response, entities)

        def _queries_for(primary_q: str) -> list[str]:
            qs = [primary_q]
            if corrected and corrected.lower() not in primary_q.lower():
                qs.append(corrected)
            return qs

        # Pure textual/programming comparisons or trivial greetings without an explicit visual request
        if _TRIVIAL_CHAT_RE.match(req):
            return VisualContext(
                should_show_images=False,
                visual_type="none",
                reason="Trivial greeting or status ping does not need image search.",
                search_queries=[],
                max_images=0,
            )

        if pure_code_text and not explicit_visual and not _PRODUCT_RE.search(req) and not _LANDMARK_RE.search(req):
            return VisualContext(
                should_show_images=False,
                visual_type="none",
                reason="Textual or programming comparison is clearer without unnecessary images.",
                search_queries=[],
                max_images=0,
            )

        # 1. Products / Hardware
        if _PRODUCT_RE.search(req) or (_PRODUCT_RE.search(combined) and explicit_visual):
            q = topic or "hardware product"
            if "rtx" in q.lower() or "gpu" in q.lower():
                q = f"{q} graphics card"
            return VisualContext(
                should_show_images=True,
                visual_type="product",
                reason="Product or hardware request benefits from real product imagery.",
                search_queries=[q],
                max_images=max_images,
            )

        # 2. Landmarks / Places
        if _LANDMARK_RE.search(req) or (_LANDMARK_RE.search(combined) and not pure_code_text):
            q = topic or (entities[0] if entities else "landmark")
            return VisualContext(
                should_show_images=True,
                visual_type="landmark",
                reason="Landmark or geographic topic benefits from photographic context.",
                search_queries=[q],
                max_images=max_images,
            )

        # 3. Famous / Historical Persons
        if _PERSON_RE.search(req):
            q = topic or (entities[0] if entities else "portrait")
            return VisualContext(
                should_show_images=True,
                visual_type="person",
                reason="Biographical or public-figure research benefits from portrait imagery.",
                search_queries=_queries_for(q),
                max_images=max_images,
            )

        # 4. Technical Architecture / Diagrams
        if _DIAGRAM_CONCEPT_RE.search(req):
            q = topic
            if "diagram" not in q.lower() and "architecture" not in q.lower():
                q = f"{q} architecture diagram"
            return VisualContext(
                should_show_images=True,
                visual_type="diagram",
                reason="System or neural architecture explanation benefits from a visual diagram.",
                search_queries=_queries_for(q),
                max_images=max_images,
            )

        # 5. Scientific / Natural Phenomena
        if _SCIENTIFIC_RE.search(req):
            return VisualContext(
                should_show_images=True,
                visual_type="scientific",
                reason="Scientific concept benefits from illustrative visual reference.",
                search_queries=_queries_for(topic or "science diagram"),
                max_images=max_images,
            )

        # 6. Explicit user request for photos/images/visuals
        if explicit_visual and topic:
            return VisualContext(
                should_show_images=True,
                visual_type="general",
                reason="User explicitly requested visual reference material.",
                search_queries=_queries_for(topic),
                max_images=max_images,
            )

        # 7. Default for general non-code topics so VISION HUDs always include rich visual context
        if topic and len(topic) >= 3:
            return VisualContext(
                should_show_images=True,
                visual_type="general",
                reason="Topic benefits from contextual visual reference imagery inside VISION HUDs.",
                search_queries=_queries_for(topic),
                max_images=max_images,
            )

        return VisualContext(
            should_show_images=False,
            visual_type="none",
            reason="Request is best answered concisely in text/HUD data without extra images.",
            search_queries=[],
            max_images=0,
        )
