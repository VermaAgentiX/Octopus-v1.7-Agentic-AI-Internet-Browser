"""Lightweight deterministic IntentRouter (<5ms) classifying user queries and HUD categories."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

IntentCategory = Literal[
    "greeting",
    "factual",
    "research",
    "comparison",
    "analytics",
    "technical",
    "system_monitoring",
    "visual",
    "navigation",
    "agent_task",
    "command",
]

ExecutionMode = Literal[
    "direct_answer",
    "web_research",
    "parallel_search_and_llm",
    "technical_analysis",
    "system_telemetry",
    "navigation_search",
    "mcp_delegate",
]

HudCategory = Literal[
    "command",
    "research",
    "analytics",
    "technical",
    "monitoring",
    "image",
    "agent_activity",
    "navigation",
    "voice",
]


LearningIntent = Literal[
    "none",
    "exploratory_briefing",
    "structured_learning",
    "functional_deep_dive",
    "focused_question",
    "visual_retrieval",
    "calculation",
    "code_generation",
    "current_research",
]


@dataclass(frozen=True)
class IntentClassification:
    """Fast classification output guiding execution mode, knowledge planning, and HUD selection."""

    category: IntentCategory
    execution_mode: ExecutionMode
    recommended_huds: list[HudCategory] = field(default_factory=list)
    needs_web_search: bool = False
    needs_images: bool = False
    compact_only: bool = False
    entities: list[str] = field(default_factory=list)
    confidence: float = 0.85
    learning_intent: LearningIntent = "none"
    needs_knowledge_briefing: bool = False
    subject: str = ""


_GREETING_RE = re.compile(
    r"^(?:hi+|hello+|hey+|yo+|good\s+(?:morning|afternoon|evening)|namaste|namaskar|thanks?|thank\s+you|ok(?:ay)?|ping|status|bye)$",
    flags=re.IGNORECASE,
)
_SYSTEM_MON_RE = re.compile(
    r"\b(cpu|ram|memory|gpu|vram|disk|storage|network\s+throughput|system\s+(?:stats|health|monitor|usage|status|metrics|telemetry)|hardware\s+usage|temperature|temp)\b",
    flags=re.IGNORECASE,
)
_NAVIGATION_RE = re.compile(
    r"\b(route|directions?|map|distance\s+between|travel\s+to|how\s+to\s+reach|flight|train|navigate|location\s+of|where\s+is|near\s+me|itinerary|trip\s+to)\b",
    flags=re.IGNORECASE,
)
_COMPARISON_RE = re.compile(
    r"\b(compare|comparison|versus|vs\.?|difference\s+between|better\s+than|pros\s+and\s+cons)\b",
    flags=re.IGNORECASE,
)
_ANALYTICS_RE = re.compile(
    r"\b(chart|graph|plot|statistics|stats|metrics|trend|benchmark|performance\s+report|percentage|breakdown|distribution|time\s+series|revenue|market\s+share|kpi|analyze\s+numbers|numerical)\b",
    flags=re.IGNORECASE,
)
_TECHNICAL_RE = re.compile(
    r"\b(code|python|javascript|typescript|rust|c\+\+|java|sql|bug|debug|stack\s*trace|error|exception|architecture|api|sdk|mcp|fastmcp|protocol|docker|kubernetes|algorithm|function|class|refactor|project\s+analysis|codebase|file\s+tree|diff|git)\b",
    flags=re.IGNORECASE,
)
_RESEARCH_RE = re.compile(
    r"\b(research|latest|news|developments|papers|study|investigate|deep\s+dive|overview\s+of|history\s+of|timeline|trends|state\s+of|explain\s+how|what\s+are\s+the\s+latest)\b",
    flags=re.IGNORECASE,
)
_VISUAL_RE = re.compile(
    r"\b(image|images|photo|photos|picture|pictures|gallery|look\s+like|appearance|landmark|monument|tower|palace|portrait|who\s+is|show\s+me)\b",
    flags=re.IGNORECASE,
)
_AGENT_TASK_RE = re.compile(
    r"\b(run\s+tool|execute|automate|workflow|mcp|multi[- ]step|agent\s+task|analyze\s+this\s+project|audit)\b",
    flags=re.IGNORECASE,
)
_SIMPLE_FACTUAL_RE = re.compile(
    r"^(?:what\s+is|who\s+invented|when\s+was|define|capital\s+of|meaning\s+of|convert|calculate)\b",
    flags=re.IGNORECASE,
)
_FOCUSED_FACTUAL_RE = re.compile(
    r"(?:\b(?:formula\s+for|equation\s+for|calculate|compute|convert|capital\s+of|who\s+invented|when\s+was|what\s+year|how\s+many|how\s+much|price\s+of|weather|today|current|score|definition\s+of|meaning\s+of|in\s+one\s+(?:line|sentence)|briefly|units?\s+of)\b|^\s*(?:what\s+is\s+)?\d[\d\s+\-*/^().]*$)",
    flags=re.IGNORECASE,
)
_EXPLORATORY_SUBJECT_RE = re.compile(
    r"^(?:what\s+(?:is|are)\s+(?:an?\s+|the\s+)?|tell\s+me\s+(?:all\s+)?about\s+|give\s+me\s+an?\s+overview\s+of\s+|overview\s+of\s+|introduction\s+to\s+|intro\s+to\s+|explain\s+the\s+concept\s+of\s+)(.+?)\s*[?.!]*$",
    flags=re.IGNORECASE,
)
_STRUCTURED_LEARNING_RE = re.compile(
    r"^(?:teach\s+me(?:\s+about)?|help\s+me\s+(?:understand|learn)|i\s+want\s+to\s+learn(?:\s+about)?|learn\s+about|guide\s+me\s+through|walk\s+me\s+through)\s+(.+?)\s*[?.!]*$",
    flags=re.IGNORECASE,
)
_FUNCTIONAL_EXPLAIN_RE = re.compile(
    r"^(?:explain\s+how|how\s+does|how\s+do|working\s+of|working\s+principle\s+of)\s+(.+?)(?:\s+works?)?\s*[?.!]*$",
    flags=re.IGNORECASE,
)
_CODE_GEN_RE = re.compile(
    r"\b(?:write|implement|generate|create|build|fix|debug|refactor)\b.*\b(?:code|script|function|class|python|javascript|typescript|sql|program|snippet)\b",
    flags=re.IGNORECASE,
)
_VS_SPLIT_RE = re.compile(
    r"(?:compare\s+)?(.+?)\s+(?:vs\.?|versus|and)\s+(.+?)(?:\?|$)",
    flags=re.IGNORECASE,
)


def _extract_entities(query: str) -> list[str]:
    m = _VS_SPLIT_RE.search(query)
    if m:
        left = re.sub(r"^(?:the\s+difference\s+between|compare)\s+", "", m.group(1), flags=re.IGNORECASE).strip(" ?.,:")
        right = m.group(2).strip(" ?.,:")
        return [x for x in (left[:60], right[:60]) if x]
    return []


def _extract_subject(query: str) -> str:
    q = " ".join((query or "").split()).strip(" ?.!:,")
    for pat in (_STRUCTURED_LEARNING_RE, _FUNCTIONAL_EXPLAIN_RE, _EXPLORATORY_SUBJECT_RE):
        m = pat.match(q)
        if m:
            subj = m.group(1).strip(" ?.!:,")
            subj = re.sub(r"^(?:an?|the)\s+", "", subj, flags=re.IGNORECASE).strip()
            if subj:
                return subj[:120]
    m_formula = re.search(r"(?:formula|equation)\s+(?:for|of)\s+(.+)$", q, flags=re.IGNORECASE)
    if m_formula:
        return m_formula.group(1).strip(" ?.!:,")[:120]
    return q[:120]


class IntentRouter:
    """Fast sub-millisecond intent and HUD-category classifier."""

    def classify(self, query: str) -> IntentClassification:
        q = " ".join((query or "").split()).strip()
        if not q:
            return IntentClassification(
                category="command",
                execution_mode="direct_answer",
                recommended_huds=["command"],
                compact_only=True,
                confidence=1.0,
            )

        if _GREETING_RE.match(q):
            return IntentClassification(
                category="greeting",
                execution_mode="direct_answer",
                recommended_huds=["command"],
                compact_only=True,
                confidence=0.98,
            )

        entities = _extract_entities(q)
        subject = _extract_subject(q)

        # System monitoring queries (CPU/RAM/GPU/Disk/Network/Health)
        if _SYSTEM_MON_RE.search(q) and not _COMPARISON_RE.search(q):
            return IntentClassification(
                category="system_monitoring",
                execution_mode="system_telemetry",
                recommended_huds=["monitoring"],
                needs_web_search=False,
                needs_images=False,
                compact_only=False,
                entities=entities,
                confidence=0.92,
                learning_intent="focused_question",
                subject=subject,
            )

        # Navigation / Geography / Travel
        if _NAVIGATION_RE.search(q):
            return IntentClassification(
                category="navigation",
                execution_mode="navigation_search",
                recommended_huds=["navigation", "research"],
                needs_web_search=True,
                needs_images=True,
                compact_only=False,
                entities=entities,
                confidence=0.88,
                learning_intent="focused_question",
                subject=subject,
            )

        # Product / Tech / Entity Comparisons (often combine Research + Analytics + Visuals)
        if _COMPARISON_RE.search(q):
            is_code_cmp = bool(_TECHNICAL_RE.search(q)) and not any(
                w in q.lower() for w in ("gpu", "rtx", "cpu", "phone", "laptop", "car", "model", "framework", "motor")
            )
            huds: list[HudCategory] = ["technical"] if is_code_cmp else ["research", "analytics"]
            if not is_code_cmp and not _TECHNICAL_RE.search(q):
                huds.append("image")
            return IntentClassification(
                category="comparison",
                execution_mode="parallel_search_and_llm" if not is_code_cmp else "technical_analysis",
                recommended_huds=huds,
                needs_web_search=not is_code_cmp,
                needs_images=not is_code_cmp,
                compact_only=False,
                entities=entities,
                confidence=0.90,
                learning_intent="focused_question",
                subject=subject,
            )

        # Explicit visual / image retrieval (prioritized before broad checks)
        if _VISUAL_RE.search(q) and not _RESEARCH_RE.search(q):
            return IntentClassification(
                category="visual",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["image", "command"],
                needs_web_search=False,
                needs_images=True,
                compact_only=False,
                entities=entities,
                confidence=0.88,
                learning_intent="visual_retrieval",
                needs_knowledge_briefing=False,
                subject=subject,
            )

        # Focused calculation / direct formula / narrow factual lookup (Phase 10: no multi-HUD briefing)
        if _FOCUSED_FACTUAL_RE.search(q) and not _STRUCTURED_LEARNING_RE.match(q):
            is_calc = any(w in q.lower() for w in ("calculate", "compute", "convert", "formula", "equation"))
            return IntentClassification(
                category="factual",
                execution_mode="direct_answer",
                recommended_huds=["command"],
                needs_web_search=any(k in q.lower() for k in ("today", "current", "price", "weather", "latest", "score")),
                needs_images=False,
                compact_only=True,
                entities=entities,
                confidence=0.90,
                learning_intent="calculation" if is_calc else "focused_question",
                needs_knowledge_briefing=False,
                subject=subject,
            )

        # Code generation / debugging / explicit technical engineering queries
        if _CODE_GEN_RE.search(q) or (_TECHNICAL_RE.search(q) and not _EXPLORATORY_SUBJECT_RE.match(q) and not _STRUCTURED_LEARNING_RE.match(q)):
            needs_web = any(k in q.lower() for k in ("latest", "release", "changelog", "docs"))
            huds = ["technical", "agent_activity"] if _AGENT_TASK_RE.search(q) else ["technical"]
            return IntentClassification(
                category="technical",
                execution_mode="technical_analysis",
                recommended_huds=huds,
                needs_web_search=needs_web,
                needs_images=False,
                compact_only=False,
                entities=entities,
                confidence=0.89,
                learning_intent="code_generation" if _CODE_GEN_RE.search(q) else (
                    "functional_deep_dive" if _FUNCTIONAL_EXPLAIN_RE.match(q) else "focused_question"
                ),
                needs_knowledge_briefing=False,
                subject=subject,
            )

        # Numerical / Quantitative Analytics
        if _ANALYTICS_RE.search(q):
            return IntentClassification(
                category="analytics",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["analytics", "research"],
                needs_web_search=any(k in q.lower() for k in ("latest", "market", "benchmark", "2024", "2025", "2026")),
                needs_images=False,
                compact_only=False,
                entities=entities,
                confidence=0.88,
                learning_intent="focused_question",
                subject=subject,
            )

        # Structured learning ("Teach me ...", "Help me understand ...") -> Contextual Knowledge Briefing
        if _STRUCTURED_LEARNING_RE.match(q):
            return IntentClassification(
                category="research",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["research", "technical", "analytics"],
                needs_web_search=True,
                needs_images=True,
                compact_only=False,
                entities=entities,
                confidence=0.93,
                learning_intent="structured_learning",
                needs_knowledge_briefing=True,
                subject=subject,
            )

        # Detailed functional explanation ("Explain how a DC motor works")
        if _FUNCTIONAL_EXPLAIN_RE.match(q):
            return IntentClassification(
                category="research",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["research", "technical"],
                needs_web_search=True,
                needs_images=False,
                compact_only=False,
                entities=entities,
                confidence=0.89,
                learning_intent="functional_deep_dive",
                needs_knowledge_briefing=False,
                subject=subject,
            )

        # Broad exploratory subject inquiry ("What is a DC motor?", "What is a tree?", etc.)
        if _EXPLORATORY_SUBJECT_RE.match(q) and not any(
            k in q.lower() for k in ("latest", "news", "today", "current", "recent")
        ):
            return IntentClassification(
                category="research",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["research", "technical", "analytics", "image"],
                needs_web_search=True,
                needs_images=True,
                compact_only=False,
                entities=entities,
                confidence=0.92,
                learning_intent="exploratory_briefing",
                needs_knowledge_briefing=True,
                subject=subject,
            )

        # Deep Research / News / Investigation ("What is the latest motor technology?")
        if _RESEARCH_RE.search(q):
            is_current = any(k in q.lower() for k in ("latest", "news", "recent", "2025", "2026", "trends"))
            return IntentClassification(
                category="research",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["research", "image"],
                needs_web_search=True,
                needs_images=True,
                compact_only=False,
                entities=entities,
                confidence=0.90,
                learning_intent="current_research" if is_current else "focused_question",
                needs_knowledge_briefing=False,
                subject=subject,
            )

        # Multi-step Agent / Tool task
        if _AGENT_TASK_RE.search(q):
            return IntentClassification(
                category="agent_task",
                execution_mode="parallel_search_and_llm",
                recommended_huds=["agent_activity", "command"],
                needs_web_search=False,
                needs_images=False,
                compact_only=False,
                entities=entities,
                confidence=0.84,
                learning_intent="focused_question",
                subject=subject,
            )

        # Short factual question -> compact Command HUD + optional web lookup if needed
        if _SIMPLE_FACTUAL_RE.match(q) and len(q.split()) <= 10:
            return IntentClassification(
                category="factual",
                execution_mode="direct_answer",
                recommended_huds=["command"],
                needs_web_search=any(k in q.lower() for k in ("today", "current", "price", "weather", "latest", "score")),
                needs_images=False,
                compact_only=True,
                entities=entities,
                confidence=0.82,
                learning_intent="focused_question",
                subject=subject,
            )

        # Default balanced research/command
        return IntentClassification(
            category="research" if len(q.split()) > 6 else "factual",
            execution_mode="parallel_search_and_llm" if len(q.split()) > 6 else "direct_answer",
            recommended_huds=["research"] if len(q.split()) > 6 else ["command"],
            needs_web_search=len(q.split()) > 6,
            needs_images=False,
            compact_only=len(q.split()) <= 6,
            entities=entities,
            confidence=0.75,
            learning_intent="focused_question",
            subject=subject,
        )
