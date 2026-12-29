"""Unified Nexus OS / AgentFlow Studio sci-fi theme definitions and QSS builder."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeSpec:
    name: str
    label: str
    bg_root: str
    bg_panel: str
    bg_card: str
    accent: str
    emerald: str
    violet: str
    amber: str
    danger: str
    text_primary: str
    text_muted: str
    border: str


THEMES: dict[str, ThemeSpec] = {
    "jarvis_hud": ThemeSpec(
        name="jarvis_hud",
        label="J.A.R.V.I.S. HOLOGRAPHIC",
        bg_root="#061019",
        bg_panel="#071622",
        bg_card="#0B1E2E",
        accent="#00E5FF",
        emerald="#00FFD1",
        violet="#00B8D4",
        amber="#FF9D35",
        danger="#FF5263",
        text_primary="#E8FCFF",
        text_muted="#83BFCB",
        border="#13475E",
    ),
    "obsidian_neural": ThemeSpec(
        name="obsidian_neural",
        label="OBSIDIAN NEURAL",
        bg_root="#050608",
        bg_panel="#080B11",
        bg_card="#0C111A",
        accent="#58A6FF",
        emerald="#10F5A0",
        violet="#8B7CFF",
        amber="#FFB454",
        danger="#F43F5E",
        text_primary="#F1F5F9",
        text_muted="#7A899E",
        border="#1B2433",
    ),
    "cyber_cyan": ThemeSpec(
        name="cyber_cyan",
        label="CYBER CYAN",
        bg_root="#040911",
        bg_panel="#08111E",
        bg_card="#0C182A",
        accent="#00F0FF",
        emerald="#00FF9F",
        violet="#818CF8",
        amber="#FFB020",
        danger="#FF2A6D",
        text_primary="#E2F4FF",
        text_muted="#6E94B2",
        border="#14324D",
    ),
    "crimson_kernel": ThemeSpec(
        name="crimson_kernel",
        label="CRIMSON KERNEL",
        bg_root="#050507",
        bg_panel="#0A090C",
        bg_card="#110D12",
        accent="#F43F5E",
        emerald="#10F5A0",
        violet="#A855F7",
        amber="#FB923C",
        danger="#FF1744",
        text_primary="#F8FAFC",
        text_muted="#8A7680",
        border="#2A1820",
    ),
    "amber_breaker": ThemeSpec(
        name="amber_breaker",
        label="AMBER BREAKER",
        bg_root="#090704",
        bg_panel="#110D07",
        bg_card="#181209",
        accent="#FFB454",
        emerald="#34D399",
        violet="#F97316",
        amber="#FDE68A",
        danger="#FF3B30",
        text_primary="#FFF3DB",
        text_muted="#A3875D",
        border="#362611",
    ),
}


def build_jarvis_stylesheet(t: ThemeSpec) -> str:
    """Build futuristic holographic J.A.R.V.I.S. QSS."""
    return build_nexus_stylesheet(t)


def build_nexus_stylesheet(t: ThemeSpec) -> str:
    """Build sleek holographic sci-fi QSS for Octopus J.A.R.V.I.S. HUD & Console."""
    return f"""
    QMainWindow, QWidget {{
        background-color: {t.bg_root};
        color: {t.text_primary};
        font-family: "Cascadia Mono", "Consolas", "Segoe UI", monospace;
        font-size: 12px;
    }}
    QScrollArea, QScrollArea > QWidget > QWidget {{
        background-color: transparent;
        border: none;
    }}
    QFrame[nexusRole="panel"] {{
        background-color: {t.bg_panel};
        border: 1px solid {t.border};
        border-radius: 10px;
    }}
    QFrame[nexusRole="card"] {{
        background-color: {t.bg_card};
        border: 1px solid {t.border};
        border-radius: 10px;
    }}
    QFrame[nexusRole="card"]:hover {{
        border: 1px solid {t.accent};
    }}
    QFrame[nexusRole="kpiCard"] {{
        background-color: {t.bg_card};
        border: 1px solid {t.border};
        border-top: 2px solid {t.accent};
        border-radius: 10px;
    }}
    QFrame[nexusRole="kpiCard"]:hover {{
        border: 1px solid {t.emerald};
        border-top: 2px solid {t.emerald};
        background-color: {t.bg_panel};
    }}
    QToolTip {{
        background-color: {t.bg_panel};
        color: {t.text_primary};
        border: 1px solid {t.accent};
        padding: 4px 8px;
        font-size: 11px;
    }}
    QTabWidget::pane {{
        border: 1px solid {t.border};
        border-radius: 8px;
        background-color: {t.bg_panel};
    }}
    QTabBar::tab {{
        background-color: {t.bg_card};
        color: {t.text_muted};
        border: 1px solid {t.border};
        padding: 6px 14px;
        margin-right: 4px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
    }}
    QTabBar::tab:selected {{
        color: {t.emerald};
        border-color: {t.accent};
        background-color: {t.bg_panel};
    }}
    QFrame[nexusRole="hero"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {t.bg_panel}, stop:0.55 {t.bg_card}, stop:1 #041928);
        border: 1px solid {t.accent};
        border-top: 2px solid {t.emerald};
        border-radius: 12px;
    }}
    QLabel[nexusTone="brand"] {{
        font-family: "Segoe UI", sans-serif;
        font-size: 16px;
        font-weight: 800;
        color: {t.text_primary};
        letter-spacing: 1px;
        background: transparent;
    }}
    QLabel[nexusTone="heroTitle"] {{
        font-family: "Segoe UI", sans-serif;
        font-size: 24px;
        font-weight: 800;
        color: {t.text_primary};
        letter-spacing: 1px;
        background: transparent;
    }}
    QLabel[nexusTone="tag"] {{
        color: {t.accent};
        font-size: 10px;
        font-weight: bold;
        letter-spacing: 1.5px;
        background: transparent;
    }}
    QLabel[nexusTone="online"] {{
        color: {t.emerald};
        font-size: 11px;
        font-weight: bold;
        letter-spacing: 1.1px;
        background: transparent;
    }}
    QLabel[nexusTone="kpi"] {{
        font-family: "Segoe UI", sans-serif;
        font-size: 22px;
        font-weight: bold;
        color: {t.text_primary};
        background: transparent;
    }}
    QLabel[nexusTone="muted"] {{
        color: {t.text_muted};
        font-size: 10.5px;
        background: transparent;
    }}
    QLabel[nexusTone="chip"] {{
        background-color: {t.bg_root};
        color: {t.accent};
        border: 1px solid {t.border};
        border-radius: 4px;
        padding: 3px 8px;
        font-size: 10px;
        font-weight: bold;
    }}
    QPushButton {{
        background-color: {t.bg_panel};
        color: {t.text_primary};
        border: 1px solid {t.border};
        border-radius: 7px;
        padding: 7px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border: 1px solid {t.accent};
        color: {t.accent};
        background-color: {t.bg_card};
    }}
    QPushButton:pressed {{
        background-color: {t.accent};
        color: {t.bg_root};
    }}
    QPushButton[nexusBtn="primary"] {{
        background-color: {t.bg_card};
        color: {t.emerald};
        border: 1px solid {t.emerald};
    }}
    QPushButton[nexusBtn="primary"]:hover {{
        background-color: {t.emerald};
        color: {t.bg_root};
    }}
    QPushButton[nexusBtn="accent"] {{
        background-color: {t.bg_card};
        color: {t.accent};
        border: 1px solid {t.accent};
    }}
    QPushButton[nexusBtn="accent"]:hover {{
        background-color: {t.accent};
        color: {t.bg_root};
    }}
    QPushButton[nexusBtn="danger"] {{
        background-color: {t.bg_card};
        color: {t.danger};
        border: 1px solid {t.danger};
    }}
    QPushButton[nexusBtn="danger"]:hover {{
        background-color: {t.danger};
        color: #FFFFFF;
    }}
    QPushButton[nexusBtn="icon"] {{
        padding: 0px;
        text-align: center;
        font-size: 13px;
        font-weight: 700;
        border-radius: 7px;
        background-color: {t.bg_card};
        color: {t.accent};
        border: 1px solid {t.border};
    }}
    QPushButton[nexusBtn="icon"]:hover {{
        border: 1px solid {t.emerald};
        color: {t.emerald};
        background-color: {t.bg_panel};
    }}
    QPushButton[nexusBtn="pill"] {{
        padding: 4px 10px;
        font-size: 10.5px;
        font-weight: 700;
        border-radius: 6px;
    }}
    QPushButton[nexusBtn="chipFilter"] {{
        padding: 2px 7px;
        font-size: 9.5px;
        font-weight: 700;
        border-radius: 4px;
        background-color: {t.bg_root};
        color: {t.text_muted};
        border: 1px solid {t.border};
    }}
    QPushButton[nexusBtn="chipFilter"]:checked {{
        color: {t.emerald};
        border: 1px solid {t.emerald};
        background-color: {t.bg_card};
    }}
    QPushButton[nexusBtn="nav"] {{
        text-align: left;
        padding: 8px 11px;
        border-radius: 7px;
        border: 1px solid transparent;
        background-color: transparent;
        color: {t.text_muted};
        font-size: 11px;
    }}
    QPushButton[nexusBtn="nav"]:hover {{
        background-color: {t.bg_card};
        color: {t.text_primary};
        border: 1px solid {t.border};
    }}
    QPushButton[nexusBtn="nav"]:checked {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 rgba(0, 229, 255, 0.22), stop:1 {t.bg_card});
        color: {t.emerald};
        border: 1px solid {t.accent};
        border-left: 3px solid {t.emerald};
        font-weight: 700;
    }}
    QCheckBox {{
        color: {t.text_primary};
        spacing: 8px;
        background: transparent;
        font-size: 11.5px;
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1px solid {t.border};
        background-color: {t.bg_root};
    }}
    QCheckBox::indicator:hover {{
        border: 1px solid {t.accent};
    }}
    QCheckBox::indicator:checked {{
        background-color: {t.emerald};
        border: 1px solid {t.emerald};
    }}
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {{
        background-color: {t.bg_root};
        color: {t.text_primary};
        border: 1px solid {t.border};
        border-radius: 6px;
        padding: 6px 9px;
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus {{
        border: 1px solid {t.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {t.bg_panel};
        color: {t.text_primary};
        border: 1px solid {t.accent};
        selection-background-color: {t.bg_card};
        selection-color: {t.emerald};
    }}
    QTableWidget, QListWidget {{
        background-color: {t.bg_root};
        alternate-background-color: {t.bg_card};
        gridline-color: {t.border};
        border: 1px solid {t.border};
        border-radius: 6px;
        color: {t.text_primary};
    }}
    QHeaderView::section {{
        background-color: {t.bg_panel};
        color: {t.accent};
        border: 1px solid {t.border};
        padding: 6px;
        font-size: 10px;
        font-weight: bold;
    }}
    QProgressBar {{
        background-color: {t.bg_root};
        border: 1px solid {t.border};
        border-radius: 3px;
        height: 7px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.emerald}, stop:1 {t.accent});
        border-radius: 2px;
    }}
    QSlider::groove:horizontal {{
        background: {t.bg_root};
        border: 1px solid {t.border};
        height: 6px;
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.emerald}, stop:1 {t.accent});
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {t.emerald};
        border: 1px solid {t.text_primary};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{
        background: {t.accent};
    }}
    QTabWidget::pane {{
        border: 1px solid {t.border};
        background-color: {t.bg_panel};
        border-radius: 8px;
    }}
    QTabBar::tab {{
        background-color: {t.bg_root};
        color: {t.text_muted};
        border: 1px solid {t.border};
        padding: 7px 14px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        margin-right: 4px;
    }}
    QTabBar::tab:selected {{
        background-color: {t.bg_card};
        color: {t.emerald};
        border-color: {t.emerald};
    }}
    QMenuBar {{
        background-color: {t.bg_panel};
        color: {t.text_muted};
        border-bottom: 1px solid {t.border};
    }}
    QMenuBar::item:selected {{
        background-color: {t.bg_card};
        color: {t.emerald};
    }}
    QMenu {{
        background-color: {t.bg_panel};
        color: {t.text_primary};
        border: 1px solid {t.border};
    }}
    QMenu::item:selected {{
        background-color: {t.bg_card};
        color: {t.emerald};
    }}
    QScrollBar:vertical {{
        background: {t.bg_root};
        width: 7px;
        border-radius: 3px;
    }}
    QScrollBar::handle:vertical {{
        background: {t.border};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {t.accent};
    }}
    """
