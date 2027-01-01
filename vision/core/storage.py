"""SQLite persistence + backward-compatible CSV/JSON state adapters."""

from __future__ import annotations

from contextlib import closing, contextmanager
import csv
import json
import sqlite3
import threading
import weakref
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from vision.config import (
    DATA_URL_JSON_PATH,
    DB_PATH,
    DEFAULT_URLS,
    LAYOUTS_JSON_PATH,
    ROOT_DIR,
    SEARCHES_CSV_PATH,
)
from vision.core.models import (
    AgentSettings,
    BrowserInstanceRecord,
    BrowserTabRecord,
    HudSettings,
    InformationPreferences,
    VisualSettings,
    VisualizationRecord,
    VoiceSettings,
    WindowGeometry,
)


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


class StateStore:
    """Unified SQLite + legacy file persistence layer for VISION."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._pragmas_applied = False
        self._finalizer = weakref.finalize(self, self._close_raw_conn, self._conn)
        self._init_db()

    @staticmethod
    def _close_raw_conn(conn: sqlite3.Connection | None) -> None:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    def _ensure_conn(self) -> sqlite3.Connection:
        if self._conn is not None:
            try:
                self._conn.execute("SELECT 1")
                return self._conn
            except sqlite3.Error:
                self._close_raw_conn(self._conn)
                self._conn = None
                self._pragmas_applied = False

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=5.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        if not self._pragmas_applied:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA temp_store=MEMORY")
            self._pragmas_applied = True
        self._conn = conn
        self._finalizer.detach()
        self._finalizer = weakref.finalize(self, self._close_raw_conn, conn)
        return conn

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._ensure_conn()
            with conn:
                yield conn

    def close(self) -> None:
        with self._lock:
            self._finalizer.detach()
            self._close_raw_conn(self._conn)
            self._conn = None
            self._pragmas_applied = False

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS visualizations (
                    viz_id TEXT PRIMARY KEY,
                    viz_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    geometry_json TEXT NOT NULL,
                    window_mode TEXT NOT NULL,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    is_open INTEGER NOT NULL DEFAULT 1,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'multi_search',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bookmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS hud_browser_registry (
                    registry_key TEXT PRIMARY KEY,
                    browser_id TEXT NOT NULL,
                    originating_hud_id TEXT NOT NULL,
                    originating_hud_title TEXT NOT NULL DEFAULT '',
                    research_session_id TEXT NOT NULL DEFAULT 'default',
                    source_ids_json TEXT NOT NULL DEFAULT '[]',
                    tab_ids_json TEXT NOT NULL DEFAULT '[]',
                    active_tab_id TEXT NOT NULL DEFAULT '',
                    tabs_json TEXT NOT NULL DEFAULT '[]',
                    instance_state TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL
                );
                """
            )
            try:
                conn.execute(
                    "ALTER TABLE visualizations ADD COLUMN research_session_id TEXT NOT NULL DEFAULT 'default'"
                )
            except sqlite3.OperationalError:
                pass

    # --- Visualizations ---

    def save_visualization(self, record: VisualizationRecord, is_open: bool = True) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO visualizations (
                    viz_id, viz_type, title, payload_json, geometry_json,
                    window_mode, pinned, is_open, version, created_at, updated_at, research_session_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(viz_id) DO UPDATE SET
                    viz_type = excluded.viz_type,
                    title = excluded.title,
                    payload_json = excluded.payload_json,
                    geometry_json = excluded.geometry_json,
                    window_mode = excluded.window_mode,
                    pinned = excluded.pinned,
                    is_open = excluded.is_open,
                    version = excluded.version,
                    updated_at = excluded.updated_at,
                    research_session_id = excluded.research_session_id
                """,
                (
                    record.viz_id,
                    record.viz_type,
                    record.title,
                    json.dumps(record.payload, ensure_ascii=False),
                    record.geometry.model_dump_json(),
                    record.window_mode,
                    int(record.pinned),
                    int(is_open),
                    record.version,
                    record.created_at,
                    record.updated_at,
                    record.research_session_id,
                ),
            )

    def mark_visualization_closed(self, viz_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE visualizations SET is_open = 0, updated_at = ? WHERE viz_id = ?",
                (utc_now_iso(), viz_id),
            )

    def list_saved_visualizations(self, open_only: bool = False) -> list[VisualizationRecord]:
        query = "SELECT * FROM visualizations"
        if open_only:
            query += " WHERE is_open = 1"
        query += " ORDER BY updated_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        records: list[VisualizationRecord] = []
        for row in rows:
            records.append(
                VisualizationRecord(
                    viz_id=row["viz_id"],
                    viz_type=row["viz_type"],
                    title=row["title"],
                    window_mode=row["window_mode"],
                    geometry=WindowGeometry.model_validate_json(row["geometry_json"]),
                    research_session_id=str(row["research_session_id"] or "default") if "research_session_id" in row.keys() else "default",
                    pinned=bool(row["pinned"]),
                    version=int(row["version"]),
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    payload=json.loads(row["payload_json"]),
                )
            )
        return records

    # --- HUD-Scoped Browser Instance Registry ---

    @staticmethod
    def _hud_browser_key(research_session_id: str, originating_hud_id: str) -> str:
        sid = (research_session_id or "default").strip() or "default"
        hid = (originating_hud_id or "").strip()
        return f"{sid}::{hid}"

    def save_hud_browser_association(self, record: BrowserInstanceRecord) -> None:
        reg_key = self._hud_browser_key(record.research_session_id, record.originating_hud_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO hud_browser_registry (
                    registry_key, browser_id, originating_hud_id, originating_hud_title,
                    research_session_id, source_ids_json, tab_ids_json, active_tab_id,
                    tabs_json, instance_state, created_at, last_used_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(registry_key) DO UPDATE SET
                    browser_id = excluded.browser_id,
                    originating_hud_title = excluded.originating_hud_title,
                    source_ids_json = excluded.source_ids_json,
                    tab_ids_json = excluded.tab_ids_json,
                    active_tab_id = excluded.active_tab_id,
                    tabs_json = excluded.tabs_json,
                    instance_state = excluded.instance_state,
                    created_at = excluded.created_at,
                    last_used_at = excluded.last_used_at
                """,
                (
                    reg_key,
                    record.browser_id,
                    record.originating_hud_id,
                    record.originating_hud_title,
                    record.research_session_id,
                    json.dumps(record.source_ids, ensure_ascii=False),
                    json.dumps(record.tab_ids, ensure_ascii=False),
                    record.active_tab_id,
                    json.dumps([t.model_dump() for t in record.tabs], ensure_ascii=False),
                    record.instance_state,
                    record.created_at,
                    record.last_used_at,
                ),
            )

    def get_hud_browser_association(
        self,
        research_session_id: str,
        originating_hud_id: str,
    ) -> BrowserInstanceRecord | None:
        reg_key = self._hud_browser_key(research_session_id, originating_hud_id)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM hud_browser_registry WHERE registry_key = ?",
                (reg_key,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_browser_record(row)

    def list_hud_browser_associations(
        self,
        research_session_id: str | None = None,
    ) -> list[BrowserInstanceRecord]:
        with self._connect() as conn:
            if research_session_id:
                rows = conn.execute(
                    "SELECT * FROM hud_browser_registry WHERE research_session_id = ? ORDER BY last_used_at DESC",
                    ((research_session_id or "default").strip() or "default",),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM hud_browser_registry ORDER BY last_used_at DESC"
                ).fetchall()
        return [self._row_to_browser_record(r) for r in rows]

    def delete_hud_browser_association(
        self,
        research_session_id: str,
        originating_hud_id: str,
    ) -> None:
        reg_key = self._hud_browser_key(research_session_id, originating_hud_id)
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM hud_browser_registry WHERE registry_key = ?",
                (reg_key,),
            )

    @staticmethod
    def _row_to_browser_record(row: sqlite3.Row) -> BrowserInstanceRecord:
        tabs_raw = json.loads(row["tabs_json"] or "[]")
        tabs = [BrowserTabRecord.model_validate(t) for t in tabs_raw if isinstance(t, dict)]
        return BrowserInstanceRecord(
            browser_id=row["browser_id"],
            originating_hud_id=row["originating_hud_id"],
            originating_hud_title=row["originating_hud_title"],
            research_session_id=row["research_session_id"],
            source_ids=list(json.loads(row["source_ids_json"] or "[]")),
            tab_ids=list(json.loads(row["tab_ids_json"] or "[]")),
            active_tab_id=row["active_tab_id"] or "",
            tabs=tabs,
            instance_state=row["instance_state"],
            created_at=row["created_at"],
            last_used_at=row["last_used_at"],
        )

    # --- Search History & Bookmarks ---

    def add_search_query(
        self,
        query: str,
        mode: str = "multi_search",
        csv_path: Path = SEARCHES_CSV_PATH,
    ) -> None:
        cleaned = query.strip()
        if not cleaned:
            return
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO search_history (query, mode, created_at) VALUES (?, ?, ?)",
                (cleaned, mode, utc_now_iso()),
            )
        self._append_search_csv(cleaned, csv_path)

    def _append_search_csv(self, query: str, csv_path: Path = SEARCHES_CSV_PATH) -> None:
        file_exists = csv_path.is_file()
        with open(csv_path, mode="a", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            if not file_exists:
                writer.writerow(["search_data"])
            writer.writerow([query])

    def get_search_history(
        self,
        limit: int = 200,
        csv_path: Path = SEARCHES_CSV_PATH,
    ) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT query FROM search_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = [str(row["query"]) for row in rows if row["query"]]
        if items:
            return list(dict.fromkeys(items))

        # Fallback seed from existing searches_list.csv
        if csv_path.is_file():
            try:
                with open(csv_path, mode="r", newline="", encoding="utf-8", errors="ignore") as fh:
                    reader = csv.DictReader(fh)
                    csv_items = [
                        row["search_data"].strip()
                        for row in reader
                        if row.get("search_data") and row["search_data"].strip()
                    ]
                return list(dict.fromkeys(reversed(csv_items)))[:limit]
            except OSError:
                pass
        return []

    def get_search_history_records(
        self,
        limit: int = 200,
        csv_path: Path = SEARCHES_CSV_PATH,
    ) -> list[dict[str, Any]]:
        """Return search history entries with id, query, mode, and created_at."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, query, mode, created_at FROM search_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        if rows:
            return [dict(row) for row in rows if row["query"]]
        return [
            {"id": idx, "query": q, "mode": "multi_search", "created_at": ""}
            for idx, q in enumerate(self.get_search_history(limit=limit, csv_path=csv_path), start=1)
        ]

    def delete_search_history_item(self, query: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM search_history WHERE query = ?", (query,))

    def clear_search_history(self, csv_path: Path = SEARCHES_CSV_PATH) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM search_history")
        if csv_path.is_file():
            with open(csv_path, mode="w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["search_data"])

    def add_bookmark(self, title: str, url: str, tags: str = "") -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO bookmarks (title, url, tags, created_at) VALUES (?, ?, ?, ?)",
                (title.strip() or url, url.strip(), tags.strip(), utc_now_iso()),
            )
            return int(cur.lastrowid)

    def list_bookmarks(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, url, tags, created_at FROM bookmarks ORDER BY id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_bookmark(self, bookmark_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))

    # --- Settings ---

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value_json FROM app_settings WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value_json"])
        except Exception:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), utc_now_iso()),
            )

    def load_hud_settings(self) -> HudSettings:
        raw = self.get_setting("hud_settings_v2", {})
        if isinstance(raw, dict):
            try:
                return HudSettings.model_validate(raw)
            except Exception:
                pass
        return HudSettings()

    def save_hud_settings(self, settings: HudSettings) -> None:
        self.set_setting("hud_settings_v2", settings.model_dump())

    VOICE_SETTINGS_MIGRATION_VERSION = 2

    def load_voice_settings(self) -> VoiceSettings:
        raw = self.get_setting("voice_settings_v1", None)
        mig_ver = self.get_setting("voice_settings_migration_version", 0)
        try:
            mig_int = int(mig_ver or 0)
        except (TypeError, ValueError):
            mig_int = 0

        if raw is None or not isinstance(raw, dict) or not raw:
            defaults = VoiceSettings()
            self.set_setting("voice_settings_v1", defaults.model_dump())
            self.set_setting("voice_settings_migration_version", self.VOICE_SETTINGS_MIGRATION_VERSION)
            return defaults

        if mig_int < self.VOICE_SETTINGS_MIGRATION_VERSION:
            data = dict(raw)
            if data.get("voice") in (None, "", "en-US-GuyNeural"):
                data["voice"] = "en-US-AndrewNeural"
            if data.get("pitch") in (None, "", "-2Hz"):
                data["pitch"] = "+0Hz"
            if data.get("rate") in (None, "", "-5%", "+26%"):
                data["rate"] = "+0%"
            if data.get("hindi_voice") in (None, ""):
                data["hindi_voice"] = "hi-IN-SwaraNeural"
            try:
                migrated = VoiceSettings.model_validate(data)
            except Exception:
                migrated = VoiceSettings()
            self.set_setting("voice_settings_v1", migrated.model_dump())
            self.set_setting("voice_settings_migration_version", self.VOICE_SETTINGS_MIGRATION_VERSION)
            return migrated

        try:
            return VoiceSettings.model_validate(raw)
        except Exception:
            return VoiceSettings()

    def save_voice_settings(self, settings: VoiceSettings) -> None:
        self.set_setting("voice_settings_v1", settings.model_dump())
        self.set_setting("voice_settings_migration_version", self.VOICE_SETTINGS_MIGRATION_VERSION)

    def load_visual_settings(self) -> VisualSettings:
        raw = self.get_setting("visual_settings_v1", {})
        if isinstance(raw, dict):
            try:
                return VisualSettings.model_validate(raw)
            except Exception:
                pass
        return VisualSettings()

    def save_visual_settings(self, settings: VisualSettings) -> None:
        self.set_setting("visual_settings_v1", settings.model_dump())

    def load_agent_settings(self) -> AgentSettings:
        raw = self.get_setting("agent_settings_v1", {})
        if isinstance(raw, dict):
            try:
                return AgentSettings.model_validate(raw)
            except Exception:
                pass
        return AgentSettings()

    def save_agent_settings(self, settings: AgentSettings) -> None:
        self.set_setting("agent_settings_v1", settings.model_dump())

    INFO_PREFS_MIGRATION_VERSION = 2

    def load_info_preferences(self) -> InformationPreferences:
        raw = self.get_setting("info_preferences_v1", None)
        mig_ver = self.get_setting("info_preferences_migration_version", 0)
        try:
            mig_int = int(mig_ver or 0)
        except (TypeError, ValueError):
            mig_int = 0

        if raw is None or not isinstance(raw, dict) or not raw:
            prefs = InformationPreferences.for_mode("developer")
            self.set_setting("info_preferences_v1", prefs.model_dump())
            self.set_setting("info_preferences_migration_version", self.INFO_PREFS_MIGRATION_VERSION)
            return prefs

        if mig_int < self.INFO_PREFS_MIGRATION_VERSION:
            preserved: dict[str, Any] = {}
            for key in (
                "auto_show_final_results",
                "auto_open_huds",
                "auto_arrange_spatial",
                "animations_enabled",
            ):
                if key in raw and isinstance(raw[key], bool):
                    preserved[key] = raw[key]
            migrated = InformationPreferences.for_mode("developer", **preserved)
            self.set_setting("info_preferences_v1", migrated.model_dump())
            self.set_setting("info_preferences_migration_version", self.INFO_PREFS_MIGRATION_VERSION)
            return migrated

        try:
            return InformationPreferences.model_validate(raw)
        except Exception:
            return InformationPreferences.for_mode("developer")

    def save_info_preferences(self, prefs: InformationPreferences) -> None:
        self.set_setting("info_preferences_v1", prefs.model_dump())
        self.set_setting("info_preferences_migration_version", self.INFO_PREFS_MIGRATION_VERSION)

    # --- Legacy JSON/CSV Layout Adapters ---

    @staticmethod
    def ensure_legacy_files() -> None:
        if not LAYOUTS_JSON_PATH.exists():
            LAYOUTS_JSON_PATH.write_text("[]", encoding="utf-8")
        if not DATA_URL_JSON_PATH.exists():
            DATA_URL_JSON_PATH.write_text(json.dumps(DEFAULT_URLS, indent=4), encoding="utf-8")
        if not SEARCHES_CSV_PATH.exists():
            with open(SEARCHES_CSV_PATH, mode="w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["search_data"])

    @staticmethod
    def load_layouts_list() -> list[str]:
        if not LAYOUTS_JSON_PATH.exists():
            return []
        try:
            data = json.loads(LAYOUTS_JSON_PATH.read_text(encoding="utf-8"))
            return [str(x) for x in data] if isinstance(data, list) else []
        except Exception:
            return []

    @staticmethod
    def save_layouts_list(names: list[str]) -> None:
        LAYOUTS_JSON_PATH.write_text(json.dumps(names, indent=2), encoding="utf-8")

    @staticmethod
    def load_last_urls() -> list[str]:
        if not DATA_URL_JSON_PATH.exists():
            return list(DEFAULT_URLS)
        try:
            data = json.loads(DATA_URL_JSON_PATH.read_text(encoding="utf-8"))
            return [str(x) for x in data] if isinstance(data, list) else list(DEFAULT_URLS)
        except Exception:
            return list(DEFAULT_URLS)

    @staticmethod
    def save_last_urls(urls: list[str]) -> None:
        DATA_URL_JSON_PATH.write_text(json.dumps(urls, indent=4), encoding="utf-8")

    @staticmethod
    def layout_csv_path(workspace_name: str) -> Path:
        slug = "_".join(workspace_name.strip().split()) + ".csv"
        return ROOT_DIR / slug
