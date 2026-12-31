"""Comprehensive tests for VISION intelligent visual HUD and context-aware image rendering."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.layout_engine import LayoutEngine
from vision.core.models import VisualSettings
from vision.core.storage import StateStore
from vision.core.viz_manager import VisualizationManager
from vision.core.workspace_manager import WorkspaceManager
from vision.ui.nexus_console import NexusConsoleWindow
from vision.visual.image_cache import ImageCache
from vision.visual.image_search import (
    ImageMetadata,
    ImageSearchClient,
    deduplicate_images,
    extract_images_from_html,
    validate_image_url,
)
from vision.visual.visual_decision import VisualContext, VisualDecisionEngine
from vision.visual.visual_engine import VisualEngine
from vision.visual.widgets.image_gallery import ImageGalleryWidget
from vision.voice.voice_controller import VoiceController


_SILENT_MP3_BYTES = (b"\xff\xfb\x90\x00" + (b"\x00" * 413)) * 6


def _make_png_bytes(r: int = 0, g: int = 229, b: int = 255, w: int = 640, h: int = 400) -> bytes:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(r, g, b))
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def _pump_until(app: QApplication, predicate, timeout_sec: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    app.processEvents()
    return bool(predicate())


def test_visual_decision_scenarios_1_to_5_and_llm_validation():
    engine = VisualDecisionEngine()

    # 1. Product-related question
    d_gpu = engine.decide("Explain NVIDIA RTX 5090.", max_images=3)
    assert d_gpu.should_show_images is True
    assert d_gpu.visual_type == "product"
    assert d_gpu.max_images == 3
    assert len(d_gpu.search_queries) >= 1

    # 2. Famous-person research
    d_person = engine.decide("Tell me about Alan Turing.", max_images=3)
    assert d_person.should_show_images is True
    assert d_person.visual_type == "person"

    # 3. Landmark research
    d_landmark = engine.decide("Tell me about the Eiffel Tower.", max_images=3)
    assert d_landmark.should_show_images is True
    assert d_landmark.visual_type == "landmark"

    # 4. Programming architecture explanation (diagram helpful)
    d_prog_diag = engine.decide("Explain how a transformer works.", max_images=3)
    assert d_prog_diag.should_show_images is True
    assert d_prog_diag.visual_type == "diagram"

    # 5. Simple question that does NOT require images
    d_text = engine.decide("What is the difference between a list and tuple in Python?", max_images=3)
    assert d_text.should_show_images is False
    assert d_text.visual_type == "none"
    assert d_text.search_queries == []

    # Optional LLM JSON output validation & graceful fallback
    engine.set_llm_decider(
        lambda _inp: {
            "should_show_images": True,
            "visual_type": "product",
            "reason": "User requested GPU info.",
            "search_queries": ["NVIDIA RTX 5090 graphics card"],
            "max_images": 5,
        }
    )
    d_llm = engine.decide("Explain NVIDIA RTX 5090.", max_images=3)
    assert isinstance(d_llm, VisualContext)
    assert d_llm.max_images == 3  # clamped to configured cap

    # Invalid LLM output falls back cleanly to deterministic engine
    engine.set_llm_decider(lambda _inp: "{invalid-json")
    d_fallback = engine.decide("What is the difference between a list and tuple in Python?")
    assert d_fallback.should_show_images is False


def test_image_validation_robots_and_deduplication():
    assert validate_image_url("https://upload.wikimedia.org/sample.jpg").startswith("https://")
    for bad in ("file:///C:/Windows/calc.exe", "javascript:alert(1)", "https://example.com/favicon.ico", "https://ads.example.com/1x1.gif"):
        try:
            validate_image_url(bad)
            assert False, f"Expected ValueError for {bad}"
        except ValueError:
            pass

    # Robots noimageindex respected
    blocked_html = '<html><head><meta name="robots" content="noimageindex"></head><body><img src="https://example.com/a.jpg" width="400" height="300"></body></html>'
    assert extract_images_from_html(blocked_html, "https://example.com/page") == []

    ok_html = '<html><head><title>RTX 5090</title><meta property="og:image" content="/rtx5090.jpg"></head><body><img src="/rtx5090.jpg?w=400" alt="GPU"></body></html>'
    extracted = extract_images_from_html(ok_html, "https://example.com/gpu")
    assert len(extracted) == 1
    assert extracted[0].source_url == "https://example.com/gpu"
    assert extracted[0].source_name == "example.com"

    # URL-level deduplication
    dups = deduplicate_images(
        [
            ImageMetadata(url="https://example.com/gpu.jpg?w=400", title="A"),
            ImageMetadata(url="https://example.com/gpu.jpg?w=800&utm_source=x", title="B"),
        ]
    )
    assert len(dups) == 1


def test_visual_settings_persistence(tmp_path: Path):
    store = StateStore(db_path=tmp_path / "vis_settings.db")
    defaults = store.load_visual_settings()
    assert defaults.enabled is True
    assert 5 <= defaults.max_images <= 10
    assert defaults.max_images == 7
    assert defaults.gallery_layout == "horizontal"

    custom = VisualSettings(
        enabled=False,
        max_images=5,
        auto_load=False,
        gallery_layout="grid",
        cache_size_mb=128,
        timeout_sec=12.0,
        show_attribution=False,
    )
    store.save_visual_settings(custom)
    assert store.load_visual_settings() == custom


def test_scenarios_6_to_13_async_cache_errors_hud_and_voice(qt_app, tmp_path: Path):
    png_a = _make_png_bytes(0, 229, 255, 640, 400)
    png_b = _make_png_bytes(0, 255, 180, 640, 400)
    png_c = _make_png_bytes(255, 157, 53, 640, 400)
    png_slow = _make_png_bytes(120, 40, 220, 640, 400)

    download_calls: dict[str, int] = {}

    def fake_downloader(url: str, timeout_sec: float) -> tuple[bytes, str]:
        download_calls[url] = download_calls.get(url, 0) + 1
        if "slow" in url:
            time.sleep(0.18)
            if timeout_sec < 0.15:
                raise TimeoutError("Simulated slow image timeout")
            return png_slow, "image/png"
        if "broken" in url:
            raise RuntimeError("404 Not Found")
        if "badmime" in url:
            return b"<html>not an image</html>", "text/html"
        if "dupbytes" in url:
            return png_a, "image/png"
        if "img2" in url:
            return png_b, "image/png"
        if "img3" in url:
            return png_c, "image/png"
        return png_a, "image/png"

    class StubSearchClient(ImageSearchClient):
        def __init__(self, scenario_items: list[ImageMetadata]) -> None:
            super().__init__()
            self.items = scenario_items

        def search_images(self, queries, *, max_images=3, existing_results=None, page_urls=None):
            return list(self.items)[:max_images]

    store = StateStore(db_path=tmp_path / "visual_full.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")

    spoken_events: list[str] = []

    async def fake_tts(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        spoken_events.append(text)
        await asyncio.sleep(0.01)
        out_path.write_bytes(_SILENT_MP3_BYTES)

    vc = VoiceController(
        store=store,
        synthesizer_fn=fake_tts,
        final_settle_ms=100,
        progress_throttle_sec=0.0,
    )
    vc.engine._temp_dir = tmp_path / "tts_tmp"
    vc.engine.speech_started.connect(
        lambda _r, _t: QTimer.singleShot(
            20, lambda: vc.engine._on_media_status_changed(QMediaPlayer.MediaStatus.EndOfMedia)
        )
    )
    ws.voice_controller = vc

    cache = ImageCache(max_size_mb=32, cache_dir=tmp_path / "img_cache")
    items = [
        ImageMetadata(url="https://example.com/img1.png", title="RTX 5090 Front", source_url="https://nvidia.com/5090", source_name="nvidia.com"),
        ImageMetadata(url="https://example.com/img2.png", title="RTX 5090 Cooler", source_url="https://nvidia.com/cooler", source_name="nvidia.com"),
        ImageMetadata(url="https://example.com/img3.png", title="RTX 5090 PCB", source_url="https://techpowerup.com/pcb", source_name="techpowerup.com"),
    ]
    stub_search = StubSearchClient(items)
    ve = VisualEngine(
        store=store,
        search_client=stub_search,
        downloader_fn=fake_downloader,
        cache=cache,
        voice_controller=vc,
    )
    ws.visual_engine = ve

    # Scenario 6 & 12 & 13: Multiple images rendered progressively inside live VisualizationWindow
    # alongside HUD updates and voice announcements
    vc.on_task_started("Explain NVIDIA RTX 5090.")
    res = mgr.create_or_replace(
        viz_type="information",
        title="Explain NVIDIA RTX 5090.",
        payload={"summary": "Flagship Blackwell GPU architecture."},
        viz_id="rtx-5090-hud",
    )
    win = mgr._windows[res.viz_id]
    gal = win._visual_gallery
    assert gal is not None

    # Update HUD text concurrently while images load
    mgr.update_visualization(
        viz_id="rtx-5090-hud",
        mode="merge",
        payload={"facts": [{"label": "Memory", "value": "32 GB GDDR7"}]},
        focus=False,
    )

    assert _pump_until(qt_app, lambda: gal.loaded_count() == 3, timeout_sec=4.0)
    assert gal.isVisibleTo(win) or gal.card_count() == 3

    # Verify voice announcements occurred for visual search & visual panel addition
    assert _pump_until(qt_app, lambda: len(spoken_events) >= 2, timeout_sec=3.0)
    assert any("visual references" in s.lower() or "visual panel" in s.lower() for s in spoken_events)

    # Scenario 10: Repeated request uses cache without re-downloading
    calls_before_cache = dict(download_calls)
    ve.process_request(target_id="rtx-5090-hud", user_request="Explain NVIDIA RTX 5090.")
    assert _pump_until(qt_app, lambda: gal.loaded_count() == 3, timeout_sec=3.0)
    assert download_calls == calls_before_cache

    # Scenario 6 (Grid layout) & Scroll preservation
    gal.set_layout_mode("grid")
    assert gal._layout_mode == "grid"
    assert gal.card_count() == 3

    # Scenario 7, 8, 9: Invalid URLs, broken downloads, bad MIME, slow network, and byte-level duplicates
    standalone_gal = ImageGalleryWidget(layout_mode="horizontal", show_attribution=True)
    ve.register_gallery("edge-test", standalone_gal)
    stub_search.items = [
        ImageMetadata(url="https://example.com/broken.png", title="Broken", source_url="https://example.com"),
        ImageMetadata(url="https://example.com/badmime.png", title="HTML Not Image", source_url="https://example.com"),
        ImageMetadata(url="https://example.com/slow.png", title="Slow Image", source_url="https://example.com"),
        ImageMetadata(url="https://example.com/dupbytes.png", title="Duplicate Bytes", source_url="https://example.com"),
    ]
    ve.apply_settings(VisualSettings(enabled=True, max_images=4, timeout_sec=2.0), persist=False)
    ve.process_request(target_id="edge-test", user_request="Explain NVIDIA RTX 5090.")

    # Verify GUI timer keeps ticking smoothly while slow image runs in background
    ticks = {"n": 0}
    t = QTimer()
    t.timeout.connect(lambda: ticks.__setitem__("n", ticks["n"] + 1))
    t.start(20)
    assert _pump_until(
        qt_app,
        lambda: standalone_gal.loaded_count() >= 1
        and any(c.state == "error" for c in standalone_gal._cards_by_key.values()),
        timeout_sec=4.0,
    )
    t.stop()
    assert ticks["n"] >= 2
    # Duplicate bytes against cached img1.png must be removed cleanly
    assert "dupbytes.png" not in " ".join(standalone_gal._ordered_keys)

    # Scenario 5: Non-visual question clears/hides gallery
    ve.process_request(
        target_id="edge-test",
        user_request="What is the difference between a list and tuple in Python?",
    )
    qt_app.processEvents()
    assert standalone_gal.card_count() == 0
    assert standalone_gal.isHidden()

    # NexusConsoleWindow integration & settings controls
    bridge = GuiCommandBridge()
    console = NexusConsoleWindow(ws, mgr, bridge)
    ws.console_window = console
    console._cb_vis_enabled.setChecked(True)
    console._slider_vis_max.setValue(4)
    console._save_visual_settings()
    assert store.load_visual_settings().max_images == 4
    console.close()

    # Scenario 11: Shutdown during active slow download leaves no temp .part files or crashes
    stub_search.items = [ImageMetadata(url="https://example.com/slow2.png", title="Slow Shutdown")]
    ve.process_request(target_id="edge-test", user_request="Tell me about the Eiffel Tower.")
    qt_app.processEvents()
    mgr.close_visualization(close_all=True)
    ve.shutdown()
    vc.shutdown()
    qt_app.processEvents()
    assert list((tmp_path / "img_cache").glob("*.part")) == []


def test_contextual_relevance_strips_hud_suffixes_and_filters_unrelated_images(qt_app):
    from vision.visual.widgets.image_preview import ImagePreviewDialog

    # 1. HUD boilerplate suffixes like '// MASTER DOSSIER' must not pollute image search queries
    vde = VisualDecisionEngine()
    dec = vde.decide("VICTOR VON DOOM // MASTER DOSSIER")
    assert dec.should_show_images is True
    assert dec.max_images == 7
    assert dec.search_queries == ["VICTOR VON DOOM"]

    # 2. Relevance filter rejects off-topic results (e.g. Dennis Wheatley / Henry Kissinger / Edit von Coler)
    class MockResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.headers = {"content-type": "application/json"}
            self.url = ""
            self.text = ""

        def json(self):
            return self._payload

    def fake_http(url, params, timeout):
        if "en.wikipedia.org" in url:
            return MockResp(
                200,
                {
                    "query": {
                        "pages": {
                            "1": {
                                "title": "Dennis Wheatley",
                                "fullurl": "https://en.wikipedia.org/wiki/Dennis_Wheatley",
                                "extract": "Dennis Yates Wheatley was an English writer of thrillers.",
                                "thumbnail": {"source": "https://upload.wikimedia.org/wheatley.jpg", "width": 400, "height": 500},
                            },
                            "2": {
                                "title": "Henry Kissinger",
                                "fullurl": "https://en.wikipedia.org/wiki/Henry_Kissinger",
                                "extract": "Henry Alfred Kissinger was an American diplomat.",
                                "thumbnail": {"source": "https://upload.wikimedia.org/kissinger.jpg", "width": 400, "height": 500},
                            },
                            "3": {
                                "title": "Doctor Doom",
                                "fullurl": "https://en.wikipedia.org/wiki/Doctor_Doom",
                                "extract": "Doctor Doom (Dr. Victor von Doom) is a supervillain in Marvel Comics.",
                                "thumbnail": {"source": "https://upload.wikimedia.org/doom.jpg", "width": 400, "height": 500},
                            },
                        }
                    }
                },
            )
        if "commons.wikimedia.org" in url:
            return MockResp(
                200,
                {
                    "query": {
                        "pages": {
                            "10": {
                                "title": "File:Edit von Coler 1938.jpg",
                                "imageinfo": [{"mime": "image/jpeg", "url": "https://upload.wikimedia.org/coler.jpg", "extmetadata": {"ImageDescription": {"value": "Edit von Coler, 1938"}}}],
                            },
                            "11": {
                                "title": "File:Victor von Doom cosplay.jpg",
                                "imageinfo": [{"mime": "image/jpeg", "url": "https://upload.wikimedia.org/doom_cosplay.jpg", "extmetadata": {"ImageDescription": {"value": "<p>Cosplay of Victor von Doom in armor.</p>"}}}],
                            },
                        }
                    }
                },
            )
        return MockResp(404, {})

    client = ImageSearchClient(http_get=fake_http)
    items = client.search_images(["VICTOR VON DOOM"], max_images=8)
    titles = [it.title for it in items]
    assert "Dennis Wheatley" not in titles
    assert "Henry Kissinger" not in titles
    assert "Edit von Coler 1938" not in titles
    assert "Doctor Doom" in titles
    assert any("Victor von Doom" in t for t in titles)
    doom_item = next(it for it in items if it.title == "Doctor Doom")
    assert "supervillain" in doom_item.alt_text.lower()

    # 3. Preview dialog always shows image description section when clicking an image
    qimg = QImage(320, 240, QImage.Format.Format_ARGB32)
    qimg.fill(QColor(0, 229, 255))
    dlg = ImagePreviewDialog(qimg, doom_item, show_attribution=True)
    labels_text = [lbl.text() for lbl in dlg.findChildren(type(dlg._img_label))]
    assert "IMAGE DESCRIPTION" in labels_text
    assert any("supervillain" in txt.lower() for txt in labels_text)
    dlg.close()


def test_jarvis_prefix_stripped_and_typo_entity_resolved_without_unrelated_images() -> None:
    from vision.visual.image_search import ImageMetadata, ImageSearchClient, _extract_query_tokens, _score_relevance
    from vision.visual.visual_decision import VisualDecisionEngine

    # 1. "J.A.R.V.I.S. // who is john fabreau" must NOT search for "J.A.R.V.I.S."
    dec = VisualDecisionEngine().decide(
        "J.A.R.V.I.S. // who is john fabreau",
        final_response="You are likely thinking of **Jon Favreau** (born October 19, 1966) — an American filmmaker.",
    )
    assert dec.should_show_images is True
    assert dec.search_queries[0].lower() == "john fabreau"
    assert "Jon Favreau" in dec.search_queries

    # 2. Empty tokens (e.g. single letters) must never accept arbitrary images
    qt, qp = _extract_query_tokens(["J.A.R.V.I.S."])
    assert qt == ["jarvis"]
    assert _score_relevance(ImageMetadata(url="https://upload.wikimedia.org/cat.jpg", title="Cat"), [], []) == 0.0

    # 3. Unrelated pages ("Cat", "Cosmo Jarvis", "English alphabet", "J. R. R. Tolkien") are rejected,
    #    while corrected "Jon Favreau" matches cleanly
    class MockResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.headers = {"content-type": "application/json"}

        def json(self):
            return self._payload

    def fake_http(url, params, timeout):
        if "en.wikipedia.org" in url:
            return MockResp(
                200,
                {
                    "query": {
                        "pages": {
                            "1": {"title": "Cat", "fullurl": "https://en.wikipedia.org/wiki/Cat", "extract": "The cat is a small mammal.", "thumbnail": {"source": "https://upload.wikimedia.org/cat.jpg"}},
                            "2": {"title": "Cosmo Jarvis", "fullurl": "https://en.wikipedia.org/wiki/Cosmo_Jarvis", "extract": "Harrison Cosmo Krikoryan-Jarvis.", "thumbnail": {"source": "https://upload.wikimedia.org/cosmo.jpg"}},
                            "3": {"title": "J. R. R. Tolkien", "fullurl": "https://en.wikipedia.org/wiki/Tolkien", "extract": "John Ronald Reuel Tolkien.", "thumbnail": {"source": "https://upload.wikimedia.org/tolkien.jpg"}},
                            "4": {"title": "Jon Favreau", "fullurl": "https://en.wikipedia.org/wiki/Jon_Favreau", "extract": "Jonathan Kolia Favreau is an American filmmaker.", "thumbnail": {"source": "https://upload.wikimedia.org/jon_favreau.jpg"}},
                        }
                    }
                },
            )
        return MockResp(200, {"query": {"pages": {}}})

    client = ImageSearchClient(http_get=fake_http)
    items = client.search_images(dec.search_queries, max_images=7)
    titles = [it.title for it in items]
    assert titles == ["Jon Favreau"]

