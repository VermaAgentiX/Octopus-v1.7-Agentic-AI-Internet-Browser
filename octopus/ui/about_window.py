"""Holographic J.A.R.V.I.S.-styled About window."""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from octopus.config import IMAGES_DIR
from octopus.ui.theme import THEMES, build_nexus_stylesheet


class AboutWindow(QMainWindow):
    """Displays Octopus J.A.R.V.I.S. platform information and credits."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("OCTOPUS // ABOUT PLATFORM")
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setFixedSize(520, 340)
        self.setWindowOpacity(0.96)
        self.setStyleSheet(build_nexus_stylesheet(THEMES["jarvis_hud"]))

        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        logo_lbl = QLabel(central)
        logo_path = IMAGES_DIR / "Designer 512.png"
        if logo_path.exists():
            logo_lbl.setPixmap(
                QPixmap(str(logo_path)).scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        hdr.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        t1 = QLabel("◈ OCTOPUS // J.A.R.V.I.S. v1.71", central)
        t1.setStyleSheet("color: #00FFD1; font-size: 16px; font-weight: 800;")
        t2 = QLabel("Agentic Spatial Visual Intelligence & Multi-Search Platform", central)
        t2.setStyleSheet("color: #83BFCB; font-size: 11px;")
        title_col.addWidget(t1)
        title_col.addWidget(t2)
        hdr.addLayout(title_col, 1)
        root.addLayout(hdr)

        card = QWidget(central)
        card.setStyleSheet("background-color: #071622; border: 1px solid #13475E; border-radius: 8px;")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(6)
        info = QLabel(
            "• 13 Spatial Translucent HUD Visualizers (FastMCP + Qt WebEngine)\n"
            "• Direct AI Agent Searchbar (Gemini, OpenAI, Ollama & MCP Queue)\n"
            "• Bilingual Edge TTS Neural Voice Intelligence (EN / HI)\n"
            "• Context-Aware Visual Image Engine & Classic Multi-Search\n\n"
            "Created by Abhishek Verma // Verma AgentiX (vermaagentix.com)",
            card,
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #E8FCFF; border: none; font-size: 11.5px; line-height: 1.4;")
        cl.addWidget(info)
        root.addWidget(card, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("CLOSE", central)
        btn_close.setProperty("nexusBtn", "primary")
        btn_close.clicked.connect(self.close)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        self.setCentralWidget(central)
        self.form9 = SimpleNamespace(label=t1)

    def closeEvent(self, event) -> None:
        self.deleteLater()
        super().closeEvent(event)
