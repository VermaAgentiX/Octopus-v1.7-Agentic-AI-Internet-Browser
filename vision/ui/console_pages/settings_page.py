"""Page 08 — HUD Appearance, Preferences, AI Agent, Voice & Visual Settings."""

from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from vision.core.models import AgentSettings, HudSettings, InformationPreferences, VisualSettings, VoiceSettings
from vision.ui.console_components import (
    SettingsSection,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)
from vision.ui.theme import THEMES, ThemeSpec
from vision.ui.widgets.antigravity_settings import AntigravitySettingsWidget
from vision.voice.tts_engine import AVAILABLE_VOICES, HINDI_VOICES, STUDIO_VOICES, TTS_PROVIDERS


class HudSettingsPage(QWidget):
    """Organized 3-tab Settings Center: Appearance & Spatial | Agent & Info Modes | Voice & Visuals."""

    def __init__(
        self,
        *,
        hud_settings: HudSettings,
        voice_settings: VoiceSettings,
        visual_settings: VisualSettings,
        agent_settings: AgentSettings,
        info_preferences: InformationPreferences,
        on_theme_selected: Callable[[str], None],
        on_save_hud: Callable[[], None],
        on_apply_dpi: Callable[[], None],
        on_clear_browser_cache: Callable[[], None],
        on_apply_info_mode: Callable[[str], None],
        on_save_info_prefs: Callable[[], None],
        on_save_agent: Callable[[], None],
        on_test_agent: Callable[[], None],
        on_voice_live_toggle: Callable[[], None],
        on_voice_volume_live: Callable[[int], None],
        on_test_en_voice: Callable[[], None],
        on_test_hi_voice: Callable[[], None],
        on_stop_voice: Callable[[], None],
        on_save_voice: Callable[[], None],
        on_save_visuals: Callable[[], None],
        on_clear_visual_cache: Callable[[], None],
        antigravity_auth: Optional[Any] = None,
        antigravity_models: Optional[Any] = None,
        on_antigravity_model_changed: Optional[Callable[[str], None]] = None,
        on_antigravity_reset_conversation: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_theme_selected = on_theme_selected
        self._antigravity_auth = antigravity_auth
        self._antigravity_models = antigravity_models
        self._on_antigravity_model_changed = on_antigravity_model_changed
        self._on_antigravity_reset_conversation = on_antigravity_reset_conversation

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.header = WorkspaceHeader(
            "HUD & Settings",
            "Customize visual appearance, spatial layout defaults, information density modes, AI agent backend, and voice/visual engines.",
        )
        lay.addWidget(self.header)

        self.tabs = QTabWidget()
        self.tabs.addTab(
            self._build_appearance_tab(hud_settings, on_save_hud, on_apply_dpi, on_clear_browser_cache),
            "Appearance && Spatial",
        )
        self.tabs.addTab(
            self._build_agent_prefs_tab(info_preferences, agent_settings, on_apply_info_mode, on_save_info_prefs, on_save_agent, on_test_agent),
            "Agent && Information Modes",
        )
        self.tabs.addTab(
            self._build_voice_visual_tab(
                voice_settings,
                visual_settings,
                on_voice_live_toggle,
                on_voice_volume_live,
                on_test_en_voice,
                on_test_hi_voice,
                on_stop_voice,
                on_save_voice,
                on_save_visuals,
                on_clear_visual_cache,
            ),
            "Voice && Visual Intelligence",
        )
        lay.addWidget(self.tabs, 1)

    def _build_appearance_tab(
        self,
        hs: HudSettings,
        on_save_hud: Callable[[], None],
        on_apply_dpi: Callable[[], None],
        on_clear_browser_cache: Callable[[], None],
    ) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(12)

        # 1. Theme & Live Preview
        theme_sec = SettingsSection("Theme & Transparency", "Select console color system and floating HUD glass opacity.")
        t_row = QHBoxLayout()
        t_row.addWidget(make_label("Color Theme:", "muted"))
        self.theme_combo = QComboBox()
        for key, spec in THEMES.items():
            self.theme_combo.addItem(spec.label, key)
        idx_t = self.theme_combo.findData(hs.theme)
        if idx_t >= 0:
            self.theme_combo.setCurrentIndex(idx_t)
        self.theme_combo.currentIndexChanged.connect(
            lambda _i: self._on_theme_change_preview()
        )
        t_row.addWidget(self.theme_combo, 1)
        theme_sec.body.addLayout(t_row)

        op_row = QHBoxLayout()
        op_row.addWidget(make_label("Glass Opacity:", "muted"))
        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(15, 100)
        self.slider_opacity.setValue(int(hs.glass_opacity * 100))
        self.lbl_opacity_val = make_label(f"{int(hs.glass_opacity * 100)}%", "online")
        self.slider_opacity.valueChanged.connect(self._on_opacity_changed)
        op_row.addWidget(self.slider_opacity, 1)
        op_row.addWidget(self.lbl_opacity_val)
        theme_sec.body.addLayout(op_row)

        self._preview_card = make_frame("subtleCard")
        self._preview_card.setObjectName("hudPreviewCard")
        pl = QVBoxLayout(self._preview_card)
        pl.setContentsMargins(12, 10, 12, 10)
        self._preview_title = make_label("HUD Surface Preview", "sectionTitle")
        self._preview_sub = make_label("Live theme & glass opacity preview", "muted")
        pl.addWidget(self._preview_title)
        pl.addWidget(self._preview_sub)
        theme_sec.body.addWidget(self._preview_card)
        self._refresh_preview_card(THEMES.get(hs.theme, THEMES["jarvis_hud"]))
        grid.addWidget(theme_sec, 0, 0)

        # 2. Animations, Hover & Window Behavior
        beh_sec = SettingsSection("Animations, Window Controls & Performance", "Control HUD transitions, overlays, and GPU load.")
        self.cb_anim = QCheckBox("Enable smooth fade && reveal animations")
        self.cb_anim.setChecked(hs.animations_enabled)
        self.cb_scan = QCheckBox("Enable subtle holographic scanline sweep")
        self.cb_scan.setChecked(hs.scanlines_enabled)
        self.cb_particles = QCheckBox("Enable ambient particle backdrop")
        self.cb_particles.setChecked(hs.particles_enabled)
        self.cb_aot = QCheckBox("Default floating HUDs to Always-on-Top")
        self.cb_aot.setChecked(hs.always_on_top_default)
        self.cb_low_gpu = QCheckBox("Low-GPU / Reduced Motion optimization mode")
        self.cb_low_gpu.setChecked(hs.low_gpu_mode)
        for cb in (self.cb_anim, self.cb_scan, self.cb_particles, self.cb_aot, self.cb_low_gpu):
            beh_sec.body.addWidget(cb)

        b_save = make_button("Apply && Save HUD Settings", "primary")
        b_save.clicked.connect(on_save_hud)
        beh_sec.body.addWidget(b_save)
        grid.addWidget(beh_sec, 0, 1)

        # 3. Spatial & Display Scaling
        disp_sec = SettingsSection("Display Scaling & Browser Cache", "Configure Qt DPI scaling and clear cached WebEngine data.")
        dpi_row = QHBoxLayout()
        dpi_row.addWidget(make_label("DPI Scale:", "muted"))
        self.dpi_combo = QComboBox()
        self.dpi_combo.addItems(
            [
                "UHD 3840x2160 (2.5x)",
                "FHD 1920x1080 (1.25x)",
                "FHD 1920x1080 (1.0x Default)",
                "HD 1600x900 (1.04x)",
                "HD 1366x768 (0.89x)",
            ]
        )
        self.dpi_combo.setCurrentIndex(2)
        dpi_row.addWidget(self.dpi_combo, 1)
        b_dpi = make_button("Apply DPI (Restart)", "accent")
        b_dpi.clicked.connect(on_apply_dpi)
        dpi_row.addWidget(b_dpi)
        disp_sec.body.addLayout(dpi_row)

        b_clr_cache = make_button("Clear Browser HTTP Cache && History", "danger")
        b_clr_cache.clicked.connect(on_clear_browser_cache)
        disp_sec.body.addWidget(b_clr_cache)
        grid.addWidget(disp_sec, 1, 0, 1, 2)

        grid.setRowStretch(2, 1)
        scroll.setWidget(body)
        return scroll

    def _on_theme_change_preview(self) -> None:
        key = self.theme_combo.currentData()
        if key in THEMES:
            self._refresh_preview_card(THEMES[key])
            self._on_theme_selected(key)

    def _on_opacity_changed(self, val: int) -> None:
        self.lbl_opacity_val.setText(f"{val}%")
        key = self.theme_combo.currentData()
        spec = THEMES.get(key, THEMES["jarvis_hud"])
        self._refresh_preview_card(spec)

    def _refresh_preview_card(self, spec: ThemeSpec) -> None:
        op = self.slider_opacity.value() / 100.0
        self._preview_card.setStyleSheet(
            f"#hudPreviewCard {{ background-color: {spec.bg_card}; border: 1px solid {spec.accent}; border-radius: 8px; }}"
        )
        self._preview_title.setText(f"{spec.label} · {int(op * 100)}% Glass")

    def _build_agent_prefs_tab(
        self,
        ip: InformationPreferences,
        ags: AgentSettings,
        on_apply_info_mode: Callable[[str], None],
        on_save_info_prefs: Callable[[], None],
        on_save_agent: Callable[[], None],
        on_test_agent: Callable[[], None],
    ) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(12)

        # Left: Information Presentation Modes
        pref_sec = SettingsSection(
            "Information Presentation Mode",
            "Choose how much agent execution detail is projected automatically (Developer Mode is default).",
        )
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.pref_mode_group = QButtonGroup(self)
        self.pref_mode_group.setExclusive(True)
        self.pref_mode_btns: dict[str, QPushButton] = {}
        for m_key, m_label in (("focus", "Focus Mode"), ("balanced", "Balanced Mode"), ("developer", "Developer Mode")):
            mb = make_button(m_label, "chipFilter")
            mb.setCheckable(True)
            mb.setChecked(ip.presentation_mode == m_key)
            mb.clicked.connect(lambda _chk=False, mk=m_key: on_apply_info_mode(mk))
            self.pref_mode_group.addButton(mb)
            mode_row.addWidget(mb)
            self.pref_mode_btns[m_key] = mb
        pref_sec.body.addLayout(mode_row)

        pref_grid = QGridLayout()
        pref_grid.setSpacing(6)
        self.pref_cbs: dict[str, QCheckBox] = {}
        pref_defs = [
            ("show_intent", "Show Agent Intent"),
            ("show_execution_plan", "Show Execution Plan"),
            ("show_context", "Show Selected Context"),
            ("show_tool_activity", "Show MCP Tool Activity"),
            ("show_tool_inputs", "Show Tool Input Summaries"),
            ("show_tool_outputs", "Show Tool Output Summaries"),
            ("show_findings", "Show Discovered Findings"),
            ("show_sources", "Show Sources & Citations"),
            ("show_performance_metrics", "Show Performance Metrics"),
            ("show_terminal_logs", "Show Detailed Terminal Logs"),
            ("auto_show_final_results", "Auto-Show Final Results"),
            ("auto_open_huds", "Auto-Open Relevant HUDs"),
            ("auto_arrange_spatial", "Auto-Arrange HUDs Spatially"),
            ("animations_enabled", "Enable HUD Animations"),
            ("compact_mode", "Compact Presentation"),
        ]
        for idx, (field_name, label) in enumerate(pref_defs):
            cb = QCheckBox(label)
            cb.setChecked(bool(getattr(ip, field_name, False)))
            self.pref_cbs[field_name] = cb
            pref_grid.addWidget(cb, idx // 2, idx % 2)
        pref_sec.body.addLayout(pref_grid)

        b_save_prefs = make_button("Apply && Save Preferences", "primary")
        b_save_prefs.clicked.connect(on_save_info_prefs)
        pref_sec.body.addWidget(b_save_prefs)
        grid.addWidget(pref_sec, 0, 0)

        # Right: J.A.R.V.I.S. AI Agent Engine & Startup
        ag_sec = SettingsSection(
            "AI Agent Engine & Startup",
            "Configure direct LLM provider used by Commander/Overview queries and startup HUD behavior.",
        )
        ag_form = QGridLayout()
        ag_form.setSpacing(8)
        ag_form.addWidget(make_label("Provider", "muted"), 0, 0)
        self.combo_agent_provider = QComboBox()
        for pid, plabel in (
            ("auto", "Auto (Env Keys / MCP)"),
            ("antigravity", "Google Antigravity (CLI)"),
            ("gemini", "Google Gemini API"),
            ("openai", "OpenAI / Compatible API"),
            ("ollama", "Ollama (Local LLM)"),
            ("mcp_only", "MCP Prompt Queue Only"),
        ):
            self.combo_agent_provider.addItem(plabel, pid)
        idx_ap = self.combo_agent_provider.findData(ags.provider)
        if idx_ap >= 0:
            self.combo_agent_provider.setCurrentIndex(idx_ap)
        ag_form.addWidget(self.combo_agent_provider, 0, 1)

        ag_form.addWidget(make_label("Model", "muted"), 1, 0)
        self.edit_agent_model = QLineEdit(ags.model)
        self.edit_agent_model.setPlaceholderText("e.g. gemini-2.5-flash, gpt-4o-mini, llama3.2")
        ag_form.addWidget(self.edit_agent_model, 1, 1)

        ag_form.addWidget(make_label("API Key", "muted"), 2, 0)
        self.edit_agent_key = QLineEdit(ags.api_key)
        self.edit_agent_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_agent_key.setPlaceholderText("Optional (or use GEMINI_API_KEY / OPENAI_API_KEY)")
        ag_form.addWidget(self.edit_agent_key, 2, 1)

        ag_form.addWidget(make_label("Base URL", "muted"), 3, 0)
        self.edit_agent_base_url = QLineEdit(ags.base_url)
        self.edit_agent_base_url.setPlaceholderText("Optional (e.g. http://127.0.0.1:11434)")
        ag_form.addWidget(self.edit_agent_base_url, 3, 1)
        ag_sec.body.addLayout(ag_form)

        self.cb_agent_hud = QCheckBox("Auto-Project Spatial HUDs from Agent Replies")
        self.cb_agent_hud.setChecked(ags.auto_project_hud)
        self.cb_agent_speak = QCheckBox("Speak Agent Replies via J.A.R.V.I.S. Voice")
        self.cb_agent_speak.setChecked(ags.auto_speak_reply)
        self.cb_startup_hud = QCheckBox("Show Circular J.A.R.V.I.S. Talking HUD on Startup")
        self.cb_startup_hud.setChecked(ags.show_startup_hud)
        self.cb_system_hud = QCheckBox("Show Top-Right Circular System Telemetry HUD")
        self.cb_system_hud.setChecked(ags.show_system_hud)
        for cb in (self.cb_agent_hud, self.cb_agent_speak, self.cb_startup_hud, self.cb_system_hud):
            ag_sec.body.addWidget(cb)

        ag_btns = QHBoxLayout()
        b_test = make_button("Test Agent", "accent", icon="spark")
        b_test.clicked.connect(on_test_agent)
        b_save_ag = make_button("Apply && Save Agent", "primary")
        b_save_ag.clicked.connect(on_save_agent)
        ag_btns.addWidget(b_test)
        ag_btns.addWidget(b_save_ag)
        ag_sec.body.addLayout(ag_btns)
        grid.addWidget(ag_sec, 0, 1)

        self.antigravity_section = AntigravitySettingsWidget(
            selected_model=ags.antigravity_model or ags.model,
            conversation_id=ags.antigravity_conversation_id,
            timeout_sec=ags.antigravity_timeout_sec,
            auth_manager=self._antigravity_auth,
            model_manager=self._antigravity_models,
            on_model_changed=self._on_antigravity_model_changed,
            on_reset_conversation=self._on_antigravity_reset_conversation,
        )
        grid.addWidget(self.antigravity_section, 1, 0, 1, 2)

        grid.setRowStretch(2, 1)
        scroll.setWidget(body)
        return scroll

    def _build_voice_visual_tab(
        self,
        vs: VoiceSettings,
        vis_s: VisualSettings,
        on_voice_live_toggle: Callable[[], None],
        on_voice_volume_live: Callable[[int], None],
        on_test_en_voice: Callable[[], None],
        on_test_hi_voice: Callable[[], None],
        on_stop_voice: Callable[[], None],
        on_save_voice: Callable[[], None],
        on_save_visuals: Callable[[], None],
        on_clear_visual_cache: Callable[[], None],
    ) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(12)

        # Left: Voice Engine
        v_sec = SettingsSection("J.A.R.V.I.S. Voice Engine (Edge TTS)", "Configure bilingual English & Hindi neural speech synthesis.")
        self.lbl_voice_status = make_label("Status: Standby", "online")
        v_sec.body.addWidget(self.lbl_voice_status)

        self.cb_voice_enabled = QCheckBox("Enable J.A.R.V.I.S. Voice Intelligence")
        self.cb_voice_enabled.setChecked(vs.enabled)
        self.cb_voice_muted = QCheckBox("Mute Audio Output")
        self.cb_voice_muted.setChecked(vs.muted)
        self.cb_voice_progress = QCheckBox("Speak Context-Aware HUD Progress Updates")
        self.cb_voice_progress.setChecked(vs.announce_progress)
        self.cb_voice_summary = QCheckBox("Speak Intelligent Final Task Summaries")
        self.cb_voice_summary.setChecked(vs.announce_final_summary)
        self.cb_voice_auto_lang = QCheckBox("Auto-Switch to Natural Hindi Voice (Hindi / Hinglish)")
        self.cb_voice_auto_lang.setChecked(vs.auto_detect_language)
        for cb in (
            self.cb_voice_enabled,
            self.cb_voice_muted,
            self.cb_voice_progress,
            self.cb_voice_summary,
            self.cb_voice_auto_lang,
        ):
            v_sec.body.addWidget(cb)

        v_form = QGridLayout()
        v_form.setSpacing(8)
        v_form.addWidget(make_label("Voice Engine", "muted"), 0, 0)
        self.combo_tts_provider = QComboBox()
        for pid, plabel in TTS_PROVIDERS:
            self.combo_tts_provider.addItem(plabel, pid)
        idx_tp = self.combo_tts_provider.findData(vs.tts_provider)
        if idx_tp >= 0:
            self.combo_tts_provider.setCurrentIndex(idx_tp)
        v_form.addWidget(self.combo_tts_provider, 0, 1, 1, 2)

        v_form.addWidget(make_label("Studio Voice", "muted"), 1, 0)
        self.combo_studio_voice = QComboBox()
        for sv_id, sv_label in STUDIO_VOICES:
            self.combo_studio_voice.addItem(sv_label, sv_id)
        idx_sv = self.combo_studio_voice.findData(vs.studio_voice)
        if idx_sv >= 0:
            self.combo_studio_voice.setCurrentIndex(idx_sv)
        v_form.addWidget(self.combo_studio_voice, 1, 1, 1, 2)

        v_form.addWidget(make_label("Studio API Key", "muted"), 2, 0)
        self.edit_tts_api_key = QLineEdit(vs.tts_api_key)
        self.edit_tts_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_tts_api_key.setPlaceholderText("Optional (Sarvam / Gemini / ElevenLabs / OpenAI key)")
        v_form.addWidget(self.edit_tts_api_key, 2, 1, 1, 2)

        v_form.addWidget(make_label("English Voice", "muted"), 3, 0)
        self.voice_combo = QComboBox()
        for voice_id, voice_label in AVAILABLE_VOICES:
            self.voice_combo.addItem(voice_label, voice_id)
        idx_v = self.voice_combo.findData(vs.voice)
        if idx_v >= 0:
            self.voice_combo.setCurrentIndex(idx_v)
        else:
            self.voice_combo.addItem(vs.voice, vs.voice)
            self.voice_combo.setCurrentIndex(self.voice_combo.count() - 1)
        v_form.addWidget(self.voice_combo, 3, 1, 1, 2)

        v_form.addWidget(make_label("Hindi Voice", "muted"), 4, 0)
        self.hindi_voice_combo = QComboBox()
        for voice_id, voice_label in HINDI_VOICES:
            self.hindi_voice_combo.addItem(voice_label, voice_id)
        idx_hv = self.hindi_voice_combo.findData(vs.hindi_voice)
        if idx_hv >= 0:
            self.hindi_voice_combo.setCurrentIndex(idx_hv)
        v_form.addWidget(self.hindi_voice_combo, 4, 1, 1, 2)

        v_form.addWidget(make_label("Volume", "muted"), 5, 0)
        self.slider_voice_volume = QSlider(Qt.Orientation.Horizontal)
        self.slider_voice_volume.setRange(0, 100)
        self.slider_voice_volume.setValue(int(vs.volume * 100))
        self.lbl_voice_vol_val = make_label(f"{int(vs.volume * 100)}%", "online")
        self.slider_voice_volume.valueChanged.connect(lambda val: self.lbl_voice_vol_val.setText(f"{val}%"))
        v_form.addWidget(self.slider_voice_volume, 5, 1)
        v_form.addWidget(self.lbl_voice_vol_val, 5, 2)

        v_form.addWidget(make_label("Speech Speed", "muted"), 6, 0)
        self.slider_voice_rate = QSlider(Qt.Orientation.Horizontal)
        self.slider_voice_rate.setRange(-30, 30)
        try:
            rate_int = max(-30, min(30, int(str(vs.rate).replace("%", "").strip())))
        except ValueError:
            rate_int = 0
        self.slider_voice_rate.setValue(rate_int)
        self.lbl_voice_rate_val = make_label(f"{rate_int:+d}%", "online")
        self.slider_voice_rate.valueChanged.connect(lambda val: self.lbl_voice_rate_val.setText(f"{val:+d}%"))
        v_form.addWidget(self.slider_voice_rate, 6, 1)
        v_form.addWidget(self.lbl_voice_rate_val, 6, 2)

        v_form.addWidget(make_label("Voice Pitch", "muted"), 7, 0)
        self.combo_voice_pitch = QComboBox()
        for p in ("-6Hz", "-4Hz", "-2Hz", "+0Hz", "+2Hz", "+4Hz"):
            self.combo_voice_pitch.addItem(p, p)
        idx_p = self.combo_voice_pitch.findData(vs.pitch)
        if idx_p >= 0:
            self.combo_voice_pitch.setCurrentIndex(idx_p)
        v_form.addWidget(self.combo_voice_pitch, 7, 1, 1, 2)

        v_form.addWidget(make_label("Address As", "muted"), 8, 0)
        self.voice_user_name = QLineEdit(vs.user_name)
        self.voice_user_name.setPlaceholderText("Optional name (e.g. Abhishek)")
        v_form.addWidget(self.voice_user_name, 8, 1, 1, 2)
        v_sec.body.addLayout(v_form)

        self.cb_voice_enabled.toggled.connect(on_voice_live_toggle)
        self.cb_voice_muted.toggled.connect(on_voice_live_toggle)
        self.cb_voice_auto_lang.toggled.connect(on_voice_live_toggle)
        self.slider_voice_volume.valueChanged.connect(on_voice_volume_live)

        v_btns = QHBoxLayout()
        b_en = make_button("Test EN", "accent")
        b_en.clicked.connect(on_test_en_voice)
        b_hi = make_button("Test Hindi", "accent")
        b_hi.clicked.connect(on_test_hi_voice)
        b_stop = make_button("Stop", "danger")
        b_stop.clicked.connect(on_stop_voice)
        b_save_v = make_button("Apply && Save", "primary")
        b_save_v.clicked.connect(on_save_voice)
        for b in (b_en, b_hi, b_stop, b_save_v):
            v_btns.addWidget(b)
        v_sec.body.addLayout(v_btns)
        grid.addWidget(v_sec, 0, 0)

        # Right: Intelligent Visual Engine
        vis_sec = SettingsSection("Intelligent Visual Engine", "Control automatic image discovery, caching, and source attribution.")
        self.cb_vis_enabled = QCheckBox("Enable Context-Aware Visual Rendering")
        self.cb_vis_enabled.setChecked(vis_s.enabled)
        self.cb_vis_autoload = QCheckBox("Automatically Load Verified Images")
        self.cb_vis_autoload.setChecked(vis_s.auto_load)
        self.cb_vis_attr = QCheckBox("Show Source Website Attribution")
        self.cb_vis_attr.setChecked(vis_s.show_attribution)
        for cb in (self.cb_vis_enabled, self.cb_vis_autoload, self.cb_vis_attr):
            vis_sec.body.addWidget(cb)

        vis_form = QGridLayout()
        vis_form.setSpacing(8)
        vis_form.addWidget(make_label("Gallery Layout", "muted"), 0, 0)
        self.combo_vis_layout = QComboBox()
        self.combo_vis_layout.addItem("Horizontal Strip", "horizontal")
        self.combo_vis_layout.addItem("Responsive Grid", "grid")
        idx_gl = self.combo_vis_layout.findData(vis_s.gallery_layout)
        if idx_gl >= 0:
            self.combo_vis_layout.setCurrentIndex(idx_gl)
        vis_form.addWidget(self.combo_vis_layout, 0, 1, 1, 2)

        vis_form.addWidget(make_label("Max Images", "muted"), 1, 0)
        self.slider_vis_max = QSlider(Qt.Orientation.Horizontal)
        self.slider_vis_max.setRange(1, 10)
        self.slider_vis_max.setValue(vis_s.max_images)
        self.lbl_vis_max_val = make_label(str(vis_s.max_images), "online")
        self.slider_vis_max.valueChanged.connect(lambda v: self.lbl_vis_max_val.setText(str(v)))
        vis_form.addWidget(self.slider_vis_max, 1, 1)
        vis_form.addWidget(self.lbl_vis_max_val, 1, 2)

        vis_form.addWidget(make_label("Cache Size", "muted"), 2, 0)
        self.slider_vis_cache = QSlider(Qt.Orientation.Horizontal)
        self.slider_vis_cache.setRange(8, 256)
        self.slider_vis_cache.setValue(vis_s.cache_size_mb)
        self.lbl_vis_cache_val = make_label(f"{vis_s.cache_size_mb} MB", "online")
        self.slider_vis_cache.valueChanged.connect(lambda v: self.lbl_vis_cache_val.setText(f"{v} MB"))
        vis_form.addWidget(self.slider_vis_cache, 2, 1)
        vis_form.addWidget(self.lbl_vis_cache_val, 2, 2)

        vis_form.addWidget(make_label("Load Timeout", "muted"), 3, 0)
        self.slider_vis_timeout = QSlider(Qt.Orientation.Horizontal)
        self.slider_vis_timeout.setRange(2, 30)
        self.slider_vis_timeout.setValue(int(vis_s.timeout_sec))
        self.lbl_vis_timeout_val = make_label(f"{int(vis_s.timeout_sec)}s", "online")
        self.slider_vis_timeout.valueChanged.connect(lambda v: self.lbl_vis_timeout_val.setText(f"{v}s"))
        vis_form.addWidget(self.slider_vis_timeout, 3, 1)
        vis_form.addWidget(self.lbl_vis_timeout_val, 3, 2)
        vis_sec.body.addLayout(vis_form)

        vis_btns = QHBoxLayout()
        b_vis_clr = make_button("Clear Image Cache", "danger")
        b_vis_clr.clicked.connect(on_clear_visual_cache)
        b_vis_save = make_button("Apply && Save Visuals", "primary")
        b_vis_save.clicked.connect(on_save_visuals)
        vis_btns.addWidget(b_vis_clr)
        vis_btns.addWidget(b_vis_save)
        vis_sec.body.addLayout(vis_btns)
        grid.addWidget(vis_sec, 0, 1)

        grid.setRowStretch(1, 1)
        scroll.setWidget(body)
        return scroll
