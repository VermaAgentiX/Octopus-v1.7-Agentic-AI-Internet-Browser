"""Shared Qt test fixture ensuring clean WebEngine teardown on Windows."""

from __future__ import annotations

import gc
import os
import sys

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session", autouse=True)
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)
    yield app
    app.processEvents()
    gc.collect()
    app.processEvents()
