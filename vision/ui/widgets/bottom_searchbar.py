"""Antigravity-integrated bottom search bar widget for CommanderWindow."""

from __future__ import annotations

import html
import os
import re
from typing import Any, Callable, Optional

from markdown_it import MarkdownIt
from pygments import lex as pygments_lex
from pygments.lexers import TextLexer, get_lexer_by_name, guess_lexer
from pygments.token import Token

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from vision.providers.antigravity.auth_manager import AntigravityAuthStatus
from vision.providers.antigravity.model_manager import (
    AntigravityModelInfo,
    resolve_model_selection,
)
from vision.ui.icons import make_hud_icon


_SCIFI_MD = MarkdownIt("commonmark", {"html": False}).enable("table")
_HTML_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
_PRE_CODE_RE = re.compile(
    r"<pre><code(?:\s+class=\"language-([^\"]+)\")?>([\s\S]*?)</code></pre>",
    flags=re.IGNORECASE,
)
_SCIFI_TOKEN_RE = re.compile(
    r"(?P<ok>\b(?:VERIFIED|ONLINE|COMPLETED|READY|ACTIVE|SUCCESS|PASSED)\b)"
    r"|(?P<warn>\b(?:WARNING|PENDING|THINKING|PARTIAL|CAUTION)\b)"
    r"|(?P<err>\b(?:ERROR|FAILED|FAILURE|OFFLINE|CRITICAL|DENIED)\b)"
    r"|(?P<num>\b\d+(?:[.,]\d+)?(?:\s*(?:%|ms|s|sec|Hz|kHz|MHz|GHz|KB|MB|GB|TB|V|A|W|kW|RPM|px|°C|°F|K))?\b)",
    flags=re.IGNORECASE,
)

# Image 2 Palette + Image 3 VS Code Dark Modern token colors
_VSC_CONTROL_KEYWORDS = frozenset(
    {
        "from",
        "import",
        "as",
        "if",
        "elif",
        "else",
        "for",
        "while",
        "return",
        "yield",
        "break",
        "continue",
        "pass",
        "try",
        "except",
        "finally",
        "raise",
        "with",
        "assert",
        "match",
        "case",
        "switch",
        "await",
        "async",
        "export",
        "default",
        "in",
        "is",
        "not",
        "and",
        "or",
        "throw",
        "catch",
    }
)
_VSC_TYPE_BUILTINS = frozenset(
    {
        "bool",
        "int",
        "float",
        "str",
        "bytes",
        "list",
        "dict",
        "set",
        "tuple",
        "object",
        "type",
        "None",
        "True",
        "False",
        "true",
        "false",
        "null",
        "undefined",
        "void",
        "any",
        "number",
        "string",
        "boolean",
    }
)


def _color_for_code_token(tok: Any, val: str, next_non_ws: str) -> str:
    """Map Pygments token to VS Code Dark Modern role colored with Image 2 palette."""
    if tok in Token.Comment:
        return "#008E9B"  # Muted teal-green comments
    if tok in Token.String or tok in Token.Literal.String:
        return "#FF9671"  # Coral-peach strings & docstrings
    if tok in Token.Number or tok in Token.Literal.Number:
        return "#8EFFC1"  # Pale mint numeric literals
    if tok in Token.Keyword.Namespace or (tok in Token.Operator.Word and val in _VSC_CONTROL_KEYWORDS):
        return "#EC6FFF"  # Pink-magenta control/import keywords
    if tok in Token.Keyword:
        if val in _VSC_CONTROL_KEYWORDS:
            return "#EC6FFF"
        return "#678FD9"  # Cobalt blue declaration/constant keywords (def, class, True, None)
    if tok in Token.Name.Decorator:
        return "#FFC75F"  # Gold decorators
    if tok in Token.Name.Function or tok in Token.Name.Function.Magic:
        return "#FFDE7D"  # Warm soft yellow function/method definitions
    if tok in Token.Name.Class or tok in Token.Name.Exception:
        return "#6CFFB5"  # Mint-teal class names
    if tok in Token.Name.Namespace:
        return "#00C2CB"  # Cyan module/package paths
    if tok in Token.Name.Builtin:
        if val in _VSC_TYPE_BUILTINS:
            return "#6CFFB5"
        if next_non_ws == "(":
            return "#FFDE7D"
        return "#00C2CB"
    if tok in Token.Name.Attribute:
        return "#FFDE7D" if next_non_ws == "(" else "#B2D2F2"
    if tok in Token.Name.Constant:
        return "#00C2CB"
    if tok in Token.Name:
        if next_non_ws == "(":
            return "#FFDE7D"  # Function/method calls
        if val.isupper() and len(val) > 1:
            return "#00C2CB"  # Constants like IMAGES_DIR
        if val[:1].isupper() and any(ch.islower() for ch in val[1:]):
            return "#6CFFB5"  # PascalCase classes/types
        return "#B2D2F2"  # Ice-blue variables & parameters
    if tok in Token.Operator or tok in Token.Punctuation:
        return "#97FFE6"
    return "#B2D2F2"


def _highlight_code_block_html(code_text: str, lang: str = "") -> str:
    """Syntax-highlight a fenced code block in VS Code Dark Modern + Image 2 palette."""
    cleaned_lang = (lang or "").strip().lower()
    lexer = None
    if cleaned_lang:
        try:
            lexer = get_lexer_by_name(cleaned_lang, stripall=False)
        except Exception:
            lexer = None
    if lexer is None:
        try:
            lexer = guess_lexer(code_text)
        except Exception:
            lexer = TextLexer()

    tokens = list(pygments_lex(code_text, lexer))
    # Precompute next non-whitespace token value for call detection (`obj.method(`)
    next_non_ws: list[str] = [""] * len(tokens)
    upcoming = ""
    for idx in range(len(tokens) - 1, -1, -1):
        next_non_ws[idx] = upcoming
        if tokens[idx][1].strip():
            upcoming = tokens[idx][1].strip()

    spans: list[str] = []
    for idx, (tok, val) in enumerate(tokens):
        escaped = html.escape(val, quote=False)
        if not val.strip():
            spans.append(escaped)
            continue
        color = _color_for_code_token(tok, val, next_non_ws[idx])
        weight = " font-weight:600;" if color in {"#EC6FFF", "#678FD9"} else ""
        spans.append(f'<span style="color:{color};{weight}">{escaped}</span>')

    lang_label = html.escape((cleaned_lang or getattr(lexer, "name", "CODE")).upper())
    code_html = "".join(spans).rstrip("\n")
    return (
        '<div style="background-color:#081018; border:1px solid #00587A; border-radius:6px; margin:5px 0;">'
        f'<div style="background-color:#0B1B28; color:#00C2CB; font-family:\'Cascadia Mono\',Consolas,monospace; '
        f'font-size:10px; font-weight:700; padding:3px 9px; border-bottom:1px solid #00587A;">◈ {lang_label}</div>'
        '<pre style="margin:0; padding:8px 10px; background-color:#081018; color:#B2D2F2; '
        'font-family:\'Cascadia Mono\',Consolas,monospace; font-size:11.5px; line-height:1.45; white-space:pre-wrap;">'
        f"{code_html}</pre></div>"
    )


def _highlight_scifi_html(html_fragment: str) -> str:
    """Apply Image 2 palette semantic accents to general prose outside tags, anchors, and code blocks."""
    parts = _HTML_TAG_SPLIT_RE.split(html_fragment)
    out: list[str] = []
    code_depth = 0
    anchor_depth = 0

    def _repl(match: re.Match[str]) -> str:
        if match.group("ok"):
            return f'<span style="color:#6CFFB5; font-weight:700;">{match.group(0)}</span>'
        if match.group("warn"):
            return f'<span style="color:#FFC75F; font-weight:700;">{match.group(0)}</span>'
        if match.group("err"):
            return f'<span style="color:#FF6B6B; font-weight:700;">{match.group(0)}</span>'
        if match.group("num"):
            return f'<span style="color:#8EFFC1; font-weight:600;">{match.group(0)}</span>'
        return match.group(0)

    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            lower = part.lower()
            if lower.startswith(("<code", "<pre")):
                code_depth += 1
            elif lower.startswith(("</code", "</pre")):
                code_depth = max(0, code_depth - 1)
            elif lower.startswith("<a "):
                anchor_depth += 1
            elif lower.startswith("</a"):
                anchor_depth = max(0, anchor_depth - 1)
            out.append(part)
        elif code_depth > 0 or anchor_depth > 0 or ("&" in part and not _SCIFI_TOKEN_RE.search(part)):
            out.append(part)
        else:
            segments = re.split(r"(&#?\w+;)", part)
            for seg in segments:
                if not seg:
                    continue
                if seg.startswith("&") and seg.endswith(";"):
                    out.append(seg)
                else:
                    out.append(_SCIFI_TOKEN_RE.sub(_repl, seg))
    return "".join(out)


def render_scifi_summary_html(markdown_text: str) -> str:
    """Render markdown text with Image 2 sci-fi palette & Image 3 VS Code Dark Modern code highlighting."""
    raw = (markdown_text or "").strip()
    if not raw:
        return ""
    body_html = _SCIFI_MD.render(raw)

    # Extract fenced code blocks first so they get full Pygments VS Code Dark Modern highlighting
    code_placeholders: dict[str, str] = {}

    def _stash_code(match: re.Match[str]) -> str:
        lang = match.group(1) or ""
        raw_code = html.unescape(match.group(2) or "")
        token = f"__VISION_CODE_BLOCK_{len(code_placeholders)}__"
        code_placeholders[token] = _highlight_code_block_html(raw_code, lang)
        return token

    body_html = _PRE_CODE_RE.sub(_stash_code, body_html)

    body_html = body_html.replace(
        "<strong>Summary:</strong>",
        '<span style="color:#00C2CB; background-color:#082233; font-weight:700;">&nbsp;◈ SUMMARY&nbsp;</span>',
    )
    body_html = re.sub(
        r"<hr\s*/?>",
        '<p style="margin:5px 0; border-bottom:1px solid #00587A; font-size:2px;">&nbsp;</p>',
        body_html,
    )
    body_html = body_html.replace(
        "<table>",
        '<table cellspacing="0" cellpadding="4" style="border-collapse:collapse; border:1px solid #00587A; margin:4px 0; width:100%;">',
    )
    body_html = body_html.replace(
        "<blockquote>",
        '<blockquote style="border-left:3px solid #A178DF; background-color:#081422; color:#FFF4C1; padding:4px 8px; margin:4px 0;">',
    )
    highlighted = _highlight_scifi_html(body_html)
    for token, block_html in code_placeholders.items():
        highlighted = highlighted.replace(token, block_html)
    return f'<div style="color:#B2D2F2; line-height:1.45;">{highlighted}</div>'


class BottomSearchBarWidget(QWidget):
    """Unified bottom search bar with Antigravity provider/model controls, auth status, and live output."""

    _INTEL_TAB_ORDER: tuple[str, ...] = (
        "intent",
        "agent_performance",
        "terminal",
        "context",
        "neural_graph",
    )
    _INTEL_TAB_LABELS: dict[str, str] = {
        "intent": "Intent",
        "agent_performance": "Agent Performance",
        "terminal": "Terminal",
        "context": "Context",
        "neural_graph": "Neural Graph",
    }

    ask_requested = Signal()
    provider_changed = Signal(str)
    model_changed = Signal(str)
    connect_requested = Signal()
    disconnect_requested = Signal()
    refresh_requested = Signal()
    cancel_requested = Signal()
    new_session_requested = Signal()
    layout_size_changed = Signal()

    def __init__(
        self,
        *,
        on_mic: Callable[[], None],
        on_search: Callable[[], None],
        on_explore: Callable[[], None],
        on_tile: Callable[[], None],
        on_console: Callable[[], None],
        on_stop_voice: Callable[[], None],
        on_minimize: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._busy = False
        self._expanded_output = False
        self._active_req_id: str | None = None
        self._acc_text: str = ""
        self._summary_text: str = ""
        self._summary_title: str = ""
        self._hovered: bool = False
        self._manually_hidden_while_hovered: bool = False
        self._drawer_anim: QPropertyAnimation | None = None
        self._animating_close: bool = False
        self._tool_items_by_step: dict[str, QListWidgetItem] = {}
        self._intel_tabs: dict[str, QWidget] = {}
        self._syncing_combos = False

        self.setStyleSheet("background-color: transparent;")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(5)

        # Collapsible / expandable live streaming + tool activity drawer (above input row so bar grows upward cleanly)
        self.output_drawer = QFrame(self)
        self.output_drawer.setObjectName("antigravityOutputDrawer")
        self.output_drawer.setStyleSheet(
            """
            #antigravityOutputDrawer {
                background-color: rgba(5, 16, 26, 244);
                border: 1px solid #13475E;
                border-radius: 8px;
            }
            """
        )
        self.output_drawer.setVisible(False)
        drawer_lay = QVBoxLayout(self.output_drawer)
        drawer_lay.setContentsMargins(8, 6, 8, 6)
        drawer_lay.setSpacing(5)

        drawer_head = QHBoxLayout()
        drawer_head.setContentsMargins(0, 0, 0, 0)
        drawer_head.setSpacing(6)
        self.drawer_title_label = QLabel("ANTIGRAVITY STREAM", self.output_drawer)
        self.drawer_title_label.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; font-weight: bold;"
        )
        drawer_head.addWidget(self.drawer_title_label)
        drawer_head.addStretch(1)

        pill_css = (
            "QPushButton { background-color: #0B1E2E; color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 5px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; }"
            "QPushButton:hover { color: #00FFD1; border-color: #00E5FF; }"
        )
        self.copy_output_btn = QPushButton("Copy", self.output_drawer)
        self.copy_output_btn.setStyleSheet(pill_css)
        self.copy_output_btn.clicked.connect(self._copy_response)
        drawer_head.addWidget(self.copy_output_btn)

        self.expand_output_btn = QPushButton("Expand", self.output_drawer)
        self.expand_output_btn.setStyleSheet(pill_css)
        self.expand_output_btn.clicked.connect(self.toggle_output_expanded)
        drawer_head.addWidget(self.expand_output_btn)

        self.hide_output_btn = QPushButton("Hide", self.output_drawer)
        self.hide_output_btn.setStyleSheet(pill_css)
        self.hide_output_btn.clicked.connect(lambda: self.hide_output_drawer(animated=True))
        drawer_head.addWidget(self.hide_output_btn)
        drawer_lay.addLayout(drawer_head)

        self.drawer_tabs = QTabWidget(self.output_drawer)
        self.drawer_tabs.setDocumentMode(True)
        self.drawer_tabs.setStyleSheet(
            """
            QTabWidget::pane {
                border: 1px solid #102C3D;
                border-radius: 6px;
                background-color: #040D15;
                top: -1px;
            }
            QTabBar::tab {
                background-color: #071622;
                color: #83BFCB;
                border: 1px solid #13475E;
                border-bottom: none;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
                padding: 4px 10px;
                margin-right: 3px;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 10px;
                font-weight: 700;
            }
            QTabBar::tab:selected {
                background-color: #0B1E2E;
                color: #00FFD1;
                border-color: #00E5FF;
            }
            QTabBar::tab:hover:!selected {
                color: #E8FCFF;
                border-color: #1F6E8C;
            }
            """
        )

        self._summary_tab = QWidget(self.drawer_tabs)
        sum_lay = QVBoxLayout(self._summary_tab)
        sum_lay.setContentsMargins(4, 4, 4, 4)
        sum_lay.setSpacing(4)

        self.response_view = QTextBrowser(self._summary_tab)
        self.response_view.setOpenExternalLinks(False)
        self.response_view.setOpenLinks(False)
        self.response_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.response_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.response_view.setMinimumHeight(64)
        self.response_view.setMaximumHeight(300)
        self.response_view.document().setDocumentMargin(6)
        self.response_view.document().setDefaultStyleSheet(
            "body, p, li { color: #B2D2F2; } "
            "h1, h2 { color: #00C2CB; font-weight: 700; margin-top: 6px; margin-bottom: 3px; } "
            "h3, h4 { color: #97FFE6; font-weight: 700; margin-top: 5px; margin-bottom: 2px; } "
            "strong, b { color: #FFC75F; font-weight: 700; } "
            "em, i { color: #C286FF; } "
            "a { color: #678FD9; text-decoration: underline; } "
            "th { color: #00C2CB; background-color: #0B2234; font-weight: 700; border: 1px solid #00587A; } "
            "td { color: #B2D2F2; background-color: #061420; border: 1px solid #00587A; } "
            "code { color: #FFDE7D; background-color: #0B1926; font-family: 'Cascadia Mono', Consolas, monospace; }"
        )
        self.response_view.setStyleSheet(
            """
            QTextBrowser {
                background-color: #040D15;
                color: #B2D2F2;
                border: 1px solid #00587A;
                border-radius: 6px;
                padding: 6px 8px;
                font-family: "Segoe UI", "Inter", sans-serif;
                font-size: 12px;
            }
            """
        )
        sum_lay.addWidget(self.response_view, 1)
        self.drawer_tabs.addTab(self._summary_tab, "Summary")

        self._tools_tab = QWidget(self.drawer_tabs)
        tools_lay = QVBoxLayout(self._tools_tab)
        tools_lay.setContentsMargins(4, 4, 4, 4)
        tools_lay.setSpacing(4)
        self.tool_list = QListWidget(self._tools_tab)
        self.tool_list.setVisible(False)
        self.tool_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.tool_list.setStyleSheet(
            """
            QListWidget {
                background-color: #06131E;
                color: #B8DCE6;
                border: 1px solid #102C3D;
                border-radius: 5px;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 10.5px;
                padding: 4px;
            }
            QListWidget::item { padding: 3px 6px; }
            """
        )
        tools_lay.addWidget(self.tool_list, 1)
        self._tools_tab_added = False

        self.drawer_tabs.currentChanged.connect(self._on_drawer_tab_changed)
        drawer_lay.addWidget(self.drawer_tabs, 1)
        root.addWidget(self.output_drawer)

        self.error_scroll = QScrollArea(self)
        self.error_scroll.setWidgetResizable(True)
        self.error_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.error_scroll.setMaximumHeight(92)
        self.error_scroll.setVisible(False)
        self.error_scroll.setStyleSheet(
            "QScrollArea { background-color: rgba(127, 29, 29, 180); border: 1px solid #FF5263; border-radius: 5px; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        self.error_banner = QLabel("", self.error_scroll)
        self.error_banner.setWordWrap(True)
        self.error_banner.setVisible(False)
        self.error_banner.setStyleSheet(
            "color: #FFD6DC; background: transparent; padding: 5px 8px; "
            "font-family: 'Segoe UI', sans-serif; font-size: 11px;"
        )
        self.error_scroll.setWidget(self.error_banner)
        root.addWidget(self.error_scroll)

        self._drawer_anim = QPropertyAnimation(self.output_drawer, b"maximumHeight", self)
        self._drawer_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._drawer_anim.setDuration(190)
        self._drawer_anim.valueChanged.connect(lambda _v: self.layout_size_changed.emit())
        self._drawer_anim.finished.connect(self._on_drawer_anim_finished)

        # Row 1: Provider + Model + Prompt Input + Execute/Cancel + Action Buttons
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.badge_label = QLabel("◈ J.A.R.V.I.S.", self)
        self.badge_label.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        row.addWidget(self.badge_label)

        combo_css = (
            "QComboBox { background-color: #071622; color: #E8FCFF; border: 1px solid #13475E; "
            "border-radius: 7px; padding: 5px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
            "QComboBox:hover { border-color: #00E5FF; }"
            "QComboBox:disabled { color: #547686; border-color: #0E2B3B; }"
            "QComboBox::drop-down { border: none; width: 18px; }"
            "QComboBox QAbstractItemView { background-color: #071622; color: #E8FCFF; "
            "border: 1px solid #00E5FF; selection-background-color: #0B1E2E; selection-color: #00FFD1; }"
        )

        self.provider_combo = QComboBox(self)
        self.provider_combo.setToolTip("Select AI Provider")
        self.provider_combo.setMinimumWidth(116)
        self.provider_combo.setStyleSheet(combo_css)
        for pid, plabel in (
            ("antigravity", "Antigravity"),
            ("auto", "Auto"),
            ("gemini", "Gemini"),
            ("openai", "OpenAI"),
            ("ollama", "Ollama"),
            ("mcp_only", "MCP Queue"),
        ):
            self.provider_combo.addItem(plabel, pid)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_combo_changed)
        row.addWidget(self.provider_combo)

        self.model_combo = QComboBox(self)
        self.model_combo.setToolTip("Select Antigravity Model (`agy models`)")
        self.model_combo.setMinimumWidth(178)
        self.model_combo.setStyleSheet(combo_css)
        self.model_combo.currentIndexChanged.connect(self._on_model_combo_changed)
        row.addWidget(self.model_combo)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Ask anything or search workspace (Enter)...")
        self.search_edit.setStyleSheet(
            """
            QLineEdit {
                background-color: #061019;
                color: #00FFD1;
                border: 1px solid #13475E;
                border-radius: 7px;
                padding: 6px 10px;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 12.5px;
            }
            QLineEdit:focus { border: 1px solid #00E5FF; }
            """
        )
        self.search_edit.returnPressed.connect(self.ask_requested.emit)
        row.addWidget(self.search_edit, 1)

        btn_css = (
            "QPushButton { background-color: rgba(11, 30, 46, 210); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 8px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(0, 229, 255, 0.18); border-color: #00FFD1; }"
            "QPushButton:pressed { background-color: rgba(0, 255, 209, 0.25); }"
            "QPushButton:disabled { color: #4A6A7A; border-color: #0E2B3B; }"
        )
        ask_btn_css = (
            "QPushButton { background-color: rgba(0, 229, 255, 0.20); color: #00FFD1; border: 1px solid #00E5FF; "
            "border-radius: 8px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(0, 255, 209, 0.28); border-color: #E8FCFF; }"
            "QPushButton:pressed { background-color: rgba(0, 255, 209, 0.36); }"
            "QPushButton:disabled { background-color: rgba(11, 30, 46, 150); color: #4A6A7A; border-color: #13475E; }"
        )

        def _icon_btn(icon_kind: str, tip: str, slot: Callable[[], None], *, primary: bool = False, color: str = "#00E5FF") -> QPushButton:
            b = QPushButton(self)
            b.setFixedSize(34, 34)
            b.setIcon(make_hud_icon(icon_kind, color=color, size=18))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip)
            b.setStyleSheet(ask_btn_css if primary else btn_css)
            b.clicked.connect(slot)
            return b

        self.send_btn = _icon_btn("spark", "Send prompt to selected AI provider (Enter)", self.ask_requested.emit, primary=True, color="#00FFD1")
        row.addWidget(self.send_btn)

        self.cancel_btn = _icon_btn("stop", "Cancel active Antigravity/agent request", self.cancel_requested.emit, color="#FF5263")
        self.cancel_btn.setVisible(False)
        row.addWidget(self.cancel_btn)

        row.addWidget(_icon_btn("mic", "Voice Input (Microphone)", on_mic, color="#00E5FF"))
        row.addWidget(_icon_btn("globe", "Web Multi-Search across browsers", on_search, color="#00E5FF"))
        row.addWidget(_icon_btn("compass", "Google Explore across panes", on_explore, color="#00E5FF"))
        row.addWidget(_icon_btn("grid", "Tile all windows to screen", on_tile, color="#00E5FF"))
        row.addWidget(_icon_btn("console", "Open Control Console", on_console, color="#00FFD1"))
        row.addWidget(_icon_btn("mute", "Silence active J.A.R.V.I.S. voice", on_stop_voice, color="#FF9D35"))
        row.addWidget(_icon_btn("hide", "Hide / Restore HUDs (Ctrl+M)", on_minimize, color="#83BFCB"))
        root.addLayout(row)

        # Row 2: Antigravity Authentication, Identity, Execution State, and Output Controls
        status_row = QHBoxLayout()
        status_row.setContentsMargins(2, 0, 2, 0)
        status_row.setSpacing(8)

        self.auth_status_label = QLabel("Antigravity ○ Checking...", self)
        self.auth_status_label.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
        )
        status_row.addWidget(self.auth_status_label)

        self.account_label = QLabel("", self)
        self.account_label.setStyleSheet(
            "color: #B8DCE6; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px;"
        )
        status_row.addWidget(self.account_label)

        self.exec_status_label = QLabel("Ready", self)
        self.exec_status_label.setStyleSheet(
            "color: #00E5FF; background-color: #071622; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 1px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        status_row.addWidget(self.exec_status_label)

        self.session_label = QLabel("", self)
        self.session_label.setVisible(False)
        self.session_label.setStyleSheet(
            "color: #7DA3B3; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        status_row.addWidget(self.session_label)

        status_row.addStretch(1)

        action_btn_css = (
            "QPushButton { background-color: #081C2B; color: #00FFD1; border: 1px solid #13475E; "
            "border-radius: 5px; padding: 2px 9px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
            "QPushButton:hover { background-color: rgba(0, 229, 255, 0.16); border-color: #00E5FF; }"
            "QPushButton:disabled { color: #4A6A7A; border-color: #0E2B3B; }"
        )
        danger_btn_css = (
            "QPushButton { background-color: #181019; color: #FF9D35; border: 1px solid #4A2B2E; "
            "border-radius: 5px; padding: 2px 9px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
            "QPushButton:hover { background-color: rgba(255, 82, 99, 0.18); color: #FFD6DC; border-color: #FF5263; }"
        )

        self.toggle_output_btn = QPushButton("Output", self)
        self.toggle_output_btn.setStyleSheet(action_btn_css)
        self.toggle_output_btn.setVisible(False)
        self.toggle_output_btn.clicked.connect(self._toggle_drawer_visibility)
        status_row.addWidget(self.toggle_output_btn)

        self.new_session_btn = QPushButton("New Chat", self)
        self.new_session_btn.setToolTip("Start a fresh Antigravity conversation")
        self.new_session_btn.setStyleSheet(action_btn_css)
        self.new_session_btn.setVisible(False)
        self.new_session_btn.clicked.connect(self.new_session_requested.emit)
        status_row.addWidget(self.new_session_btn)

        self.connect_btn = QPushButton("Connect Antigravity", self)
        self.connect_btn.setStyleSheet(action_btn_css)
        self.connect_btn.clicked.connect(self.connect_requested.emit)
        status_row.addWidget(self.connect_btn)

        self.disconnect_btn = QPushButton("Disconnect", self)
        self.disconnect_btn.setStyleSheet(danger_btn_css)
        self.disconnect_btn.setVisible(False)
        self.disconnect_btn.clicked.connect(self.disconnect_requested.emit)
        status_row.addWidget(self.disconnect_btn)

        self.refresh_btn = QPushButton(self)
        self.refresh_btn.setFixedSize(22, 22)
        self.refresh_btn.setIcon(make_hud_icon("refresh", color="#83BFCB", size=14))
        self.refresh_btn.setIconSize(QSize(14, 14))
        self.refresh_btn.setToolTip("Refresh Antigravity auth status & models")
        self.refresh_btn.setStyleSheet(btn_css)
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        status_row.addWidget(self.refresh_btn)

        root.addLayout(status_row)

    def _on_provider_combo_changed(self, _index: int) -> None:
        if self._syncing_combos:
            return
        prov = str(self.provider_combo.currentData() or "auto")
        self._update_model_combo_state(prov)
        self.provider_changed.emit(prov)

    def _on_model_combo_changed(self, _index: int) -> None:
        if self._syncing_combos:
            return
        model_id = str(self.model_combo.currentData() or "").strip()
        if model_id:
            self.model_changed.emit(model_id)

    def _update_model_combo_state(self, provider: str) -> None:
        is_agy = provider == "antigravity"
        self.model_combo.setEnabled(is_agy and self.model_combo.count() > 0)

    def set_provider(self, provider: str) -> None:
        self._syncing_combos = True
        try:
            idx = self.provider_combo.findData(provider)
            if idx >= 0:
                self.provider_combo.setCurrentIndex(idx)
            self._update_model_combo_state(provider)
        finally:
            self._syncing_combos = False

    def set_models(self, models: list[AntigravityModelInfo], selected_model_id: str = "") -> str:
        """Populate model QComboBox dynamically while preserving CLI model IDs as itemData."""
        self._syncing_combos = True
        try:
            self.model_combo.clear()
            for m in models:
                self.model_combo.addItem(m.display_name, m.model_id)
            chosen_id, _ = resolve_model_selection(models, selected_model_id)
            idx = self.model_combo.findData(chosen_id)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)
            self._update_model_combo_state(str(self.provider_combo.currentData() or "auto"))
            return chosen_id
        finally:
            self._syncing_combos = False

    def selected_provider(self) -> str:
        return str(self.provider_combo.currentData() or "auto")

    def selected_model_id(self) -> str:
        return str(self.model_combo.currentData() or "").strip()

    @Slot(object)
    def set_auth_status(self, status: AntigravityAuthStatus) -> None:
        if not status.cli_installed:
            self.auth_status_label.setText("Antigravity ✕ CLI Not Found")
            self.auth_status_label.setStyleSheet(
                "color: #FF5263; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
            )
            self.account_label.setText("Install `agy` CLI to enable")
            self.connect_btn.setVisible(True)
            self.connect_btn.setEnabled(False)
            self.connect_btn.setToolTip("Antigravity CLI (`agy`) executable was not found")
            self.disconnect_btn.setVisible(False)
            return

        if status.authenticated:
            self.auth_status_label.setText("Antigravity ● Connected")
            self.auth_status_label.setStyleSheet(
                "color: #00FF91; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
            )
            self.account_label.setText(status.account or "Authenticated")
            self.connect_btn.setVisible(False)
            self.disconnect_btn.setVisible(True)
            self.disconnect_btn.setEnabled(True)
        else:
            self.auth_status_label.setText("Antigravity ○ Disconnected")
            self.auth_status_label.setStyleSheet(
                "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
            )
            self.account_label.setText(status.error or "Not signed in")
            self.connect_btn.setVisible(True)
            self.connect_btn.setEnabled(True)
            self.connect_btn.setToolTip("Sign in with Google via `agy login`")
            self.disconnect_btn.setVisible(False)

    def set_auth_busy(self, busy: bool, message: str = "") -> None:
        if busy:
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(False)
            if message:
                self.account_label.setText(message)
        else:
            self.connect_btn.setEnabled(True)
            self.disconnect_btn.setEnabled(True)

    def set_conversation_id(self, conversation_id: str) -> None:
        cid = (conversation_id or "").strip()
        if cid:
            self.session_label.setText(f"Session {cid[:8]}")
            self.session_label.setVisible(True)
            self.new_session_btn.setVisible(True)
        else:
            self.session_label.setVisible(False)
            self.new_session_btn.setVisible(False)

    def set_execution_state(self, state: str, *, busy: bool | None = None) -> None:
        color_map = {
            "Ready": "#00E5FF",
            "Thinking": "#FF9D35",
            "Executing Tools": "#00FFD1",
            "Completed": "#00FF91",
            "Failed": "#FF5263",
            "Cancelled": "#83BFCB",
        }
        col = color_map.get(state, "#00E5FF")
        self.exec_status_label.setText(state)
        self.exec_status_label.setStyleSheet(
            f"color: {col}; background-color: #071622; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 1px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        if busy is not None:
            self._busy = busy
            self.send_btn.setEnabled(not busy)
            self.cancel_btn.setVisible(busy)

    def begin_stream(self, req_id: str, query: str, model_id: str = "") -> None:
        self._active_req_id = req_id
        self._acc_text = ""
        self._summary_text = ""
        self._summary_title = f"ANTIGRAVITY // {model_id or 'STREAM'} — {query[:44]}"
        self._manually_hidden_while_hovered = False
        self._tool_items_by_step.clear()
        self.tool_list.clear()
        self.tool_list.setVisible(False)
        self.error_banner.clear()
        self.error_banner.setVisible(False)
        self.error_scroll.setVisible(False)
        self.response_view.clear()
        self.drawer_title_label.setText(self._summary_title)
        self.toggle_output_btn.setVisible(True)
        self.set_execution_state("Thinking", busy=True)
        if self._hovered:
            self._animate_drawer_open(animated=True)
        else:
            self.output_drawer.setVisible(False)
        self.layout_size_changed.emit()

    def prepare_summary(self, query: str) -> None:
        """Reset stream buffers for a non-streaming agent turn while preserving clean summary metadata."""
        self._acc_text = ""
        self._summary_text = ""
        self._summary_title = f"AGENT RESPONSE // {query[:44]}" if query else "AGENT RESPONSE // SUMMARY"
        self._manually_hidden_while_hovered = False
        self._tool_items_by_step.clear()
        self.tool_list.clear()
        self.tool_list.setVisible(False)
        self.error_banner.clear()
        self.error_banner.setVisible(False)
        self.error_scroll.setVisible(False)
        self.response_view.clear()
        self.drawer_title_label.setText(self._summary_title)

    def _render_response_content(self) -> None:
        if self._acc_text and self._summary_text and self._summary_text not in self._acc_text:
            md = f"**Summary:** {self._summary_text}\n\n---\n\n{self._acc_text}"
        elif self._acc_text:
            md = self._acc_text
        elif self._summary_text:
            md = self._summary_text
        else:
            md = ""
        if md:
            self.response_view.setHtml(render_scifi_summary_html(md))
        else:
            self.response_view.clear()

    def set_summary(self, summary: str, *, title: str = "", show_drawer: bool = False) -> None:
        """Store an agent/workspace summary so hovering reveals it in the response panel."""
        cleaned = (summary or "").strip()
        self._summary_text = cleaned
        if title:
            self._summary_title = title.strip()
        if self._summary_title:
            self.drawer_title_label.setText(self._summary_title)
        if cleaned:
            self.toggle_output_btn.setVisible(True)
            self._render_response_content()
        if show_drawer and self._hovered and not self._manually_hidden_while_hovered and self.has_summary():
            self._animate_drawer_open(animated=True)

    def has_summary(self) -> bool:
        return bool(
            self._summary_text
            or self._acc_text
            or self.tool_list.count() > 0
            or self.response_view.toPlainText().strip()
            or self._intel_tabs
        )

    def attach_intel_hud_tab(self, category: str, hud: QWidget) -> None:
        """Embed an intelligence HUD (intent, performance, terminal, context, neural_graph) as a tab."""
        label = self._INTEL_TAB_LABELS.get(category)
        if not label:
            return
        if self._intel_tabs.get(category) is hud:
            return
        if hasattr(hud, "set_embedded_mode"):
            hud.set_embedded_mode(True)
        old = self._intel_tabs.pop(category, None)
        if old is not None:
            old_idx = self.drawer_tabs.indexOf(old)
            if old_idx >= 0:
                self.drawer_tabs.removeTab(old_idx)

        # Insert in deterministic order after Summary (index 0)
        insert_idx = 1
        target_pos = self._INTEL_TAB_ORDER.index(category)
        for cat in self._INTEL_TAB_ORDER[:target_pos]:
            existing_w = self._intel_tabs.get(cat)
            if existing_w is not None:
                ex_idx = self.drawer_tabs.indexOf(existing_w)
                if ex_idx >= 0:
                    insert_idx = max(insert_idx, ex_idx + 1)

        self.drawer_tabs.insertTab(insert_idx, hud, label)
        self._intel_tabs[category] = hud
        hud.setVisible(True)
        self._sync_tab_size_policies()
        self.toggle_output_btn.setVisible(True)
        if self._hovered and not self._manually_hidden_while_hovered and not self.output_drawer.isVisible():
            self._animate_drawer_open(animated=True)

    def focus_intel_hud_tab(self, category: str) -> None:
        widget = self._intel_tabs.get(category)
        if widget is not None:
            self.drawer_tabs.setCurrentWidget(widget)

    def focus_summary_tab(self) -> None:
        self.drawer_tabs.setCurrentWidget(self._summary_tab)

    def _sync_tab_size_policies(self) -> None:
        cur = self.drawer_tabs.currentWidget()
        for i in range(self.drawer_tabs.count()):
            w = self.drawer_tabs.widget(i)
            if w is None:
                continue
            if w is cur:
                w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            else:
                w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def _on_drawer_tab_changed(self, _index: int) -> None:
        self._sync_tab_size_policies()
        if self.output_drawer.isVisible() and not self._animating_close:
            self._animate_drawer_open(animated=False)

    def _summary_content_height(self) -> int:
        vp_w = max(420, self.response_view.viewport().width() or (self.width() - 48))
        self.response_view.document().setTextWidth(float(vp_w))
        doc_h = int(self.response_view.document().documentLayout().documentSize().height()) + 20
        chrome_h = 68  # drawer header + tab bar + margins
        desired = doc_h + chrome_h
        max_h = 460 if self._expanded_output else 340
        return max(118, min(max_h, desired))

    def _drawer_target_height(self) -> int:
        if self.drawer_tabs.currentWidget() is self._summary_tab:
            return self._summary_content_height()
        return 380 if self._expanded_output else 280

    def _sync_open_drawer_height(self) -> None:
        if not self.output_drawer.isVisible() or self._animating_close:
            return
        if self._drawer_anim is not None and self._drawer_anim.state() == QPropertyAnimation.State.Running:
            return
        target_h = self._drawer_target_height()
        self.output_drawer.setMaximumHeight(target_h)
        self.layout_size_changed.emit()

    def _on_drawer_anim_finished(self) -> None:
        if self._animating_close:
            self._animating_close = False
            self.output_drawer.setVisible(False)
            self.output_drawer.setMaximumHeight(16777215)
            self.layout_size_changed.emit()
        else:
            self.output_drawer.setMaximumHeight(self._drawer_target_height())
            self.layout_size_changed.emit()

    def _animate_drawer_open(self, *, animated: bool = True) -> None:
        if not self.has_summary():
            return
        self._animating_close = False
        self._sync_tab_size_policies()
        target_h = self._drawer_target_height()
        if not self.output_drawer.isVisible():
            self.output_drawer.setMaximumHeight(0 if animated and os.environ.get("QT_QPA_PLATFORM") != "offscreen" else target_h)
            self.output_drawer.setVisible(True)
        if not animated or self._drawer_anim is None or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self.output_drawer.setMaximumHeight(target_h)
            self.layout_size_changed.emit()
            return
        cur_h = self.output_drawer.height() if self.output_drawer.isVisible() else 0
        self._drawer_anim.stop()
        self._drawer_anim.setStartValue(max(0, cur_h))
        self._drawer_anim.setEndValue(target_h)
        self._drawer_anim.start()

    def _animate_drawer_close(self, *, animated: bool = True) -> None:
        if not self.output_drawer.isVisible():
            return
        if not animated or self._drawer_anim is None or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._animating_close = False
            self._drawer_anim.stop() if self._drawer_anim is not None else None
            self.output_drawer.setVisible(False)
            self.output_drawer.setMaximumHeight(16777215)
            self.layout_size_changed.emit()
            return
        cur_h = max(1, self.output_drawer.height() or self._drawer_target_height())
        self._animating_close = True
        self._drawer_anim.stop()
        self._drawer_anim.setStartValue(cur_h)
        self._drawer_anim.setEndValue(0)
        self._drawer_anim.start()

    def set_hovered(self, hovered: bool) -> None:
        """Show summary panel only when hovered on bottom searchbar or summary panel."""
        self._hovered = hovered
        if hovered:
            if not self._manually_hidden_while_hovered and self.has_summary():
                self._render_response_content()
                if self._summary_title:
                    self.drawer_title_label.setText(self._summary_title)
                self.toggle_output_btn.setVisible(True)
                self._animate_drawer_open(animated=True)
        else:
            self._manually_hidden_while_hovered = False
            self._animate_drawer_close(animated=True)

    def show_summary_on_hover(self) -> bool:
        """Reveal the response panel on searchbar hover if a summary/response exists."""
        self._hovered = True
        if self._manually_hidden_while_hovered or not self.has_summary():
            return False
        self._render_response_content()
        if self._summary_title:
            self.drawer_title_label.setText(self._summary_title)
        self.toggle_output_btn.setVisible(True)
        self._animate_drawer_open(animated=True)
        return True

    def hide_hover_summary(self) -> None:
        """Collapse the response panel downward when hover leaves searchbar and summary panel."""
        self._hovered = False
        self._manually_hidden_while_hovered = False
        self._animate_drawer_close(animated=True)

    def append_stream_text(self, accumulated_text: str) -> None:
        self._acc_text = accumulated_text or ""
        self._render_response_content()
        sb = self.response_view.verticalScrollBar()
        sb.setValue(sb.maximum())
        self.toggle_output_btn.setVisible(True)
        if self._hovered and not self._manually_hidden_while_hovered:
            if not self.output_drawer.isVisible():
                self._animate_drawer_open(animated=True)
            else:
                self._sync_open_drawer_height()

    def add_tool_event(self, ev: dict[str, Any]) -> None:
        tool_name = str(ev.get("tool") or "tool")
        status = str(ev.get("status") or "running").lower()
        step_key = f"{ev.get('step_index')}:{tool_name}"

        if status == "running":
            text = f"[TOOL · RUNNING] {tool_name}"
        elif status == "completed":
            dur = ev.get("duration_seconds")
            dur_s = f" ({dur:.1f}s)" if isinstance(dur, (int, float)) else ""
            text = f"[TOOL · DONE] {tool_name}{dur_s}"
        else:
            err = str(ev.get("error") or "Tool execution failed")
            text = f"[TOOL · ERROR] {tool_name} — {err}"

        item = self._tool_items_by_step.get(step_key)
        if item is None:
            item = QListWidgetItem(text)
            self._tool_items_by_step[step_key] = item
            self.tool_list.addItem(item)
        else:
            item.setText(text)

        if status == "error":
            item.setForeground(Qt.GlobalColor.red)
            self.show_error(str(ev.get("error") or f"Tool `{tool_name}` failed."))
        if not self._tools_tab_added:
            self.drawer_tabs.addTab(self._tools_tab, "Tools")
            self._tools_tab_added = True
            self._sync_tab_size_policies()
        self.tool_list.setVisible(True)
        self.tool_list.scrollToBottom()
        self.toggle_output_btn.setVisible(True)
        if self._hovered and not self._manually_hidden_while_hovered and not self.output_drawer.isVisible():
            self._animate_drawer_open(animated=True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.output_drawer.isVisible() and self.drawer_tabs.currentWidget() is self._summary_tab and not self._animating_close:
            self._sync_open_drawer_height()

    def show_error(self, error_msg: str) -> None:
        cleaned = (error_msg or "").strip()
        if not cleaned:
            return
        self.error_banner.setText(cleaned)
        self.error_banner.setVisible(True)
        self.error_scroll.setVisible(True)
        self.toggle_output_btn.setVisible(True)
        self.layout_size_changed.emit()

    def finish_stream(self, final_text: str = "", *, title: str = "") -> None:
        summary = (final_text or "").strip()
        if summary:
            self._summary_text = summary
        elif self._acc_text and not self._summary_text:
            self._summary_text = self._acc_text.strip()
        if title:
            self._summary_title = title.strip()
        if self._summary_text:
            self.toggle_output_btn.setVisible(True)
            if not self._acc_text:
                self._acc_text = self._summary_text
            self._render_response_content()
            if self._summary_title:
                self.drawer_title_label.setText(self._summary_title)
        self.error_banner.clear()
        self.error_banner.setVisible(False)
        self.error_scroll.setVisible(False)
        self.set_execution_state("Completed", busy=False)
        if self._hovered and not self._manually_hidden_while_hovered and self.has_summary():
            self._animate_drawer_open(animated=True)
        self.layout_size_changed.emit()

    def fail_stream(self, error_msg: str) -> None:
        self.set_execution_state("Failed", busy=False)
        self.show_error(error_msg)

    def cancel_stream(self) -> None:
        self.set_execution_state("Cancelled", busy=False)
        self.layout_size_changed.emit()

    def toggle_output_expanded(self) -> None:
        self._expanded_output = not self._expanded_output
        if self._expanded_output:
            self.response_view.setMinimumHeight(180)
            self.response_view.setMaximumHeight(420)
            self.expand_output_btn.setText("Compact")
        else:
            self.response_view.setMinimumHeight(64)
            self.response_view.setMaximumHeight(300)
            self.expand_output_btn.setText("Expand")
        if self._hovered and not self._manually_hidden_while_hovered and self.has_summary():
            self._animate_drawer_open(animated=True)
        self.layout_size_changed.emit()

    def hide_output_drawer(self, *, animated: bool = True) -> None:
        if self._hovered:
            self._manually_hidden_while_hovered = True
        self._animate_drawer_close(animated=animated)

    def _toggle_drawer_visibility(self) -> None:
        if self.output_drawer.isVisible() and not self._animating_close:
            self.hide_output_drawer(animated=True)
        elif self._hovered and self.has_summary():
            self._manually_hidden_while_hovered = False
            self._animate_drawer_open(animated=True)

    def _copy_response(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.response_view.toPlainText() or self._summary_text or self._acc_text)
