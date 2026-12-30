"""Unified Neural Command Center design tokens, theme definitions, and QSS builder."""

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
    bg_elevated: str = "#10283D"
    bg_input: str = "#050D15"
    border_subtle: str = "#0E3144"
    text_secondary: str = "#B4D6E0"
    font_ui: str = '"Segoe UI", "Inter", sans-serif'
    font_mono: str = '"Cascadia Mono", "Consolas", monospace'
    radius_sm: int = 6
    radius_md: int = 8
    radius_lg: int = 10


THEMES: dict[str, ThemeSpec] = {
    "jarvis_hud": ThemeSpec(
        name="jarvis_hud",
        label="J.A.R.V.I.S. Holographic",
        bg_root="#060E17",
        bg_panel="#081421",
        bg_card="#0C1C2C",
        bg_elevated="#11273C",
        bg_input="#050B13",
        accent="#22D3EE",
        emerald="#14E8C1",
        violet="#38BDF8",
        amber="#F59E0B",
        danger="#EF4444",
        text_primary="#ECF8FC",
        text_secondary="#B8DCE6",
        text_muted="#7DA3B3",
        border="#163E54",
        border_subtle="#102C3D",
    ),
    "obsidian_neural": ThemeSpec(
        name="obsidian_neural",
        label="Obsidian Neural",
        bg_root="#06080C",
        bg_panel="#0A0E15",
        bg_card="#0F1520",
        bg_elevated="#161F2E",
        bg_input="#05070B",
        accent="#38BDF8",
        emerald="#10B981",
        violet="#818CF8",
        amber="#F59E0B",
        danger="#F43F5E",
        text_primary="#F1F5F9",
        text_secondary="#CBD5E1",
        text_muted="#7D8CA1",
        border="#1E293B",
        border_subtle="#151E2C",
    ),
    "cyber_cyan": ThemeSpec(
        name="cyber_cyan",
        label="Cyber Cyan",
        bg_root="#040912",
        bg_panel="#071120",
        bg_card="#0B192E",
        bg_elevated="#10233F",
        bg_input="#03070E",
        accent="#00E5FF",
        emerald="#00E5A3",
        violet="#6366F1",
        amber="#F59E0B",
        danger="#FB3768",
        text_primary="#E6F6FF",
        text_secondary="#B2D4EA",
        text_muted="#7094B2",
        border="#143352",
        border_subtle="#0E253D",
    ),
    "crimson_kernel": ThemeSpec(
        name="crimson_kernel",
        label="Crimson Kernel",
        bg_root="#070609",
        bg_panel="#0D0B10",
        bg_card="#141018",
        bg_elevated="#1D1622",
        bg_input="#050407",
        accent="#F43F5E",
        emerald="#10B981",
        violet="#A855F7",
        amber="#FB923C",
        danger="#EF4444",
        text_primary="#F8FAFC",
        text_secondary="#D6CCD2",
        text_muted="#947F8A",
        border="#2E1C25",
        border_subtle="#21141B",
    ),
    "amber_breaker": ThemeSpec(
        name="amber_breaker",
        label="Amber Breaker",
        bg_root="#090704",
        bg_panel="#110D08",
        bg_card="#18130B",
        bg_elevated="#221B10",
        bg_input="#070503",
        accent="#F59E0B",
        emerald="#2DD4BF",
        violet="#FB923C",
        amber="#FBBF24",
        danger="#EF4444",
        text_primary="#FFF6E5",
        text_secondary="#E2CFA9",
        text_muted="#9E865F",
        border="#382914",
        border_subtle="#281D0E",
    ),
}


def build_jarvis_stylesheet(t: ThemeSpec) -> str:
    """Build futuristic holographic J.A.R.V.I.S. QSS."""
    return build_nexus_stylesheet(t)


def build_nexus_stylesheet(t: ThemeSpec) -> str:
    """Build clean, consistent Neural Command Center QSS for Octopus."""
    return f"""
    QMainWindow, QWidget {{
        background-color: {t.bg_root};
        color: {t.text_primary};
        font-family: {t.font_ui};
        font-size: 12.5px;
    }}
    QScrollArea, QScrollArea > QWidget > QWidget {{
        background-color: transparent;
        border: none;
    }}
    QFrame[nexusRole="panel"] {{
        background-color: {t.bg_panel};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_lg}px;
    }}
    QFrame[nexusRole="sidebar"] {{
        background-color: {t.bg_panel};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_lg}px;
    }}
    QFrame[nexusRole="topbar"] {{
        background-color: {t.bg_panel};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_lg}px;
    }}
    QFrame[nexusRole="card"] {{
        background-color: {t.bg_card};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_md}px;
    }}
    QFrame[nexusRole="card"][interactive="true"]:hover {{
        border: 1px solid {t.border};
        background-color: {t.bg_elevated};
    }}
    QFrame[nexusRole="subtleCard"] {{
        background-color: {t.bg_input};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_md}px;
    }}
    QFrame[nexusRole="kpiCard"] {{
        background-color: {t.bg_card};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_md}px;
    }}
    QFrame[nexusRole="kpiCard"]:hover {{
        border: 1px solid {t.accent};
        background-color: {t.bg_elevated};
    }}
    QFrame[nexusRole="hero"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {t.bg_panel}, stop:0.6 {t.bg_card}, stop:1 {t.bg_elevated});
        border: 1px solid {t.border};
        border-radius: {t.radius_lg}px;
    }}
    QFrame[nexusRole="divider"] {{
        background-color: {t.border_subtle};
        max-height: 1px;
        min-height: 1px;
        border: none;
    }}
    QToolTip {{
        background-color: {t.bg_elevated};
        color: {t.text_primary};
        border: 1px solid {t.border};
        border-radius: 5px;
        padding: 5px 8px;
        font-family: {t.font_ui};
        font-size: 11.5px;
    }}
    QLabel {{
        background: transparent;
    }}
    QLabel[nexusTone="brand"] {{
        font-family: {t.font_ui};
        font-size: 14px;
        font-weight: 700;
        color: {t.text_primary};
        letter-spacing: 0.6px;
    }}
    QLabel[nexusTone="pageTitle"] {{
        font-family: {t.font_ui};
        font-size: 20px;
        font-weight: 700;
        color: {t.text_primary};
    }}
    QLabel[nexusTone="heroTitle"] {{
        font-family: {t.font_ui};
        font-size: 18px;
        font-weight: 700;
        color: {t.text_primary};
    }}
    QLabel[nexusTone="sectionTitle"] {{
        font-family: {t.font_ui};
        font-size: 13.5px;
        font-weight: 600;
        color: {t.text_primary};
    }}
    QLabel[nexusTone="tag"] {{
        font-family: {t.font_ui};
        color: {t.text_muted};
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.9px;
    }}
    QLabel[nexusTone="online"] {{
        color: {t.emerald};
        font-size: 11.5px;
        font-weight: 600;
    }}
    QLabel[nexusTone="accent"] {{
        color: {t.accent};
        font-size: 11.5px;
        font-weight: 600;
    }}
    QLabel[nexusTone="amber"] {{
        color: {t.amber};
        font-size: 11.5px;
        font-weight: 600;
    }}
    QLabel[nexusTone="danger"] {{
        color: {t.danger};
        font-size: 11.5px;
        font-weight: 600;
    }}
    QLabel[nexusTone="kpi"] {{
        font-family: {t.font_ui};
        font-size: 21px;
        font-weight: 700;
        color: {t.text_primary};
    }}
    QLabel[nexusTone="muted"] {{
        color: {t.text_muted};
        font-size: 11.5px;
    }}
    QLabel[nexusTone="secondary"] {{
        color: {t.text_secondary};
        font-size: 12px;
    }}
    QLabel[nexusTone="mono"] {{
        font-family: {t.font_mono};
        color: {t.text_secondary};
        font-size: 11.5px;
    }}
    QLabel[nexusTone="chip"] {{
        background-color: {t.bg_input};
        color: {t.accent};
        border: 1px solid {t.border};
        border-radius: 5px;
        padding: 2px 8px;
        font-family: {t.font_mono};
        font-size: 10.5px;
        font-weight: 600;
    }}
    QLabel[nexusTone="badge"] {{
        background-color: {t.bg_elevated};
        color: {t.text_secondary};
        border: 1px solid {t.border};
        border-radius: 10px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {t.bg_elevated};
        color: {t.text_primary};
        border: 1px solid {t.border};
        border-radius: {t.radius_sm}px;
        padding: 6px 12px;
        font-family: {t.font_ui};
        font-size: 12px;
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
    QPushButton:disabled {{
        color: {t.text_muted};
        background-color: {t.bg_panel};
        border-color: {t.border_subtle};
    }}
    QPushButton[nexusBtn="primary"] {{
        background-color: rgba(34, 211, 238, 0.14);
        color: {t.accent};
        border: 1px solid {t.accent};
    }}
    QPushButton[nexusBtn="primary"]:hover {{
        background-color: {t.accent};
        color: {t.bg_root};
    }}
    QPushButton[nexusBtn="success"] {{
        background-color: rgba(20, 232, 193, 0.14);
        color: {t.emerald};
        border: 1px solid {t.emerald};
    }}
    QPushButton[nexusBtn="success"]:hover {{
        background-color: {t.emerald};
        color: {t.bg_root};
    }}
    QPushButton[nexusBtn="accent"] {{
        background-color: {t.bg_card};
        color: {t.accent};
        border: 1px solid {t.border};
    }}
    QPushButton[nexusBtn="accent"]:hover {{
        border: 1px solid {t.accent};
        background-color: {t.bg_elevated};
    }}
    QPushButton[nexusBtn="ghost"] {{
        background-color: transparent;
        color: {t.text_secondary};
        border: 1px solid transparent;
    }}
    QPushButton[nexusBtn="ghost"]:hover {{
        background-color: {t.bg_elevated};
        color: {t.text_primary};
        border: 1px solid {t.border_subtle};
    }}
    QPushButton[nexusBtn="danger"] {{
        background-color: rgba(239, 68, 68, 0.10);
        color: {t.danger};
        border: 1px solid rgba(239, 68, 68, 0.45);
    }}
    QPushButton[nexusBtn="danger"]:hover {{
        background-color: {t.danger};
        color: #FFFFFF;
        border-color: {t.danger};
    }}
    QPushButton[nexusBtn="icon"] {{
        padding: 0px;
        text-align: center;
        font-size: 13px;
        font-weight: 600;
        border-radius: {t.radius_sm}px;
        background-color: {t.bg_card};
        color: {t.text_secondary};
        border: 1px solid {t.border_subtle};
    }}
    QPushButton[nexusBtn="icon"]:hover {{
        border: 1px solid {t.accent};
        color: {t.accent};
        background-color: {t.bg_elevated};
    }}
    QPushButton[nexusBtn="icon"]:checked {{
        border: 1px solid {t.emerald};
        color: {t.emerald};
        background-color: rgba(20, 232, 193, 0.12);
    }}
    QPushButton[nexusBtn="pill"] {{
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 600;
        border-radius: {t.radius_sm}px;
    }}
    QPushButton[nexusBtn="chipFilter"] {{
        padding: 4px 10px;
        font-size: 11px;
        font-weight: 600;
        border-radius: 5px;
        background-color: {t.bg_input};
        color: {t.text_muted};
        border: 1px solid {t.border_subtle};
    }}
    QPushButton[nexusBtn="chipFilter"]:hover {{
        color: {t.text_primary};
        border-color: {t.border};
    }}
    QPushButton[nexusBtn="chipFilter"]:checked {{
        color: {t.accent};
        border: 1px solid {t.accent};
        background-color: rgba(34, 211, 238, 0.12);
    }}
    QPushButton[nexusBtn="nav"] {{
        text-align: left;
        padding: 8px 11px;
        border-radius: {t.radius_sm}px;
        border: 1px solid transparent;
        background-color: transparent;
        color: {t.text_secondary};
        font-size: 12.5px;
        font-weight: 500;
    }}
    QPushButton[nexusBtn="nav"]:hover {{
        background-color: {t.bg_card};
        color: {t.text_primary};
        border: 1px solid {t.border_subtle};
    }}
    QPushButton[nexusBtn="nav"]:checked {{
        background-color: rgba(34, 211, 238, 0.12);
        color: {t.accent};
        border: 1px solid {t.border};
        border-left: 3px solid {t.accent};
        font-weight: 600;
    }}
    QCheckBox {{
        color: {t.text_primary};
        spacing: 8px;
        background: transparent;
        font-size: 12px;
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1px solid {t.border};
        background-color: {t.bg_input};
    }}
    QCheckBox::indicator:hover {{
        border: 1px solid {t.accent};
    }}
    QCheckBox::indicator:checked {{
        background-color: {t.emerald};
        border: 1px solid {t.emerald};
    }}
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {{
        background-color: {t.bg_input};
        color: {t.text_primary};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_sm}px;
        padding: 6px 10px;
        font-family: {t.font_ui};
        font-size: 12.5px;
    }}
    QPlainTextEdit[nexusMono="true"], QTextEdit[nexusMono="true"] {{
        font-family: {t.font_mono};
        font-size: 11.5px;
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
        border: 1px solid {t.border};
        selection-background-color: {t.bg_elevated};
        selection-color: {t.accent};
    }}
    QTableWidget, QListWidget {{
        background-color: {t.bg_input};
        alternate-background-color: {t.bg_panel};
        gridline-color: {t.border_subtle};
        border: 1px solid {t.border_subtle};
        border-radius: {t.radius_md}px;
        color: {t.text_primary};
        outline: 0;
    }}
    QTableWidget::item, QListWidget::item {{
        padding: 6px 8px;
        border: none;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: rgba(34, 211, 238, 0.16);
        color: {t.text_primary};
    }}
    QHeaderView::section {{
        background-color: {t.bg_panel};
        color: {t.text_muted};
        border: none;
        border-bottom: 1px solid {t.border};
        border-right: 1px solid {t.border_subtle};
        padding: 7px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QProgressBar {{
        background-color: {t.bg_input};
        border: 1px solid {t.border_subtle};
        border-radius: 3px;
        height: 6px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.emerald}, stop:1 {t.accent});
        border-radius: 2px;
    }}
    QSlider::groove:horizontal {{
        background: {t.bg_input};
        border: 1px solid {t.border_subtle};
        height: 6px;
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.emerald}, stop:1 {t.accent});
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {t.accent};
        border: 1px solid {t.text_primary};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{
        background: {t.emerald};
    }}
    QTabWidget::pane {{
        border: 1px solid {t.border_subtle};
        background-color: {t.bg_panel};
        border-radius: {t.radius_md}px;
        padding: 6px;
    }}
    QTabBar::tab {{
        background-color: {t.bg_card};
        color: {t.text_muted};
        border: 1px solid {t.border_subtle};
        padding: 7px 14px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        margin-right: 4px;
        font-weight: 500;
    }}
    QTabBar::tab:hover {{
        color: {t.text_primary};
    }}
    QTabBar::tab:selected {{
        background-color: {t.bg_panel};
        color: {t.accent};
        border-color: {t.border};
        border-bottom: 2px solid {t.accent};
        font-weight: 600;
    }}
    QSplitter::handle {{
        background-color: {t.border_subtle};
        border-radius: 2px;
    }}
    QSplitter::handle:hover {{
        background-color: {t.accent};
    }}
    QMenuBar {{
        background-color: {t.bg_panel};
        color: {t.text_muted};
        border-bottom: 1px solid {t.border_subtle};
    }}
    QMenuBar::item:selected {{
        background-color: {t.bg_card};
        color: {t.accent};
    }}
    QMenu {{
        background-color: {t.bg_panel};
        color: {t.text_primary};
        border: 1px solid {t.border};
        border-radius: 6px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 14px;
        border-radius: 4px;
    }}
    QMenu::item:selected {{
        background-color: {t.bg_elevated};
        color: {t.accent};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {t.border};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {t.accent};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        height: 0px;
        width: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 7px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {t.border};
        border-radius: 3px;
        min-width: 24px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {t.accent};
    }}
    """
