"""Context-aware speech preparation layer for VISION JARVIS voice intelligence."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

_COT_BLOCK_RE = re.compile(
    r"<(think|thought|reasoning|internal|scratchpad)\b[^>]*>.*?</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)
_COT_LINE_RE = re.compile(
    r"^\s*(thought|reasoning|chain[- ]of[- ]thought|internal(?:\s+note)?|scratchpad)\s*:.*$",
    flags=re.IGNORECASE | re.MULTILINE,
)
_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)]+)\)")
_URL_RE = re.compile(r"https?://\S+")
_VIZ_ID_BRACKET_RE = re.compile(r"\[viz-[a-z0-9_-]+\]", flags=re.IGNORECASE)
_SYMBOL_DECOR_RE = re.compile(r"[◈●⋮⋮▸▾×►▶◀★☆]+")
_MD_FORMAT_RE = re.compile(r"[`*~]+")
_UNDERSCORE_SEP_RE = re.compile(r"_+")
_HEADING_PREFIX_RE = re.compile(r"(?m)^\s{0,3}#{1,6}\s*")
_BULLET_PREFIX_RE = re.compile(r"(?m)^\s*[-•+]\s+")
_SLASH_SEP_RE = re.compile(r"\s*//\s*")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

# Unambiguously Hindi / Romanized Hinglish tokens (avoiding English collisions like "is", "me", "in", "to")
_HINGLISH_MARKERS = frozenset(
    {
        "aaj",
        "ab",
        "abhi",
        "achha",
        "apna",
        "apne",
        "aur",
        "baare",
        "bare",
        "bata",
        "bataiye",
        "batao",
        "bataye",
        "btao",
        "bharat",
        "bhi",
        "bolo",
        "chahiye",
        "chalta",
        "chalti",
        "dekho",
        "dhundo",
        "dikhao",
        "dikhaye",
        "ek",
        "hai",
        "hain",
        "hindi",
        "hoon",
        "hota",
        "hote",
        "hoti",
        "hum",
        "humko",
        "iska",
        "iskaa",
        "iske",
        "iski",
        "jaankari",
        "jaise",
        "janana",
        "jankari",
        "janna",
        "ka",
        "kahan",
        "kaisa",
        "kaise",
        "kaisi",
        "kal",
        "karna",
        "karne",
        "karo",
        "karte",
        "kaun",
        "ke",
        "khabar",
        "khabrein",
        "khabren",
        "khojo",
        "ki",
        "kijiye",
        "kitna",
        "ko",
        "kuch",
        "kya",
        "kyon",
        "kyu",
        "kyuki",
        "kyunki",
        "lekin",
        "liye",
        "matlab",
        "mausam",
        "mein",
        "mera",
        "mere",
        "meri",
        "mujhe",
        "nahi",
        "nahin",
        "namaste",
        "namaskar",
        "pura",
        "puri",
        "sab",
        "samachar",
        "samjha",
        "samjhao",
        "samjhaye",
        "samjho",
        "sb",
        "smjhao",
        "smjho",
        "suno",
        "taaza",
        "tarah",
        "tareeka",
        "tarika",
        "taza",
        "toh",
        "tum",
        "tumhara",
        "uska",
        "uske",
        "uski",
        "wala",
        "wale",
        "wali",
        "woh",
        "yahan",
        "yeh",
    }
)
_STRONG_HINGLISH_MARKERS = frozenset(
    {
        "baare",
        "bataiye",
        "batao",
        "bataye",
        "btao",
        "dikhao",
        "dikhaye",
        "hindi",
        "jaankari",
        "jankari",
        "khabar",
        "khabrein",
        "khabren",
        "kyuki",
        "kyunki",
        "mujhe",
        "namaste",
        "namaskar",
        "samachar",
        "samjhao",
        "samjhaye",
        "smjhao",
        "smjho",
        "taaza",
        "taza",
    }
)


def detect_speech_language(text: str) -> str:
    """Detect whether `text` is Hindi/Hinglish ('hi') or English ('en')."""
    if not text or not text.strip():
        return "en"
    if _DEVANAGARI_RE.search(text):
        return "hi"
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return "en"
    hits = [tok for tok in tokens if tok in _HINGLISH_MARKERS]
    if len(hits) >= 2:
        return "hi"
    if len(tokens) <= 5 and any(tok in _STRONG_HINGLISH_MARKERS for tok in tokens):
        return "hi"
    return "en"


def sanitize_for_speech(text: str) -> str:
    """Strip hidden chain-of-thought, markdown, code blocks, URLs, and HUD glyphs."""
    if not text:
        return ""
    cleaned = str(text)
    cleaned = _COT_BLOCK_RE.sub(" ", cleaned)
    cleaned = _COT_LINE_RE.sub(" ", cleaned)
    cleaned = _CODE_FENCE_RE.sub(" ", cleaned)
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _URL_RE.sub("", cleaned)
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _VIZ_ID_BRACKET_RE.sub("", cleaned)
    cleaned = _HEADING_PREFIX_RE.sub("", cleaned)
    cleaned = _BULLET_PREFIX_RE.sub("", cleaned)
    cleaned = _SYMBOL_DECOR_RE.sub(" ", cleaned)
    cleaned = _SLASH_SEP_RE.sub(", ", cleaned)
    cleaned = _MD_FORMAT_RE.sub("", cleaned)
    cleaned = _UNDERSCORE_SEP_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("|", ", ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\s+([,.!?;:])", r"\1", cleaned)
    return cleaned


def _clip_sentences(text: str, max_words: int = 68, max_chars: int = 440) -> str:
    """Trim spoken output cleanly at sentence boundaries within conversational length."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    words = cleaned.split()
    if len(words) <= max_words and len(cleaned) <= max_chars:
        return cleaned

    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    chosen: list[str] = []
    total_words = 0
    total_chars = 0
    for sent in sentences:
        sent_words = len(sent.split())
        if chosen and (total_words + sent_words > max_words or total_chars + len(sent) + 1 > max_chars):
            break
        chosen.append(sent)
        total_words += sent_words
        total_chars += len(sent) + 1
        if total_words >= max_words or total_chars >= max_chars:
            break

    result = " ".join(chosen).strip()
    if len(result.split()) > max_words:
        result = " ".join(result.split()[:max_words]).rstrip(",;:") + "."
    if result and result[-1] not in ".!?":
        result += "."
    return result


def _extract_topic(user_request: str) -> str:
    """Extract a clean spoken topic phrase from a user request."""
    cleaned = sanitize_for_speech(user_request)
    if not cleaned:
        return ""
    lower = cleaned.lower()
    prefixes = (
        "can you ",
        "could you ",
        "please ",
        "find ",
        "search for ",
        "search ",
        "research ",
        "tell me about ",
        "explain ",
        "show me ",
        "analyze ",
        "compare ",
        "look up ",
    )
    topic = cleaned
    for pref in prefixes:
        if lower.startswith(pref):
            topic = cleaned[len(pref) :].strip()
            break
    topic = topic.rstrip(".?! ")
    if len(topic) > 95:
        topic = " ".join(topic[:95].split()[:-1]).rstrip(",;:")
    return topic or cleaned.rstrip(".?! ")


def _infer_expected_phases(user_request: str, plan_summary: str = "") -> list[str]:
    """Infer high-level workflow phases from the overall user request."""
    combined = f"{user_request} {plan_summary}".lower()
    phases: list[str] = []
    if any(k in combined for k in ("search", "find", "latest", "research", "news", "look up")):
        phases.append("gathering relevant information")
    if any(k in combined for k in ("compare", "comparison", "versus", "vs", "benchmark", "difference")):
        phases.append("comparing specifications and performance")
    if any(k in combined for k in ("chart", "plot", "graph", "visualize", "diagram", "timeline")):
        phases.append("rendering the visual projection")
    if any(k in combined for k in ("best", "recommend", "which", "summarize", "summary")):
        phases.append("preparing the final recommendation")
    if not phases:
        phases.append("processing your request")
    return phases


@dataclass
class TaskContext:
    """Structured task context passed into the speech preparation layer."""

    user_request: str = ""
    task_status: str = "in_progress"  # started | in_progress | completed | partial | failed
    completed_actions: list[str] = field(default_factory=list)
    important_results: list[str] = field(default_factory=list)
    failed_actions: list[str] = field(default_factory=list)
    final_response: str = ""
    hud_type: str = "progress"  # init | progress | final | alert
    task_id: str = ""
    plan_summary: str = ""
    hud_titles: list[str] = field(default_factory=list)
    hud_types: list[str] = field(default_factory=list)
    expected_phases: list[str] = field(default_factory=list)
    user_name: str = ""
    language: str = "auto"

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_request": self.user_request,
            "task_status": self.task_status,
            "completed_actions": list(self.completed_actions),
            "important_results": list(self.important_results),
            "failed_actions": list(self.failed_actions),
            "final_response": self.final_response,
            "hud_type": self.hud_type,
            "task_id": self.task_id,
            "plan_summary": self.plan_summary,
            "hud_titles": list(self.hud_titles),
            "hud_types": list(self.hud_types),
            "expected_phases": list(self.expected_phases),
            "user_name": self.user_name,
            "language": self.language,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "TaskContext":
        return cls(
            user_request=str(raw.get("user_request") or ""),
            task_status=str(raw.get("task_status") or "in_progress"),
            completed_actions=[str(x) for x in (raw.get("completed_actions") or []) if x],
            important_results=[str(x) for x in (raw.get("important_results") or []) if x],
            failed_actions=[str(x) for x in (raw.get("failed_actions") or []) if x],
            final_response=str(raw.get("final_response") or ""),
            hud_type=str(raw.get("hud_type") or "progress"),
            task_id=str(raw.get("task_id") or ""),
            plan_summary=str(raw.get("plan_summary") or ""),
            hud_titles=[str(x) for x in (raw.get("hud_titles") or []) if x],
            hud_types=[str(x) for x in (raw.get("hud_types") or []) if x],
            expected_phases=[str(x) for x in (raw.get("expected_phases") or []) if x],
            user_name=str(raw.get("user_name") or ""),
            language=str(raw.get("language") or "auto"),
        )


class TaskContextTracker:
    """Maintains ground-truth task progress and context across HUD and tool events."""

    def __init__(self, user_name: str = "") -> None:
        self.user_name = user_name
        self._active: Optional[TaskContext] = None

    @property
    def active_context(self) -> Optional[TaskContext]:
        return self._active

    def start_task(
        self,
        user_request: str,
        *,
        task_id: str | None = None,
        plan_summary: str = "",
        language: str = "auto",
    ) -> TaskContext:
        tid = task_id or f"task-{uuid.uuid4().hex[:8]}"
        clean_req = sanitize_for_speech(user_request)
        resolved_lang = (
            language
            if language in {"hi", "en"}
            else detect_speech_language(f"{clean_req} {plan_summary}")
        )
        ctx = TaskContext(
            task_id=tid,
            user_request=clean_req,
            task_status="started",
            hud_type="init",
            plan_summary=sanitize_for_speech(plan_summary),
            expected_phases=_infer_expected_phases(user_request, plan_summary),
            user_name=self.user_name,
            language=resolved_lang,
        )
        self._active = ctx
        return ctx

    def ensure_active(self, fallback_request: str = "") -> TaskContext:
        if self._active is None or self._active.task_status in {"completed", "failed"}:
            return self.start_task(fallback_request)
        if fallback_request and not self._active.user_request:
            self._active.user_request = sanitize_for_speech(fallback_request)
            self._active.expected_phases = _infer_expected_phases(
                self._active.user_request, self._active.plan_summary
            )
        return self._active

    def record_action(
        self,
        action: str,
        *,
        success: bool = True,
        result: str | None = None,
        hud_title: str | None = None,
        viz_type: str | None = None,
    ) -> TaskContext:
        ctx = self.ensure_active(hud_title or "")
        ctx.task_status = "in_progress"
        ctx.hud_type = "progress"

        clean_action = sanitize_for_speech(action)
        if clean_action:
            target = ctx.completed_actions if success else ctx.failed_actions
            if clean_action not in target:
                target.append(clean_action)

        if result:
            clean_res = sanitize_for_speech(result)
            if clean_res and clean_res not in ctx.important_results:
                ctx.important_results.append(clean_res)

        if hud_title:
            clean_title = sanitize_for_speech(hud_title)
            if clean_title and clean_title not in ctx.hud_titles:
                ctx.hud_titles.append(clean_title)

        if viz_type and viz_type not in ctx.hud_types:
            ctx.hud_types.append(viz_type)

        return ctx

    def finalize_task(
        self,
        *,
        status: str | None = None,
        final_response: str = "",
        important_results: list[str] | None = None,
        user_request: str | None = None,
        language: str | None = None,
    ) -> TaskContext:
        clean_req = sanitize_for_speech(user_request or "")
        if (
            self._active is not None
            and (
                self._active.task_status not in {"completed", "failed"}
                or not clean_req
                or clean_req.lower() == self._active.user_request.lower()
            )
        ):
            ctx = self._active
        else:
            ctx = self.start_task(clean_req)

        if clean_req:
            ctx.user_request = clean_req
        if language in {"hi", "en"}:
            ctx.language = language
        elif detect_speech_language(ctx.user_request) == "hi":
            ctx.language = "hi"
        elif ctx.language not in {"hi", "en"}:
            ctx.language = detect_speech_language(f"{ctx.user_request} {final_response}")

        if important_results:
            for item in important_results:
                clean = sanitize_for_speech(item)
                if clean and clean not in ctx.important_results:
                    ctx.important_results.append(clean)

        if final_response:
            ctx.final_response = sanitize_for_speech(final_response)

        if status:
            ctx.task_status = status
        elif ctx.failed_actions and not ctx.completed_actions:
            ctx.task_status = "failed"
        elif ctx.failed_actions and ctx.completed_actions:
            ctx.task_status = "partial"
        else:
            ctx.task_status = "completed"

        ctx.hud_type = "final"
        return ctx


class SpeechPreparer:
    """Converts structured TaskContext into natural, concise JARVIS speech."""

    def prepare_speech(
        self,
        task_context: dict[str, Any] | TaskContext,
        *,
        llm_summarizer: Callable[[dict[str, Any]], str | None] | None = None,
        user_name: str = "",
    ) -> str:
        ctx = (
            task_context
            if isinstance(task_context, TaskContext)
            else TaskContext.from_dict(task_context)
        )
        sanitized_ctx = self._sanitize_context(ctx, user_name=user_name)

        hud_type = sanitized_ctx.hud_type.lower()
        status = sanitized_ctx.task_status.lower()

        if hud_type == "init" or status == "started":
            return self._prepare_init_speech(sanitized_ctx)

        if hud_type == "alert":
            msg = sanitized_ctx.final_response or (
                sanitized_ctx.important_results[0] if sanitized_ctx.important_results else ""
            )
            if not msg and sanitized_ctx.failed_actions:
                msg = f"An issue occurred: {sanitized_ctx.failed_actions[0]}"
            return _clip_sentences(msg, max_words=40, max_chars=260)

        if hud_type == "final" or status in {"completed", "partial", "failed"}:
            if llm_summarizer is not None:
                try:
                    llm_out = llm_summarizer(sanitized_ctx.to_dict())
                    if llm_out and llm_out.strip():
                        clean_llm = sanitize_for_speech(llm_out)
                        if clean_llm:
                            return _clip_sentences(clean_llm, max_words=70, max_chars=450)
                except Exception:
                    pass
            return self._prepare_final_summary(sanitized_ctx)

        return self._prepare_progress_speech(sanitized_ctx)

    def _sanitize_context(self, ctx: TaskContext, *, user_name: str = "") -> TaskContext:
        resolved_name = sanitize_for_speech(ctx.user_name or user_name)
        return TaskContext(
            user_request=sanitize_for_speech(ctx.user_request),
            task_status=ctx.task_status,
            completed_actions=[sanitize_for_speech(a) for a in ctx.completed_actions if sanitize_for_speech(a)],
            important_results=[sanitize_for_speech(r) for r in ctx.important_results if sanitize_for_speech(r)],
            failed_actions=[sanitize_for_speech(f) for f in ctx.failed_actions if sanitize_for_speech(f)],
            final_response=sanitize_for_speech(ctx.final_response),
            hud_type=ctx.hud_type,
            task_id=ctx.task_id,
            plan_summary=sanitize_for_speech(ctx.plan_summary),
            hud_titles=[sanitize_for_speech(t) for t in ctx.hud_titles if sanitize_for_speech(t)],
            hud_types=list(ctx.hud_types),
            expected_phases=list(ctx.expected_phases),
            user_name=resolved_name,
            language=(
                ctx.language
                if ctx.language in {"hi", "en"}
                else detect_speech_language(
                    f"{ctx.user_request} {ctx.final_response} {' '.join(ctx.important_results)}"
                )
            ),
        )

    def _address(self, ctx: TaskContext) -> str:
        return f"{ctx.user_name}, " if ctx.user_name else ""

    def _prepare_init_speech(self, ctx: TaskContext) -> str:
        addr = self._address(ctx)
        topic = _extract_topic(ctx.user_request)
        phases = ctx.expected_phases or _infer_expected_phases(ctx.user_request, ctx.plan_summary)

        if ctx.language == "hi":
            if "compar" in ctx.user_request.lower() or "तुलना" in ctx.user_request:
                return _clip_sentences(
                    f"{addr}मैं इस विषय पर जानकारी खोज रहा हूँ, और इसके बाद इनकी तुलना तैयार करूँगा।",
                    max_words=35,
                )
            if topic and detect_speech_language(topic) == "hi":
                return _clip_sentences(
                    f"{addr}मैं आपकी जानकारी खोज रहा हूँ और हड तैयार कर रहा हूँ।",
                    max_words=32,
                )
            if topic:
                return _clip_sentences(
                    f"{addr}मैं {topic} पर जानकारी खोज रहा हूँ।",
                    max_words=32,
                )
            return f"{addr}मैं आपके अनुरोध का विश्लेषण कर रहा हूँ।"

        if topic:
            lower_req = ctx.user_request.lower()
            if "compare" in lower_req or "versus" in lower_req or "vs" in lower_req:
                return _clip_sentences(
                    f"{addr}I'm researching {topic}. Next, I'll compare their specifications and performance.",
                    max_words=35,
                )
            if any(k in lower_req for k in ("search", "find", "research", "look up")):
                next_hint = (
                    f" Next, I'll work on {phases[1]}."
                    if len(phases) > 1
                    else ""
                )
                return _clip_sentences(
                    f"{addr}I'm searching for {topic}.{next_hint}",
                    max_words=35,
                )
            return _clip_sentences(
                f"{addr}I'm analyzing {topic} now.",
                max_words=30,
            )

        if ctx.plan_summary:
            return _clip_sentences(f"{addr}Initializing now. {ctx.plan_summary}", max_words=32)

        return f"{addr}I'm analyzing your request now."

    def _prepare_progress_speech(self, ctx: TaskContext) -> str:
        if ctx.language == "hi":
            if ctx.failed_actions and not ctx.completed_actions:
                return _clip_sentences(
                    f"माफ़ कीजिए, यह चरण पूरा नहीं हो सका: {ctx.failed_actions[-1]}",
                    max_words=30,
                )
            if ctx.important_results:
                latest_res = ctx.important_results[-1]
                if (
                    "compar" in ctx.user_request.lower() or "तुलना" in ctx.user_request
                ) and "comparison" not in ctx.hud_types:
                    return _clip_sentences(f"{latest_res} अब तुलना तैयार की जा रही है।", max_words=32)
                return _clip_sentences(latest_res, max_words=32)
            if ctx.completed_actions:
                return _clip_sentences(
                    f"प्रगति अपडेट: {ctx.completed_actions[-1]}।",
                    max_words=30,
                )
            return "जानकारी प्रोसेस की जा रही है।"

        if ctx.failed_actions and not ctx.completed_actions:
            return _clip_sentences(
                f"I encountered an issue with {ctx.failed_actions[-1]}.",
                max_words=30,
            )

        if ctx.important_results:
            latest_res = ctx.important_results[-1]
            if (
                "compar" in ctx.user_request.lower()
                and "comparison" not in ctx.hud_types
                and "compar" not in latest_res.lower()
            ):
                res_sent = latest_res.rstrip(".!? ")
                return _clip_sentences(
                    f"{res_sent}. I'm preparing the comparison now.",
                    max_words=32,
                )
            return _clip_sentences(latest_res, max_words=32)

        if ctx.completed_actions:
            latest_act = ctx.completed_actions[-1]
            if ctx.failed_actions:
                return _clip_sentences(
                    f"{latest_act}, though {ctx.failed_actions[-1]} failed.",
                    max_words=34,
                )
            if "compar" in ctx.user_request.lower() and "comparison" not in latest_act.lower():
                return _clip_sentences(
                    f"{latest_act}. Next, I'll prepare the comparison.",
                    max_words=32,
                )
            return _clip_sentences(f"{latest_act}.", max_words=30)

        return "Processing the information now."

    def _prepare_final_summary(self, ctx: TaskContext) -> str:
        addr = self._address(ctx)
        topic = _extract_topic(ctx.user_request)
        status = ctx.task_status.lower()
        parts: list[str] = []

        if ctx.language == "hi":
            if status == "failed":
                parts.append(f"{addr}माफ़ कीजिए, यह अनुरोध पूरा नहीं हो सका।")
                if ctx.failed_actions:
                    parts.append(f"समस्या: {ctx.failed_actions[0]}।")
                return _clip_sentences(" ".join(parts), max_words=55, max_chars=360)

            if status == "partial":
                parts.append(f"{addr}आपका अनुरोध आंशिक रूप से पूरा हुआ है।")
            else:
                parts.append(f"{addr}आपकी जानकारी तैयार है।")

            if ctx.important_results:
                for item in ctx.important_results[:2]:
                    sent = item.rstrip(".।!? ")
                    if sent:
                        parts.append(f"{sent}।")
            if ctx.final_response:
                resp_sentences = [
                    s.strip()
                    for s in re.split(r"(?<=[.।!?])\s+", ctx.final_response)
                    if len(s.strip().split()) >= 3
                ]
                existing_lower = " ".join(parts).lower()
                for sent in resp_sentences[:3]:
                    if sent.lower().rstrip(".।!? ") not in existing_lower:
                        parts.append(sent if sent[-1] in ".।!?" else f"{sent}।")
                        if len(" ".join(parts).split()) >= 55:
                            break
            if ctx.hud_titles and len(" ".join(parts).split()) < 36:
                parts.append("पूरी जानकारी आपकी स्क्रीन पर हड में दिखाई दे रही है।")
            if ctx.failed_actions:
                parts.append(f"ध्यान दें कि {ctx.failed_actions[0]} पूरा नहीं हो सका।")
            return _clip_sentences(" ".join(parts), max_words=68, max_chars=440)

        # 1. Status + user request framing
        if status == "failed":
            if topic:
                parts.append(f"{addr}I couldn't complete the request for {topic}.")
            else:
                parts.append(f"{addr}The requested operation could not be completed.")
            if ctx.failed_actions:
                parts.append(f"The failure was: {ctx.failed_actions[0]}.")
            return _clip_sentences(" ".join(parts), max_words=55, max_chars=360)

        if status == "partial":
            if topic:
                parts.append(f"{addr}Your task on {topic} is partially complete.")
            else:
                parts.append(f"{addr}The operation is partially complete.")
        else:
            lower_req = ctx.user_request.lower()
            if "compar" in lower_req or "comparison" in ctx.hud_types:
                parts.append(
                    f"{addr}Your comparison on {topic} is ready."
                    if topic
                    else f"{addr}Your comparison is complete."
                )
            elif any(k in lower_req for k in ("research", "find", "best", "latest")) or "research" in ctx.hud_types:
                parts.append(
                    f"{addr}Your research on {topic} is complete."
                    if topic
                    else f"{addr}Your research is complete."
                )
            elif topic:
                parts.append(f"{addr}I've completed your request on {topic}.")
            else:
                parts.append(f"{addr}The requested operation is complete.")

        # 2. Key findings / results or final response distillation
        added_findings = False
        if ctx.important_results:
            highlights = []
            for item in ctx.important_results[:2]:
                sent = item.rstrip(".!? ")
                if sent:
                    highlights.append(f"{sent}.")
            if highlights:
                parts.extend(highlights)
                added_findings = True

        if ctx.final_response:
            resp_sentences = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+", ctx.final_response)
                if len(s.strip().split()) >= 4
            ]
            # Avoid repeating already included important results
            existing_lower = " ".join(parts).lower()
            for sent in resp_sentences[:3]:
                norm = sent.lower().rstrip(".!? ")
                if norm and norm not in existing_lower:
                    parts.append(sent if sent[-1] in ".!?" else f"{sent}.")
                    added_findings = True
                    if len(" ".join(parts).split()) >= 52:
                        break

        # 3. Accomplished HUDs / actions if no detailed findings were provided
        if not added_findings and ctx.completed_actions:
            summary_actions = ", ".join(ctx.completed_actions[:3])
            parts.append(f"I completed: {summary_actions}.")
        elif ctx.hud_titles and len(" ".join(parts).split()) < 40:
            if len(ctx.hud_titles) > 1:
                parts.append(f"I've projected {len(ctx.hud_titles)} holographic panels with the full details.")
            elif ctx.hud_titles[0].lower() not in " ".join(parts).lower():
                parts.append(f"The {ctx.hud_titles[0]} panel is now displayed on your HUD.")

        # 4. Honest limitations or failed actions
        if ctx.failed_actions:
            parts.append(f"Note that {ctx.failed_actions[0]} failed.")

        return _clip_sentences(" ".join(parts), max_words=68, max_chars=440)
