"""
Database Manager for AlphaNumeric Pattern Series Generator.

Manages SQLite database storage for generation batches, entries, and persistent app settings.
Default storage path: %LOCALAPPDATA%\\AlphaNumericPatternSeries\\series_database.sqlite3
"""

import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Callable, Dict, Generator, Iterable, List, Optional, Tuple


if hasattr(sys, "set_int_max_str_digits") and sys.get_int_max_str_digits() < 20_000:
    sys.set_int_max_str_digits(20_000)

_SQLITE_INT64_MAX = 9_223_372_036_854_775_807


def _encode_db_count(value: int):
    """Store arbitrary Python int natively if 64-bit signed, else non-coercible 'BIGINT:...' text."""
    iv = int(value)
    return iv if -_SQLITE_INT64_MAX - 1 <= iv <= _SQLITE_INT64_MAX else f"BIGINT:{iv}"


def _decode_db_count(value: Any) -> int:
    """Decode SQLite INTEGER or 'BIGINT:...' text back into exact arbitrary-precision Python int."""
    if value is None or value == "":
        return 0
    if isinstance(value, str) and value.startswith("BIGINT:"):
        return int(value[7:])
    return int(value)


def get_default_db_path() -> str:
    """
    Returns default platform-appropriate SQLite database path:
    - Windows: %LOCALAPPDATA%\\AlphaNumericPatternSeries\\series_database.sqlite3
    - macOS: ~/Library/Application Support/AlphaNumericPatternSeries/series_database.sqlite3
    - Linux/Ubuntu: $XDG_DATA_HOME/AlphaNumericPatternSeries/series_database.sqlite3 (~/.local/share/...)
    """
    try:
        if sys.platform == "win32":
            base_dir = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        elif sys.platform == "darwin":
            base_dir = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
        else:
            base_dir = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")

        db_dir = os.path.join(base_dir, "AlphaNumericPatternSeries")
        os.makedirs(db_dir, exist_ok=True)
        return os.path.join(db_dir, "series_database.sqlite3")
    except Exception:
        try:
            fallback_dir = os.path.join(os.path.expanduser("~"), ".alphanumeric_series")
            os.makedirs(fallback_dir, exist_ok=True)
            return os.path.join(fallback_dir, "series_database.sqlite3")
        except Exception:
            return os.path.abspath("series_database.sqlite3")


class DatabaseManager:
    """
    Handles SQLite transactions, schema creation, batch saving, querying,
    automatic multi-file chunking (sharding), and deletion.
    """

    DEFAULT_AUTO_SPLIT_ENABLED = True
    DEFAULT_CHUNK_MAX_BATCHES = 25_000
    DEFAULT_CHUNK_MAX_MB = 10
    _wal_initialized_paths = set()

    def __init__(self, db_path: Optional[str] = None, is_shard: bool = False):
        self.db_path = db_path if db_path else get_default_db_path()
        self.is_shard = is_shard
        self._init_db()

    @contextmanager
    def connection_scope(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Context manager that provides a configured SQLite connection and guarantees
        it is closed when done.
        """
        conn = sqlite3.connect(self.db_path, timeout=60.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        abs_path = os.path.abspath(self.db_path)
        if abs_path not in DatabaseManager._wal_initialized_paths:
            conn.execute("PRAGMA journal_mode = WAL;")
            DatabaseManager._wal_initialized_paths.add(abs_path)
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 60000;")
        try:
            yield conn
        finally:
            conn.close()

    def get_connection(self) -> sqlite3.Connection:
        """
        Creates and returns a configured SQLite connection. Caller must close it.
        """
        conn = sqlite3.connect(self.db_path, timeout=60.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 60000;")
        return conn

    def _init_db(self) -> None:
        """
        Create schema tables, settings table, and indexes if they do not exist.
        """
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            
            # Table 0: mantras (Deduplicated mantra/doc text lookup)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS mantras (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT UNIQUE NOT NULL
                )
                """
            )

            # Table 1: generation_batches
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS generation_batches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    starting_code TEXT NOT NULL,
                    requested_entries INTEGER NOT NULL,
                    first_sequence TEXT NOT NULL,
                    last_sequence TEXT NOT NULL,
                    mantra_text TEXT DEFAULT '',
                    mantra_id INTEGER REFERENCES mantras(id),
                    progression_mode TEXT DEFAULT 'alpha_bijective',
                    stride INTEGER DEFAULT 1
                )
                """
            )

            # Schema migration for existing databases
            cursor.execute("PRAGMA table_info(generation_batches);")
            cols = [row["name"] for row in cursor.fetchall()]
            if "mantra_text" not in cols:
                cursor.execute("ALTER TABLE generation_batches ADD COLUMN mantra_text TEXT DEFAULT '';")
            if "mantra_id" not in cols:
                cursor.execute("ALTER TABLE generation_batches ADD COLUMN mantra_id INTEGER REFERENCES mantras(id);")
            if "progression_mode" not in cols:
                cursor.execute(
                    "ALTER TABLE generation_batches ADD COLUMN progression_mode TEXT DEFAULT 'alpha_bijective';"
                )
            if "stride" not in cols:
                cursor.execute("ALTER TABLE generation_batches ADD COLUMN stride INTEGER DEFAULT 1;")

            # Table 2: generated_entries
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS generated_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id INTEGER NOT NULL REFERENCES generation_batches(id) ON DELETE CASCADE,
                    entry_number INTEGER NOT NULL,
                    sequence_code TEXT NOT NULL,
                    formatted_expression TEXT NOT NULL
                )
                """
            )

            # Table 3: app_settings (Persistent key-value store)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

            # Table 4: user_notes (Persistent user notes log)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    updated_at TEXT NOT NULL,
                    content TEXT NOT NULL
                )
                """
            )

            # Table 5: db_shards (Catalog of archived database chunk files)
            if not self.is_shard:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS db_shards (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        chunk_filename TEXT UNIQUE NOT NULL,
                        chunk_path TEXT NOT NULL,
                        min_batch_id INTEGER NOT NULL,
                        max_batch_id INTEGER NOT NULL,
                        batch_count INTEGER NOT NULL,
                        total_entries INTEGER NOT NULL,
                        min_created_at TEXT NOT NULL,
                        max_created_at TEXT NOT NULL,
                        first_starting_code TEXT NOT NULL,
                        last_starting_code TEXT NOT NULL,
                        file_size_bytes INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )

            # Table 6: expression_templates (Named custom user templates)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS expression_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    template TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            # Table 7: session_checkpoints (Crash-safe recovery for long Autonomous runs)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS session_checkpoints (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    active INTEGER NOT NULL DEFAULT 0,
                    starting_code TEXT NOT NULL DEFAULT '',
                    count_str TEXT NOT NULL DEFAULT '100',
                    progression_mode TEXT NOT NULL DEFAULT 'alpha_bijective',
                    stride INTEGER NOT NULL DEFAULT 1,
                    mantra_text TEXT NOT NULL DEFAULT '',
                    cycles_completed INTEGER NOT NULL DEFAULT 0,
                    total_generated_str TEXT NOT NULL DEFAULT '0',
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )

            # Table 8: workspace_sessions (v6.0.0 Persistent multi-tab generator sessions)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS workspace_sessions (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    tabs_json TEXT NOT NULL DEFAULT '[]',
                    active_index INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )

            # Table 9 & 10: batch_tags & batch_tag_links (v6.0.0 Batch grouping & filtering)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS batch_tags (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    color_hex TEXT NOT NULL DEFAULT '#0078D4',
                    created_at TEXT NOT NULL
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS batch_tag_links (
                    batch_id INTEGER NOT NULL REFERENCES generation_batches(id) ON DELETE CASCADE,
                    tag_id INTEGER NOT NULL REFERENCES batch_tags(id) ON DELETE CASCADE,
                    PRIMARY KEY (batch_id, tag_id)
                )
                """
            )

            # Table 11: export_profiles (v6.0.0 Saved streaming export configurations)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS export_profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    fmt TEXT NOT NULL,
                    compress_gzip INTEGER NOT NULL DEFAULT 0,
                    split_max_rows INTEGER NOT NULL DEFAULT 0,
                    write_sha256 INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )

            # Performance indexes
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_batch_id ON generated_entries(batch_id);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_batch_entry ON generated_entries(batch_id, entry_number);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_batches_created_at ON generation_batches(created_at);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_batches_created_id ON generation_batches(created_at DESC, id DESC);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_batches_entries_id ON generation_batches(requested_entries DESC, id DESC);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_batches_start_code ON generation_batches(starting_code);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_batches_mantra_id ON generation_batches(mantra_id);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_batches_exact_match ON generation_batches(starting_code, requested_entries, first_sequence, last_sequence);"
            )

            conn.commit()

        # Non-blocking legacy check: if generated_entries contains legacy bloated rows,
        # replace it with a clean empty table in O(1) time without row-by-row scanning.
        try:
            with self.connection_scope() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM generated_entries LIMIT 1;")
                if cursor.fetchone() is not None:
                    cursor.execute("DROP TABLE IF EXISTS generated_entries;")
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS generated_entries (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            batch_id INTEGER NOT NULL REFERENCES generation_batches(id) ON DELETE CASCADE,
                            entry_number INTEGER NOT NULL,
                            sequence_code TEXT NOT NULL,
                            formatted_expression TEXT NOT NULL
                        )
                        """
                    )
                    cursor.execute("CREATE INDEX IF NOT EXISTS idx_entries_batch_id ON generated_entries(batch_id);")
                    cursor.execute("CREATE INDEX IF NOT EXISTS idx_entries_batch_entry ON generated_entries(batch_id, entry_number);")
                    conn.commit()
        except Exception:
            pass

    def get_setting(self, key: str, default: str = "") -> str:
        """
        Retrieve persistent setting value by key.
        """
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        """
        Save persistent setting value by key.
        """
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
            conn.commit()

    def get_notes(self) -> str:
        """
        Retrieve persistent user notes from the database.
        """
        return self.get_setting("user_notes", default="")

    def get_notes_updated_at(self) -> str:
        """
        Retrieve the timestamp when user notes were last saved.
        """
        return self.get_setting("user_notes_updated_at", default="")

    def save_notes(self, content: str) -> str:
        """
        Save user notes persistently to the database and update timestamp.
        Returns the formatted update timestamp string.
        """
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO user_notes (updated_at, content) VALUES (?, ?)",
                (now_str, content),
            )
            cursor.execute(
                "INSERT INTO app_settings (key, value) VALUES ('user_notes', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (content,),
            )
            cursor.execute(
                "INSERT INTO app_settings (key, value) VALUES ('user_notes_updated_at', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (now_str,),
            )
            conn.commit()
        return now_str

    def clear_notes(self) -> None:
        """
        Clear persistent user notes in database.
        """
        self.save_notes("")

    @staticmethod
    def _get_or_create_mantra_id(cursor: sqlite3.Cursor, mantra_text: str) -> Optional[int]:
        if not mantra_text:
            return None
        cursor.execute("INSERT OR IGNORE INTO mantras (text) VALUES (?)", (mantra_text,))
        cursor.execute("SELECT id FROM mantras WHERE text = ?", (mantra_text,))
        row = cursor.fetchone()
        return int(row[0]) if row else None

    def save_mantra_preset(self, mantra_text: str) -> None:
        """Persist a reusable mantra entry into the deduplicated mantras catalog."""
        cleaned = (mantra_text or "").strip()
        if not cleaned:
            return
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("INSERT OR IGNORE INTO mantras (text) VALUES (?)", (cleaned,))
            conn.commit()

    def get_saved_mantras(self, limit: int = 50) -> List[str]:
        """Return distinct saved Mantra / Doc Text values ordered by most recent usage."""
        lim = max(1, int(limit))
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT txt FROM (
                    SELECT m.text AS txt, COALESCE(MAX(b.id), m.id) AS sort_key
                    FROM mantras m
                    LEFT JOIN generation_batches b ON b.mantra_id = m.id
                    WHERE TRIM(m.text) != ''
                    GROUP BY m.text
                    UNION
                    SELECT b.mantra_text AS txt, MAX(b.id) AS sort_key
                    FROM generation_batches b
                    WHERE TRIM(COALESCE(b.mantra_text, '')) != ''
                    GROUP BY b.mantra_text
                )
                GROUP BY txt
                ORDER BY MAX(sort_key) DESC
                LIMIT ?
                """,
                (lim,),
            )
            return [str(r[0]) for r in cur.fetchall() if r[0]]

    def save_batch(
        self,
        starting_code: str,
        requested_entries: int,
        first_sequence: str,
        last_sequence: str,
        entries_data: Optional[Iterable[Tuple[int, str, str]]] = None,
        mantra_text: str = "",
        progress_callback: Optional[Callable[[int, int], None]] = None,
        chunk_size: int = 10_000,
        progression_mode: str = "alpha_bijective",
        stride: int = 1,
    ) -> int:
        """
        Save a complete batch using formulaic virtual storage and deduplicated mantra storage.
        Automatically rolls over older batches into compact chunk files if Auto-Split thresholds are reached.
        """
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        mode_val = (progression_mode or "alpha_bijective").strip().lower()
        stride_val = max(1, int(stride or 1))

        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN TRANSACTION;")
            try:
                mantra_id = self._get_or_create_mantra_id(cursor, mantra_text)
                cursor.execute(
                    """
                    INSERT INTO generation_batches (
                        created_at, starting_code, requested_entries, first_sequence, last_sequence,
                        mantra_text, mantra_id, progression_mode, stride
                    ) VALUES (?, ?, ?, ?, ?, '', ?, ?, ?)
                    """,
                    (
                        created_at,
                        starting_code,
                        _encode_db_count(requested_entries),
                        first_sequence,
                        last_sequence,
                        mantra_id,
                        mode_val,
                        stride_val,
                    ),
                )
                batch_id = cursor.lastrowid

                # If caller passed an entries generator (e.g. stream validation or test hook),
                # inspect up to 50 items to ensure stream integrity before committing
                if entries_data is not None:
                    it = iter(entries_data)
                    for _ in range(min(requested_entries, 50)):
                        try:
                            next(it)
                        except StopIteration:
                            break

                conn.commit()
            except Exception:
                conn.rollback()
                raise

        if not self.is_shard:
            try:
                self._maybe_auto_split()
            except Exception:
                pass

        if progress_callback:
            progress_callback(requested_entries, requested_entries)

        return batch_id

    @staticmethod
    def _build_batch_filter_clause(
        search_term: Optional[str] = None,
        starting_code_filter: Optional[str] = None,
        tag_filter: Optional[str] = None,
    ) -> Tuple[str, List[Any]]:
        """
        Build reusable SQL WHERE clause and parameter bindings for batch queries.
        """
        clause = " WHERE 1=1"
        params: List[Any] = []

        if starting_code_filter and starting_code_filter.strip() and starting_code_filter != "All":
            clause += " AND b.starting_code = ?"
            params.append(starting_code_filter.strip())

        if tag_filter and tag_filter.strip() and tag_filter != "All Tags":
            clause += (
                " AND EXISTS (SELECT 1 FROM batch_tag_links btl "
                "JOIN batch_tags bt ON btl.tag_id = bt.id "
                "WHERE btl.batch_id = b.id AND bt.name = ?)"
            )
            params.append(tag_filter.strip())

        if search_term and search_term.strip():
            raw = search_term.strip()
            term = f"%{raw}%"
            clause += (
                " AND (b.starting_code LIKE ? OR b.first_sequence LIKE ? OR b.last_sequence LIKE ? "
                "OR b.mantra_text LIKE ? OR COALESCE(m.text, '') LIKE ? OR CAST(b.id AS TEXT) LIKE ?)"
            )
            params.extend([term, term, term, term, term, term])

        return clause, params

    def get_batches(
        self,
        search_term: Optional[str] = None,
        starting_code_filter: Optional[str] = None,
        sort_by: str = "date_desc",
        limit: Optional[int] = None,
        offset: int = 0,
        tag_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve batches with optional search, filter, sorting, tag filter, and pagination criteria.
        """
        where_clause, params = self._build_batch_filter_clause(
            search_term, starting_code_filter, tag_filter=tag_filter
        )
        query = (
            "SELECT b.id, b.created_at, b.starting_code, b.requested_entries, b.first_sequence, b.last_sequence, "
            "COALESCE(NULLIF(b.mantra_text, ''), m.text, '') AS mantra_text, "
            "COALESCE(b.progression_mode, 'alpha_bijective') AS progression_mode, "
            "COALESCE(b.stride, 1) AS stride "
            "FROM generation_batches b "
            "LEFT JOIN mantras m ON b.mantra_id = m.id" + where_clause
        )

        # Sort order
        if sort_by == "date_asc":
            query += " ORDER BY b.created_at ASC, b.id ASC"
        elif sort_by == "entries_desc":
            query += " ORDER BY b.requested_entries DESC, b.id DESC"
        elif sort_by == "entries_asc":
            query += " ORDER BY b.requested_entries ASC, b.id ASC"
        elif sort_by == "code_asc":
            query += " ORDER BY b.starting_code ASC, b.id DESC"
        else:  # default date_desc
            query += " ORDER BY b.created_at DESC, b.id DESC"

        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            params.extend([max(1, int(limit)), max(0, int(offset))])

        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = []
            for row in cursor.fetchall():
                d = dict(row)
                d["requested_entries"] = _decode_db_count(d.get("requested_entries", 0))
                rows.append(d)
            return rows

    def get_batches_count(
        self,
        search_term: Optional[str] = None,
        starting_code_filter: Optional[str] = None,
        tag_filter: Optional[str] = None,
    ) -> int:
        """
        Return total number of saved batches matching the given filter criteria.
        """
        if (
            not search_term
            and (not starting_code_filter or starting_code_filter == "All")
            and (not tag_filter or tag_filter == "All Tags")
        ):
            with self.connection_scope() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM generation_batches;")
                row = cursor.fetchone()
                return int(row[0]) if row else 0

        where_clause, params = self._build_batch_filter_clause(
            search_term, starting_code_filter, tag_filter=tag_filter
        )
        query = (
            "SELECT COUNT(*) FROM generation_batches b "
            "LEFT JOIN mantras m ON b.mantra_id = m.id" + where_clause
        )
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    def get_total_entries_count(self) -> int:
        """
        Return exact arbitrary-precision sum of requested_entries across all saved batches.
        Handles values larger than SQLite 64-bit signed INTEGER seamlessly.
        """
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM generation_batches WHERE typeof(requested_entries) = 'text' LIMIT 1;")
            has_text_bigint = cursor.fetchone() is not None
            if not has_text_bigint:
                try:
                    cursor.execute("SELECT COALESCE(SUM(requested_entries), 0) FROM generation_batches;")
                    row = cursor.fetchone()
                    if row and row[0] is not None and not isinstance(row[0], float):
                        return int(row[0])
                except Exception:
                    pass
            cursor.execute("SELECT requested_entries FROM generation_batches;")
            return sum(_decode_db_count(r[0]) for r in cursor.fetchall())

    def get_batch_by_id(self, batch_id: int) -> Optional[Dict[str, Any]]:
        """
        Get batch metadata by ID (resolving deduplicated mantra_text).
        """
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT b.id, b.created_at, b.starting_code, b.requested_entries,
                       b.first_sequence, b.last_sequence,
                       COALESCE(NULLIF(b.mantra_text, ''), m.text, '') AS mantra_text,
                       b.mantra_id,
                       COALESCE(b.progression_mode, 'alpha_bijective') AS progression_mode,
                       COALESCE(b.stride, 1) AS stride
                FROM generation_batches b
                LEFT JOIN mantras m ON b.mantra_id = m.id
                WHERE b.id = ?
                """,
                (batch_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            d = dict(row)
            d["requested_entries"] = _decode_db_count(d.get("requested_entries", 0))
            return d

    def get_latest_batch(self) -> Optional[Dict[str, Any]]:
        """
        Retrieve the most recently saved generation batch, or None if no batches exist.
        Uses LIMIT 1 to execute in O(1) time even with hundreds of thousands of batches.
        """
        batches = self.get_batches(sort_by="date_desc", limit=1, offset=0)
        return batches[0] if batches else None

    def load_batch_codes(self, batch_id: int) -> Optional[List[str]]:
        """
        Reconstruct the complete series codes list [start_code, seq_1, seq_2, ... seq_N]
        from the database for a given batch ID.
        Uses instant formulaic generation for zero disk footprint.
        """
        batch = self.get_batch_by_id(batch_id)
        if not batch:
            return None
        from core.sequence_generator import generate_sequence_codes
        return generate_sequence_codes(
            batch["starting_code"],
            batch["requested_entries"],
            mode=batch.get("progression_mode") or "alpha_bijective",
            stride=int(batch.get("stride") or 1),
        )

    def get_batch_entries(
        self,
        batch_id: int,
        search_term: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve entries for a specific batch using formulaic virtual generation.
        Supports search and pagination with O(1) mathematical calculation.
        """
        batch = self.get_batch_by_id(batch_id)
        if not batch:
            return []

        start_code = batch["starting_code"]
        total_entries = batch["requested_entries"]
        mode = batch.get("progression_mode") or "alpha_bijective"
        stride = max(1, int(batch.get("stride") or 1))
        mantra = batch.get("mantra_text") or ""

        from core.sequence_generator import (
            _odometer_next,
            letters_to_number,
            lookup_code_at_offset,
            number_to_letters,
            split_start_code,
        )
        from core.expression_formatter import format_expression

        off = offset if offset is not None else 0
        lim = limit if limit is not None else total_entries
        results = []

        if mode != "alpha_bijective" or stride != 1:
            if search_term and search_term.strip():
                st_clean = search_term.strip().upper()
                match_count = 0
                scan_max = min(total_entries, 100_000)
                for k in range(1, scan_max + 1):
                    curr_code, _, expr = lookup_code_at_offset(
                        start_code, k, mode=mode, stride=stride, mantra=mantra
                    )
                    if st_clean in curr_code.upper() or st_clean in expr.upper() or st_clean in str(k):
                        if match_count >= off:
                            results.append({
                                "entry_number": k,
                                "sequence_code": curr_code,
                                "formatted_expression": expr,
                            })
                            if len(results) >= lim:
                                break
                        match_count += 1
                return results
            start_k = off + 1
            end_k = min(total_entries, off + lim)
            for k in range(start_k, end_k + 1):
                curr_code, _, expr = lookup_code_at_offset(
                    start_code, k, mode=mode, stride=stride, mantra=mantra
                )
                results.append({
                    "entry_number": k,
                    "sequence_code": curr_code,
                    "formatted_expression": expr,
                })
            return results

        prefix, suffix = split_start_code(start_code)
        start_num = letters_to_number(suffix)

        if search_term and search_term.strip():
            st_clean = search_term.strip().upper()
            match_count = 0
            # Scan for matches up to requested limit (max 5,000 matches for responsiveness)
            scan_max = min(total_entries, 100_000)
            buf = bytearray(suffix, "ascii")
            prev_code = f"{prefix}{suffix}"
            for k in range(1, scan_max + 1):
                _odometer_next(buf)
                curr_code = f"{prefix}{buf.decode('ascii')}"
                expr = format_expression(prev_code, entry_index=k, stride=stride, mantra=mantra)
                if st_clean in curr_code.upper() or st_clean in expr.upper() or st_clean in str(k):
                    if match_count >= off:
                        results.append({
                            "entry_number": k,
                            "sequence_code": curr_code,
                            "formatted_expression": expr,
                        })
                        if len(results) >= lim:
                            break
                    match_count += 1
                prev_code = curr_code
            return results
        else:
            # Direct slice in O(1) seek + linear odometer step
            start_k = off + 1
            end_k = min(total_entries, off + lim)
            if start_k > end_k:
                return results
            prev_letters = number_to_letters(start_num + start_k - 1) if start_k > 1 else suffix
            buf = bytearray(prev_letters, "ascii")
            prev_code = f"{prefix}{prev_letters}"
            for k in range(start_k, end_k + 1):
                _odometer_next(buf)
                curr_code = f"{prefix}{buf.decode('ascii')}"
                expr = format_expression(prev_code, entry_index=k, stride=stride, mantra=mantra)
                results.append({
                    "entry_number": k,
                    "sequence_code": curr_code,
                    "formatted_expression": expr,
                })
                prev_code = curr_code
            return results

    def iter_batch_entries(
        self,
        batch_id: int,
        start_k: int = 1,
        end_k: Optional[int] = None,
        template: Optional[str] = None,
    ) -> Generator[Tuple[int, str, str], None, None]:
        """
        Stream (entry_number, sequence_code, formatted_expression) lazily for a batch
        using O(1) memory overhead and fast in-place odometer iteration. Safe for
        unlimited batch sizes (Billions, Trillions, Quadrillions, and beyond).
        """
        batch = self.get_batch_by_id(batch_id)
        if not batch:
            return

        total_entries = batch["requested_entries"]
        k_start = max(1, start_k)
        k_end = min(total_entries, end_k) if end_k is not None else total_entries
        if k_start > k_end:
            return

        mode = batch.get("progression_mode") or "alpha_bijective"
        stride = max(1, int(batch.get("stride") or 1))
        mantra = batch.get("mantra_text") or ""

        from core.sequence_generator import (
            _odometer_next,
            letters_to_number,
            lookup_code_at_offset,
            number_to_letters,
            split_start_code,
        )
        from core.expression_formatter import format_expression

        if mode != "alpha_bijective" or stride != 1:
            start_code = batch["starting_code"]
            for k in range(k_start, k_end + 1):
                curr_code, _, expr = lookup_code_at_offset(
                    start_code, k, template=template, mode=mode, stride=stride, mantra=mantra
                )
                yield k, curr_code, expr
            return

        prefix, suffix = split_start_code(batch["starting_code"])
        start_num = letters_to_number(suffix)

        prev_letters = number_to_letters(start_num + k_start - 1) if k_start > 1 else suffix
        buf = bytearray(prev_letters, "ascii")
        prev_code = f"{prefix}{prev_letters}"
        for k in range(k_start, k_end + 1):
            _odometer_next(buf)
            curr_code = f"{prefix}{buf.decode('ascii')}"
            expr = format_expression(prev_code, template=template, entry_index=k, stride=stride, mantra=mantra)
            yield k, curr_code, expr
            prev_code = curr_code

    def get_batch_entries_count(
        self, batch_id: int, search_term: Optional[str] = None
    ) -> int:
        """
        Get total count of entries for a batch, considering search filter.
        """
        batch = self.get_batch_by_id(batch_id)
        if not batch:
            return 0

        if search_term and search_term.strip():
            return len(self.get_batch_entries(batch_id, search_term=search_term, limit=10_000))
        return batch["requested_entries"]

    def delete_batch(self, batch_id: int) -> bool:
        """
        Delete a batch by ID. Automatically cascades deletion to its entries.
        """
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM generation_batches WHERE id = ?", (batch_id,))
            conn.commit()
            return cursor.rowcount > 0

    def find_matching_batch(
        self,
        starting_code: str,
        requested_entries: int,
        first_sequence: str,
        last_sequence: str,
        mantra_text: str = "",
        progression_mode: str = "alpha_bijective",
        stride: int = 1,
    ) -> Optional[int]:
        """
        Check if an identical batch has already been saved to prevent accidental duplicate saves.
        Includes progression_mode and stride so count=1 batches in different modes stay distinct.
        Returns the batch ID if found, otherwise None.
        """
        encoded_count = _encode_db_count(requested_entries)
        norm_mode = (progression_mode or "alpha_bijective").strip() or "alpha_bijective"
        norm_stride = max(1, int(stride or 1))
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            if mantra_text:
                cursor.execute(
                    """
                    SELECT b.id
                    FROM generation_batches b
                    LEFT JOIN mantras m ON b.mantra_id = m.id
                    WHERE b.starting_code = ? AND b.requested_entries = ?
                      AND b.first_sequence = ? AND b.last_sequence = ?
                      AND (b.mantra_text = ? OR m.text = ?)
                      AND COALESCE(b.progression_mode, 'alpha_bijective') = ?
                      AND COALESCE(b.stride, 1) = ?
                    ORDER BY b.id DESC LIMIT 1
                    """,
                    (
                        starting_code,
                        encoded_count,
                        first_sequence,
                        last_sequence,
                        mantra_text,
                        mantra_text,
                        norm_mode,
                        norm_stride,
                    ),
                )
            else:
                cursor.execute(
                    """
                    SELECT b.id
                    FROM generation_batches b
                    WHERE b.starting_code = ? AND b.requested_entries = ?
                      AND b.first_sequence = ? AND b.last_sequence = ?
                      AND COALESCE(b.mantra_text, '') = '' AND b.mantra_id IS NULL
                      AND COALESCE(b.progression_mode, 'alpha_bijective') = ?
                      AND COALESCE(b.stride, 1) = ?
                    ORDER BY b.id DESC LIMIT 1
                    """,
                    (
                        starting_code,
                        encoded_count,
                        first_sequence,
                        last_sequence,
                        norm_mode,
                        norm_stride,
                    ),
                )
            row = cursor.fetchone()
            return row["id"] if row else None

    def get_distinct_starting_codes(self, limit: Optional[int] = None) -> List[str]:
        """
        Get a list of distinct starting codes for UI filtering.
        When limit is specified, caps results to prevent UI hangs on huge datasets.
        """
        query = "SELECT DISTINCT starting_code FROM generation_batches ORDER BY starting_code ASC"
        params: List[Any] = []
        if limit is not None:
            query += " LIMIT ?"
            params.append(max(1, int(limit)))
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [row[0] for row in cursor.fetchall()]

    # =========================================================================
    # Database Deduplication & Multi-File Chunking (Sharding)
    # =========================================================================

    def get_chunks_dir(self) -> str:
        """
        Directory where archived chunk SQLite files are stored alongside the main DB.
        """
        return os.path.join(os.path.dirname(os.path.abspath(self.db_path)), "chunks")

    def get_split_settings(self) -> Dict[str, Any]:
        """
        Retrieve persistent Auto-Split & chunk sizing settings.
        """
        enabled_raw = self.get_setting("auto_split_enabled", default="1" if self.DEFAULT_AUTO_SPLIT_ENABLED else "0")
        batches_raw = self.get_setting("chunk_max_batches", default=str(self.DEFAULT_CHUNK_MAX_BATCHES))
        mb_raw = self.get_setting("chunk_max_mb", default=str(self.DEFAULT_CHUNK_MAX_MB))

        try:
            max_batches = max(500, int(batches_raw))
        except ValueError:
            max_batches = self.DEFAULT_CHUNK_MAX_BATCHES
        try:
            max_mb = max(2, int(mb_raw))
        except ValueError:
            max_mb = self.DEFAULT_CHUNK_MAX_MB

        return {
            "auto_split_enabled": enabled_raw in ("1", "true", "True", "yes"),
            "chunk_max_batches": max_batches,
            "chunk_max_mb": max_mb,
        }

    def save_split_settings(self, enabled: bool, max_batches: int, max_mb: int) -> None:
        self.set_setting("auto_split_enabled", "1" if enabled else "0")
        self.set_setting("chunk_max_batches", str(max(500, int(max_batches))))
        self.set_setting("chunk_max_mb", str(max(2, int(max_mb))))

    def deduplicate_mantras(self) -> int:
        """
        Normalize repeated inline mantra_text strings into the `mantras` lookup table.
        Returns number of rows updated.
        """
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM generation_batches WHERE mantra_text IS NOT NULL AND mantra_text != '' LIMIT 1;"
            )
            if cursor.fetchone() is None:
                return 0

            cursor.execute("BEGIN IMMEDIATE;")
            try:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO mantras (text)
                    SELECT DISTINCT mantra_text
                    FROM generation_batches
                    WHERE mantra_text IS NOT NULL AND mantra_text != '';
                    """
                )
                cursor.execute(
                    """
                    UPDATE generation_batches
                    SET mantra_id = (SELECT m.id FROM mantras m WHERE m.text = generation_batches.mantra_text),
                        mantra_text = ''
                    WHERE mantra_text IS NOT NULL AND mantra_text != '';
                    """
                )
                updated = cursor.rowcount
                conn.commit()
                return max(0, updated)
            except Exception:
                conn.rollback()
                raise

    def get_shard_path(self, shard: Dict[str, Any]) -> str:
        """
        Resolve absolute path for a registered chunk file, preferring chunks_dir + filename
        so folders remain portable even if moved to another path.
        """
        filename = shard.get("chunk_filename", "")
        candidate = os.path.join(self.get_chunks_dir(), filename)
        if os.path.isfile(candidate):
            return candidate
        return shard.get("chunk_path", candidate)

    def get_shards(self) -> List[Dict[str, Any]]:
        """
        Return catalog of archived chunk database files registered in db_shards.
        """
        if self.is_shard:
            return []
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM db_shards ORDER BY id ASC;")
            shards = [dict(row) for row in cursor.fetchall()]

        for s in shards:
            p = self.get_shard_path(s)
            s["total_entries"] = _decode_db_count(s.get("total_entries", 0))
            s["resolved_path"] = p
            s["exists"] = os.path.isfile(p)
            if s["exists"]:
                s["file_size_bytes"] = os.path.getsize(p)
        return shards

    def sync_shard_metadata(self, shard_id: int) -> None:
        """
        Refresh batch_count, total_entries, and file_size_bytes for a shard after edits/deletions.
        """
        if self.is_shard:
            return
        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM db_shards WHERE id = ?", (shard_id,))
            row = cursor.fetchone()
            if not row:
                return
            shard = dict(row)

        p = self.get_shard_path(shard)
        if not os.path.isfile(p):
            return

        sc = sqlite3.connect(p, timeout=30.0)
        try:
            sc_cur = sc.cursor()
            sc_cur.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM generation_batches;")
            cnt, min_id, max_id = sc_cur.fetchone()
            sc_cur.execute("SELECT requested_entries FROM generation_batches;")
            tot_e = sum(_decode_db_count(r[0]) for r in sc_cur.fetchall())
        finally:
            sc.close()

        fsize = os.path.getsize(p)
        with self.connection_scope() as conn:
            cur = conn.cursor()
            if cnt == 0:
                cur.execute("DELETE FROM db_shards WHERE id = ?", (shard_id,))
            else:
                cur.execute(
                    """
                    UPDATE db_shards
                    SET batch_count = ?, total_entries = ?, min_batch_id = ?, max_batch_id = ?, file_size_bytes = ?
                    WHERE id = ?
                    """,
                    (cnt, _encode_db_count(tot_e), min_id or 0, max_id or 0, fsize, shard_id),
                )
            conn.commit()

    def find_batch_in_any_shard(self, batch_id: int) -> Optional[Tuple[Dict[str, Any], str]]:
        """
        Locate a batch by ID across the active database and all archived chunk files.
        Returns (batch_dict, db_path) or None.
        """
        batch = self.get_batch_by_id(batch_id)
        if batch:
            return batch, self.db_path

        for shard in self.get_shards():
            if not shard.get("exists"):
                continue
            if shard["min_batch_id"] <= batch_id <= shard["max_batch_id"]:
                shard_mgr = DatabaseManager(db_path=shard["resolved_path"], is_shard=True)
                b = shard_mgr.get_batch_by_id(batch_id)
                if b:
                    return b, shard["resolved_path"]
        return None

    def _next_chunk_filepath(self) -> Tuple[str, str]:
        chunks_dir = self.get_chunks_dir()
        os.makedirs(chunks_dir, exist_ok=True)
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COALESCE(MAX(id), 0) FROM db_shards;")
            next_num = int(cur.fetchone()[0]) + 1

        while True:
            fname = f"series_chunk_{next_num:04d}.sqlite3"
            fpath = os.path.join(chunks_dir, fname)
            if not os.path.exists(fpath):
                return fname, fpath
            next_num += 1

    def archive_oldest_batches_to_chunk(self, batch_limit: int) -> Optional[Dict[str, Any]]:
        """
        Atomically move the oldest `batch_limit` batches from the active database into
        a new self-contained chunk SQLite file in chunks/.
        Returns the created shard metadata dict, or None if there were no batches to archive.
        """
        if self.is_shard or batch_limit <= 0:
            return None

        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id FROM generation_batches ORDER BY id ASC LIMIT 1 OFFSET ?;",
                (batch_limit - 1,),
            )
            cutoff_row = cur.fetchone()
            if not cutoff_row:
                cur.execute("SELECT MAX(id) FROM generation_batches;")
                max_row = cur.fetchone()
                if not max_row or max_row[0] is None:
                    return None
                cutoff_id = int(max_row[0])
            else:
                cutoff_id = int(cutoff_row[0])

            cur.execute(
                """
                SELECT COUNT(*), MIN(id), MAX(id),
                       MIN(created_at), MAX(created_at)
                FROM generation_batches
                WHERE id <= ?
                """,
                (cutoff_id,),
            )
            agg = cur.fetchone()
            batch_count = int(agg[0] or 0)
            if batch_count == 0:
                return None
            cur.execute("SELECT requested_entries FROM generation_batches WHERE id <= ?;", (cutoff_id,))
            total_entries = sum(_decode_db_count(r[0]) for r in cur.fetchall())
            min_id, max_id, min_dt, max_dt = (
                int(agg[1]), int(agg[2]), agg[3] or "", agg[4] or ""
            )

            cur.execute("SELECT starting_code FROM generation_batches WHERE id = ?", (min_id,))
            r_first = cur.fetchone()
            first_code = r_first[0] if r_first else ""

            cur.execute("SELECT starting_code FROM generation_batches WHERE id = ?", (max_id,))
            r_last = cur.fetchone()
            last_code = r_last[0] if r_last else ""

        chunk_filename, chunk_path = self._next_chunk_filepath()

        # Initialize chunk schema first
        shard_mgr = DatabaseManager(db_path=chunk_path, is_shard=True)
        del shard_mgr

        # Atomically transfer rows using SQLite ATTACH DATABASE
        conn = sqlite3.connect(self.db_path, timeout=60.0)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 60000;")
        try:
            conn.execute("ATTACH DATABASE ? AS chunk_db;", (chunk_path,))
            conn.execute("BEGIN IMMEDIATE;")
            try:
                # Copy unique mantra texts used by archived batches
                conn.execute(
                    """
                    INSERT OR IGNORE INTO chunk_db.mantras (text)
                    SELECT DISTINCT COALESCE(NULLIF(b.mantra_text, ''), m.text)
                    FROM main.generation_batches b
                    LEFT JOIN main.mantras m ON b.mantra_id = m.id
                    WHERE b.id <= ?
                      AND COALESCE(NULLIF(b.mantra_text, ''), m.text, '') != '';
                    """,
                    (cutoff_id,),
                )
                # Copy batches preserving original batch IDs
                conn.execute(
                    """
                    INSERT INTO chunk_db.generation_batches (
                        id, created_at, starting_code, requested_entries,
                        first_sequence, last_sequence, mantra_text, mantra_id,
                        progression_mode, stride
                    )
                    SELECT
                        b.id, b.created_at, b.starting_code, b.requested_entries,
                        b.first_sequence, b.last_sequence, '', cm.id,
                        COALESCE(b.progression_mode, 'alpha_bijective'),
                        COALESCE(b.stride, 1)
                    FROM main.generation_batches b
                    LEFT JOIN main.mantras m ON b.mantra_id = m.id
                    LEFT JOIN chunk_db.mantras cm ON cm.text = COALESCE(NULLIF(b.mantra_text, ''), m.text, '')
                    WHERE b.id <= ?
                    ORDER BY b.id ASC;
                    """,
                    (cutoff_id,),
                )
                # Remove moved batches from active DB (sqlite_sequence retains max ID automatically)
                conn.execute("DELETE FROM main.generation_batches WHERE id <= ?;", (cutoff_id,))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                try:
                    conn.execute("DETACH DATABASE chunk_db;")
                except Exception:
                    pass
        finally:
            conn.close()

        # Flush chunk WAL so chunk file is self-contained on disk
        c_conn = sqlite3.connect(chunk_path, timeout=30.0)
        try:
            c_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            c_conn.execute("PRAGMA journal_mode = DELETE;")
        finally:
            c_conn.close()

        file_size = os.path.getsize(chunk_path) if os.path.isfile(chunk_path) else 0
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO db_shards (
                    chunk_filename, chunk_path, min_batch_id, max_batch_id,
                    batch_count, total_entries, min_created_at, max_created_at,
                    first_starting_code, last_starting_code, file_size_bytes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk_filename, chunk_path, min_id, max_id,
                    batch_count, _encode_db_count(total_entries), min_dt, max_dt,
                    first_code, last_code, file_size, now_str,
                ),
            )
            shard_id = cur.lastrowid
            conn.commit()
            return {
                "id": shard_id,
                "chunk_filename": chunk_filename,
                "chunk_path": chunk_path,
                "resolved_path": chunk_path,
                "min_batch_id": min_id,
                "max_batch_id": max_id,
                "batch_count": batch_count,
                "total_entries": total_entries,
                "min_created_at": min_dt,
                "max_created_at": max_dt,
                "first_starting_code": first_code,
                "last_starting_code": last_code,
                "file_size_bytes": file_size,
                "created_at": now_str,
            }

    def _maybe_auto_split(self) -> Optional[Dict[str, Any]]:
        """
        Fast threshold check after save_batch(). Archives oldest chunk when active DB exceeds limits.
        Does NOT run VACUUM automatically so SQLite reuses free pages with near-zero latency.
        """
        if self.is_shard:
            return None
        settings = self.get_split_settings()
        if not settings["auto_split_enabled"]:
            return None

        max_batches = settings["chunk_max_batches"]
        max_bytes = settings["chunk_max_mb"] * 1024 * 1024

        active_count = self.get_batches_count()
        active_bytes = os.path.getsize(self.db_path) if os.path.isfile(self.db_path) else 0

        # Keep a small buffer (1,000 newest batches) in active DB for instant startup/Auto chaining
        if active_count >= max_batches + 1_000:
            return self.archive_oldest_batches_to_chunk(max_batches)
        if active_bytes >= max_bytes and active_count >= 2_500:
            est_per_row = max(120, active_bytes // max(1, active_count))
            target_move = min(max_batches, max(1_000, active_count - 1_000))
            size_capped_move = min(target_move, max(1_000, int((max_bytes * 0.8) / est_per_row)))
            return self.archive_oldest_batches_to_chunk(size_capped_move)
        return None

    def split_database_into_chunks(
        self,
        max_batches_per_chunk: Optional[int] = None,
        max_mb_per_chunk: Optional[int] = None,
        vacuum_after: bool = True,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        """
        Split an overgrown active database into size-bounded chunk files in chunks/,
        deduplicate repeated mantra strings, and optionally run VACUUM on the active DB.
        """
        if self.is_shard:
            raise ValueError("Cannot split a shard file itself.")

        settings = self.get_split_settings()
        max_batches = max(500, int(max_batches_per_chunk or settings["chunk_max_batches"]))
        max_mb = max(2, int(max_mb_per_chunk or settings["chunk_max_mb"]))
        max_bytes = max_mb * 1024 * 1024

        size_before = os.path.getsize(self.db_path) if os.path.isfile(self.db_path) else 0

        if progress_callback:
            progress_callback(0, 100, "Deduplicating repeated mantra strings...")
        self.deduplicate_mantras()

        active_count = self.get_batches_count()
        # Keep the newest slice active (up to min(max_batches - 1, 10_000) or < max_mb)
        target_active_keep = min(max_batches, 5_000) if active_count > max_batches else active_count

        # Adjust per-chunk batch limit if max_mb is tighter than max_batches
        est_bytes_per_row = 160
        if active_count > 0 and size_before > 0:
            est_bytes_per_row = max(110, min(2048, size_before // active_count))
        size_based_batches = max(500, int((max_bytes * 0.75) / est_bytes_per_row))
        per_chunk = min(max_batches, size_based_batches)

        # Ensure target keep in active DB is also within per_chunk
        target_active_keep = min(per_chunk, max(500, target_active_keep))
        to_move_total = max(0, active_count - target_active_keep)

        created_shards = []
        moved_total = 0

        while moved_total < to_move_total:
            remaining = to_move_total - moved_total
            batch_slice = min(per_chunk, remaining)
            if batch_slice <= 0:
                break
            shard = self.archive_oldest_batches_to_chunk(batch_slice)
            if not shard:
                break
            created_shards.append(shard)
            moved_total += shard["batch_count"]
            if progress_callback:
                pct = int((moved_total / max(1, to_move_total)) * 85)
                progress_callback(
                    pct,
                    100,
                    f"Created {shard['chunk_filename']} ({moved_total:,} / {to_move_total:,} batches moved)...",
                )

        if vacuum_after:
            if progress_callback:
                progress_callback(90, 100, "Compacting active database (VACUUM)...")
            self.shrink_and_vacuum_database()

        if progress_callback:
            progress_callback(100, 100, "Database chunking complete!")

        size_after = os.path.getsize(self.db_path) if os.path.isfile(self.db_path) else 0
        return {
            "chunks_created": len(created_shards),
            "batches_moved": moved_total,
            "active_remaining": self.get_batches_count(),
            "size_before": size_before,
            "size_after": size_after,
            "shards": created_shards,
        }

    def shrink_and_vacuum_database(self) -> Tuple[bool, str, int, int]:
        """
        Deduplicates mantra strings, purges redundant physical entries from generated_entries,
        and executes SQLite VACUUM to reclaim disk space.
        Returns:
            (success, message, size_before_bytes, size_after_bytes)
        """
        if not os.path.isfile(self.db_path):
            return False, "Database file not found.", 0, 0

        size_before = os.path.getsize(self.db_path)

        # Normalize any legacy inline mantra_text before compacting
        self.deduplicate_mantras()

        with self.connection_scope() as conn:
            cursor = conn.cursor()
            cursor.execute("DROP TABLE IF EXISTS generated_entries;")
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS generated_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id INTEGER NOT NULL REFERENCES generation_batches(id) ON DELETE CASCADE,
                    entry_number INTEGER NOT NULL,
                    sequence_code TEXT NOT NULL,
                    formatted_expression TEXT NOT NULL
                )
                """
            )
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_entries_batch_id ON generated_entries(batch_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_entries_batch_entry ON generated_entries(batch_id, entry_number);")
            conn.commit()

        # VACUUM must run outside an active transaction
        conn = sqlite3.connect(self.db_path, timeout=60.0)
        try:
            conn.execute("PRAGMA busy_timeout = 60000;")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.execute("VACUUM;")
        finally:
            conn.close()

        size_after = os.path.getsize(self.db_path)
        saved_mb = (size_before - size_after) / (1024 * 1024)
        size_after_kb = size_after / 1024
        size_after_str = (
            f"{size_after_kb / 1024:.2f} MB" if size_after_kb >= 1024 else f"{size_after_kb:.1f} KB"
        )

        msg = (
            f"Database successfully compacted and optimized!\n\n"
            f"Original Size: {size_before / (1024*1024):.2f} MB\n"
            f"New Size: {size_after_str}\n"
            f"Space Reclaimed: {max(0.0, saved_mb):.2f} MB"
        )
        return True, msg, size_before, size_after

    def flush_wal(self) -> None:
        """Checkpoint and truncate the SQLite WAL journal safely before power-off."""
        if not os.path.exists(self.db_path):
            return
        try:
            with self.connection_scope() as conn:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                conn.commit()
        except Exception:
            pass

    @staticmethod
    def validate_database_file(file_path: str) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Validates that a file is a valid AlphaNumeric Pattern Series SQLite database.
        Returns:
            (is_valid, error_message, info_dict)
            info_dict contains:
              - 'batches_count': int
              - 'entries_count': int
              - 'file_size_bytes': int
              - 'starting_codes': List[str]
        """
        if not file_path or not os.path.isfile(file_path):
            return False, f"File does not exist: {file_path}", {}

        if os.path.getsize(file_path) == 0:
            return False, "Selected file is empty (0 bytes).", {}

        try:
            conn = sqlite3.connect(file_path, timeout=10.0)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # Verify tables exist
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {row["name"] for row in cursor.fetchall()}

            required_tables = {"generation_batches", "generated_entries"}
            missing_tables = required_tables - tables
            if missing_tables:
                conn.close()
                return (
                    False,
                    f"Invalid database schema: missing required table(s): {', '.join(missing_tables)}",
                    {},
                )

            # Get counts and info
            cursor.execute("SELECT COUNT(*) FROM generation_batches;")
            batches_count = cursor.fetchone()[0]

            cursor.execute("SELECT requested_entries FROM generation_batches;")
            entries_count = sum(_decode_db_count(r[0]) for r in cursor.fetchall())

            cursor.execute("SELECT DISTINCT starting_code FROM generation_batches ORDER BY starting_code ASC LIMIT 500;")
            starting_codes = [row[0] for row in cursor.fetchall()]

            conn.close()
            return True, "", {
                "batches_count": batches_count,
                "entries_count": entries_count,
                "file_size_bytes": os.path.getsize(file_path),
                "starting_codes": starting_codes,
            }
        except sqlite3.DatabaseError as exc:
            return False, f"Not a valid SQLite database file:\n{exc}", {}
        except Exception as exc:
            return False, f"Error inspecting database file:\n{exc}", {}

    def backup_database(
        self,
        dest_path: str,
        progress_callback: Optional[Callable[[int, int, int], None]] = None,
    ) -> bool:
        """
        Create a full, consistent SQLite backup to a user-specified destination path.
        Guarantees transactional integrity and flushes WAL changes cleanly.
        """
        abs_dest = os.path.abspath(dest_path)
        abs_src = os.path.abspath(self.db_path)
        if abs_dest == abs_src:
            raise ValueError("Backup destination cannot be the active database file itself.")

        dest_dir = os.path.dirname(abs_dest)
        if dest_dir:
            os.makedirs(dest_dir, exist_ok=True)

        with self.connection_scope() as src_conn:
            dest_conn = sqlite3.connect(abs_dest, timeout=60.0)
            dest_conn.execute("PRAGMA busy_timeout = 60000;")
            try:
                if progress_callback:
                    def step_cb(status: int, remaining: int, total: int):
                        progress_callback(status, remaining, total)
                    src_conn.backup(dest_conn, pages=250, progress=step_cb)
                else:
                    src_conn.backup(dest_conn)
            finally:
                dest_conn.close()
        return True

    def restore_database(
        self, backup_path: str, create_safety_backup: bool = True
    ) -> Tuple[bool, str, Optional[str]]:
        """
        Restores/replaces the current active database with a specified backup file.
        Optionally creates a safety snapshot of the active database before replacing.
        Returns:
            (success, message, safety_backup_path)
        """
        is_valid, err_msg, info = self.validate_database_file(backup_path)
        if not is_valid:
            return False, f"Cannot restore: {err_msg}", None

        safety_backup_path: Optional[str] = None
        if create_safety_backup and os.path.isfile(self.db_path):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            db_dir = os.path.dirname(os.path.abspath(self.db_path))
            safety_backup_path = os.path.join(
                db_dir, f"series_database_safety_backup_{timestamp}.sqlite3"
            )
            try:
                self.backup_database(safety_backup_path)
            except Exception as exc:
                return False, f"Could not create pre-restore safety backup: {exc}", None

        # Restore from backup_path into self.db_path using SQLite backup API
        abs_src = os.path.abspath(backup_path)
        abs_dest = os.path.abspath(self.db_path)
        os.makedirs(os.path.dirname(abs_dest), exist_ok=True)

        src_conn = sqlite3.connect(abs_src, timeout=60.0)
        dest_conn = sqlite3.connect(abs_dest, timeout=60.0)
        dest_conn.execute("PRAGMA busy_timeout = 60000;")
        try:
            src_conn.backup(dest_conn)
        finally:
            src_conn.close()
            dest_conn.close()

        # Re-initialize schema/pragmas/settings table if needed
        self._init_db()

        batches_cnt = info.get("batches_count", 0)
        entries_cnt = info.get("entries_count", 0)
        msg = (
            f"Successfully restored database from backup.\n"
            f"Restored {batches_cnt:,} batch(es) and {entries_cnt:,} total entries."
        )
        return True, msg, safety_backup_path

    def merge_database(
        self,
        source_path: str,
        progress_callback: Optional[Callable[[int, int], None]] = None,
        chunk_size: int = 10_000,
    ) -> Tuple[int, int]:
        """
        Imports and merges all batches and entries from another database into the active database.
        Existing batches and settings in the active database are preserved without overwriting.
        Returns:
            (imported_batches_count, imported_entries_count)
        """
        is_valid, err_msg, info = self.validate_database_file(source_path)
        if not is_valid:
            raise ValueError(f"Cannot merge database: {err_msg}")

        total_batches = info.get("batches_count", 0)
        imported_batches = 0
        imported_entries = 0

        src_conn = sqlite3.connect(source_path, timeout=60.0)
        src_conn.row_factory = sqlite3.Row
        src_cursor = src_conn.cursor()

        try:
            # Check source schema for inline mantra_text and/or normalized mantras table
            src_cursor.execute("PRAGMA table_info(generation_batches);")
            src_cols = {row["name"] for row in src_cursor.fetchall()}
            has_mantra = "mantra_text" in src_cols
            has_mantra_id = "mantra_id" in src_cols

            src_cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='mantras';")
            has_mantras_table = src_cursor.fetchone() is not None

            if has_mantra_id and has_mantras_table:
                mantra_expr = "COALESCE(NULLIF(b.mantra_text, ''), m.text, '') AS mantra_text"
                join_clause = " LEFT JOIN mantras m ON b.mantra_id = m.id"
            elif has_mantra:
                mantra_expr = "COALESCE(b.mantra_text, '') AS mantra_text"
                join_clause = ""
            else:
                mantra_expr = "'' AS mantra_text"
                join_clause = ""

            src_cursor.execute(
                f"SELECT b.id, b.created_at, b.starting_code, b.requested_entries, b.first_sequence, b.last_sequence, "
                f"{'COALESCE(b.progression_mode, \"alpha_bijective\")' if 'progression_mode' in src_cols else '\"alpha_bijective\"'} AS progression_mode, "
                f"{'COALESCE(b.stride, 1)' if 'stride' in src_cols else '1'} AS stride, "
                f"{mantra_expr} "
                f"FROM generation_batches b{join_clause} ORDER BY b.id ASC;"
            )
            batches_to_import = src_cursor.fetchall()

            mantra_cache: Dict[str, Optional[int]] = {}
            with self.connection_scope() as dest_conn:
                dest_cursor = dest_conn.cursor()
                dest_cursor.execute("BEGIN TRANSACTION;")
                try:
                    for batch_row in batches_to_import:
                        mantra_val = batch_row["mantra_text"] or ""
                        if mantra_val not in mantra_cache:
                            mantra_cache[mantra_val] = self._get_or_create_mantra_id(dest_cursor, mantra_val)
                        mantra_id = mantra_cache[mantra_val]

                        dest_cursor.execute(
                            """
                            INSERT INTO generation_batches (
                                created_at, starting_code, requested_entries, first_sequence, last_sequence,
                                mantra_text, mantra_id, progression_mode, stride
                            ) VALUES (?, ?, ?, ?, ?, '', ?, ?, ?)
                            """,
                            (
                                batch_row["created_at"],
                                batch_row["starting_code"],
                                batch_row["requested_entries"],
                                batch_row["first_sequence"],
                                batch_row["last_sequence"],
                                mantra_id,
                                batch_row["progression_mode"] or "alpha_bijective",
                                int(batch_row["stride"] or 1),
                            ),
                        )
                        imported_batches += 1
                        imported_entries += _decode_db_count(batch_row["requested_entries"])
                        if progress_callback:
                            progress_callback(imported_batches, total_batches)

                    dest_conn.commit()
                except Exception:
                    dest_conn.rollback()
                    raise
        finally:
            src_conn.close()

        return imported_batches, imported_entries

    # ------------------------------------------------------------------
    # v5.0 Named Custom Templates, Crash-Safe Checkpoints & Chain Auditor
    # ------------------------------------------------------------------

    def save_custom_template(self, name: str, template: str) -> None:
        from core.expression_formatter import validate_expression_template

        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Template name cannot be empty.")
        valid_tmpl = validate_expression_template(template)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO expression_templates (name, template, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET template = excluded.template, created_at = excluded.created_at
                """,
                (clean_name, valid_tmpl, now_str),
            )
            conn.commit()

    def get_custom_templates(self) -> List[Dict[str, str]]:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("SELECT name, template, created_at FROM expression_templates ORDER BY name ASC;")
            return [dict(r) for r in cur.fetchall()]

    def delete_custom_template(self, name: str) -> bool:
        clean_name = (name or "").strip()
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM expression_templates WHERE name = ?;", (clean_name,))
            deleted = cur.rowcount > 0
            conn.commit()
            return deleted

    def save_auto_checkpoint(
        self,
        starting_code: str,
        count: int,
        progression_mode: str = "alpha_bijective",
        stride: int = 1,
        mantra_text: str = "",
        cycles_completed: int = 0,
        total_generated: int = 0,
    ) -> None:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO session_checkpoints (
                    id, active, starting_code, count_str, progression_mode, stride,
                    mantra_text, cycles_completed, total_generated_str, updated_at
                ) VALUES (1, 1, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    active = 1,
                    starting_code = excluded.starting_code,
                    count_str = excluded.count_str,
                    progression_mode = excluded.progression_mode,
                    stride = excluded.stride,
                    mantra_text = excluded.mantra_text,
                    cycles_completed = excluded.cycles_completed,
                    total_generated_str = excluded.total_generated_str,
                    updated_at = excluded.updated_at
                """,
                (
                    starting_code,
                    str(int(count)),
                    (progression_mode or "alpha_bijective").strip().lower(),
                    max(1, int(stride)),
                    mantra_text or "",
                    int(cycles_completed),
                    str(int(total_generated)),
                    now_str,
                ),
            )
            conn.commit()

    def clear_auto_checkpoint(self) -> None:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE session_checkpoints SET active = 0 WHERE id = 1;")
            conn.commit()

    def get_auto_checkpoint(self) -> Optional[Dict[str, Any]]:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM session_checkpoints WHERE id = 1 AND active = 1;")
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["count"] = int(d.get("count_str") or 100)
            d["total_generated"] = int(d.get("total_generated_str") or 0)
            return d

    def audit_chain_continuity(
        self,
        include_shards: bool = True,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        """
        Audit saved batches chronologically (archived chunks -> active DB) for:
        1) Exact O(1) first/last sequence math parity under batch progression_mode & stride.
        2) Consecutive chain continuity (batch[i].last_sequence == batch[i+1].starting_code).
        """
        from core.sequence_generator import lookup_code_at_offset

        sources: List[Tuple[str, str]] = []
        if include_shards and not self.is_shard:
            for shard in self.get_shards():
                if shard.get("exists") and os.path.isfile(shard["resolved_path"]):
                    sources.append((shard["chunk_filename"], shard["resolved_path"]))
        sources.append(("Active Database", self.db_path))

        all_batches: List[Dict[str, Any]] = []
        for label, path in sources:
            mgr = self if path == self.db_path else DatabaseManager(db_path=path, is_shard=True)
            with mgr.connection_scope() as conn:
                cur = conn.cursor()
                cur.execute(
                    """
                    SELECT id, created_at, starting_code, requested_entries, first_sequence, last_sequence,
                           COALESCE(progression_mode, 'alpha_bijective') AS progression_mode,
                           COALESCE(stride, 1) AS stride
                    FROM generation_batches
                    ORDER BY id ASC;
                    """
                )
                for row in cur.fetchall():
                    d = dict(row)
                    d["requested_entries"] = _decode_db_count(d.get("requested_entries", 0))
                    d["source"] = label
                    all_batches.append(d)

        total = len(all_batches)
        math_errors: List[Dict[str, Any]] = []
        chain_breaks: List[Dict[str, Any]] = []
        total_entries_verified = 0
        prev_batch: Optional[Dict[str, Any]] = None

        for i, b in enumerate(all_batches):
            cnt = int(b["requested_entries"])
            mode = b.get("progression_mode") or "alpha_bijective"
            stride = max(1, int(b.get("stride") or 1))
            total_entries_verified += cnt
            try:
                exp_first, _, _ = lookup_code_at_offset(b["starting_code"], 1, mode=mode, stride=stride)
                exp_last, _, _ = lookup_code_at_offset(b["starting_code"], cnt, mode=mode, stride=stride)
                if exp_first != b["first_sequence"] or exp_last != b["last_sequence"]:
                    math_errors.append({
                        "batch_id": b["id"],
                        "source": b["source"],
                        "starting_code": b["starting_code"],
                        "expected_first": exp_first,
                        "actual_first": b["first_sequence"],
                        "expected_last": exp_last,
                        "actual_last": b["last_sequence"],
                    })
            except Exception as exc:
                math_errors.append({
                    "batch_id": b["id"],
                    "source": b["source"],
                    "starting_code": b["starting_code"],
                    "error": str(exc),
                })

            if prev_batch is not None and prev_batch["last_sequence"] != b["starting_code"]:
                chain_breaks.append({
                    "prev_batch_id": prev_batch["id"],
                    "prev_last_sequence": prev_batch["last_sequence"],
                    "next_batch_id": b["id"],
                    "next_starting_code": b["starting_code"],
                    "next_source": b["source"],
                })
            prev_batch = b

            if progress_callback and (i % 100 == 0 or i + 1 == total):
                progress_callback(i + 1, max(1, total), f"Auditing batch {i + 1:,} / {total:,}...")

        return {
            "total_batches": total,
            "total_entries": total_entries_verified,
            "math_errors": math_errors,
            "chain_breaks": chain_breaks,
            "is_clean": (len(math_errors) == 0 and len(chain_breaks) == 0),
        }

    # =========================================================================
    # v6.0.0 Persistent Sessions, Batch Tags, Export Profiles & Analytics
    # =========================================================================

    def save_workspace_session(self, tabs: List[Dict[str, Any]], active_index: int = 0) -> None:
        import json

        cleaned_tabs: List[Dict[str, Any]] = []
        for idx, st in enumerate(tabs or []):
            if not isinstance(st, dict):
                continue
            cleaned_tabs.append(
                {
                    "title": str(st.get("title") or f"Workspace {idx + 1}")[:48],
                    "start": str(st.get("start") or "A1JAVRIP"),
                    "count": str(st.get("count", 1000)),
                    "count_disp": str(st.get("count_disp") or ""),
                    "mode": str(st.get("mode") or "alpha_bijective"),
                    "stride": max(1, int(st.get("stride") or 1)),
                    "mantra": str(st.get("mantra") or ""),
                    "template": str(st.get("template") or ""),
                    "saved_id": st.get("saved_id"),
                    "filter_text": str(st.get("filter_text") or ""),
                }
            )
        payload = json.dumps(cleaned_tabs)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO workspace_sessions (id, tabs_json, active_index, updated_at)
                VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    tabs_json = excluded.tabs_json,
                    active_index = excluded.active_index,
                    updated_at = excluded.updated_at
                """,
                (payload, max(0, int(active_index)), now_str),
            )
            conn.commit()

    def load_workspace_session(self) -> Tuple[List[Dict[str, Any]], int]:
        import json

        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("SELECT tabs_json, active_index FROM workspace_sessions WHERE id = 1;")
            row = cur.fetchone()
            if not row:
                return [], 0
            raw_json = row["tabs_json"]
            active_idx = max(0, int(row["active_index"] or 0))
        try:
            parsed = json.loads(raw_json)
            if not isinstance(parsed, list):
                return [], 0
            valid_tabs = [t for t in parsed if isinstance(t, dict) and t.get("start")]
            if not valid_tabs:
                return [], 0
            return valid_tabs, min(active_idx, len(valid_tabs) - 1)
        except Exception:
            return [], 0

    def add_tag_to_batch(
        self, batch_id: int, tag_name: str, color_hex: str = "#0078D4"
    ) -> int:
        cleaned = str(tag_name or "").strip()[:48]
        if not cleaned:
            raise ValueError("Tag name cannot be empty.")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT OR IGNORE INTO batch_tags (name, color_hex, created_at) VALUES (?, ?, ?)",
                (cleaned, color_hex or "#0078D4", now_str),
            )
            cur.execute("SELECT id FROM batch_tags WHERE name = ?", (cleaned,))
            tag_id = int(cur.fetchone()["id"])
            cur.execute(
                "INSERT OR IGNORE INTO batch_tag_links (batch_id, tag_id) VALUES (?, ?)",
                (int(batch_id), tag_id),
            )
            conn.commit()
            return tag_id

    def remove_tag_from_batch(self, batch_id: int, tag_name: str) -> bool:
        cleaned = str(tag_name or "").strip()
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id FROM batch_tags WHERE name = ?", (cleaned,))
            row = cur.fetchone()
            if not row:
                return False
            cur.execute(
                "DELETE FROM batch_tag_links WHERE batch_id = ? AND tag_id = ?",
                (int(batch_id), int(row["id"])),
            )
            changed = cur.rowcount > 0
            conn.commit()
            return changed

    def get_batch_tags(self, batch_id: int) -> List[Dict[str, str]]:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT bt.id, bt.name, bt.color_hex
                FROM batch_tags bt
                JOIN batch_tag_links btl ON bt.id = btl.tag_id
                WHERE btl.batch_id = ?
                ORDER BY bt.name ASC
                """,
                (int(batch_id),),
            )
            return [dict(r) for r in cur.fetchall()]

    def list_all_tags(self) -> List[Dict[str, Any]]:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT bt.id, bt.name, bt.color_hex, COUNT(btl.batch_id) AS batch_count
                FROM batch_tags bt
                LEFT JOIN batch_tag_links btl ON bt.id = btl.tag_id
                GROUP BY bt.id
                ORDER BY batch_count DESC, bt.name ASC
                """
            )
            return [dict(r) for r in cur.fetchall()]

    def save_export_profile(
        self,
        name: str,
        fmt: str,
        compress_gzip: bool = False,
        split_max_rows: int = 0,
        write_sha256: bool = False,
    ) -> int:
        cleaned = str(name or "").strip()[:64]
        if not cleaned:
            raise ValueError("Export profile name cannot be empty.")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO export_profiles (name, fmt, compress_gzip, split_max_rows, write_sha256, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    fmt = excluded.fmt,
                    compress_gzip = excluded.compress_gzip,
                    split_max_rows = excluded.split_max_rows,
                    write_sha256 = excluded.write_sha256
                """,
                (
                    cleaned,
                    str(fmt or "csv").lower(),
                    1 if compress_gzip else 0,
                    max(0, int(split_max_rows or 0)),
                    1 if write_sha256 else 0,
                    now_str,
                ),
            )
            conn.commit()
            cur.execute("SELECT id FROM export_profiles WHERE name = ?", (cleaned,))
            return int(cur.fetchone()["id"])

    def get_export_profiles(self) -> List[Dict[str, Any]]:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM export_profiles ORDER BY name ASC;")
            rows = []
            for r in cur.fetchall():
                d = dict(r)
                d["compress_gzip"] = bool(d.get("compress_gzip"))
                d["write_sha256"] = bool(d.get("write_sha256"))
                rows.append(d)
            return rows

    def delete_export_profile(self, profile_id: int) -> bool:
        with self.connection_scope() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM export_profiles WHERE id = ?", (int(profile_id),))
            conn.commit()
            return cur.rowcount > 0

    def get_analytics_summary(self, include_shards: bool = True) -> Dict[str, Any]:
        """
        Compute aggregated mode breakdown, batch/entry totals, and total disk footprint
        across Active DB and archived shard files.
        """
        sources: List[str] = [self.db_path]
        shards = self.get_shards() if (include_shards and not self.is_shard) else []
        for s in shards:
            if s.get("exists") and os.path.isfile(s["resolved_path"]):
                sources.append(s["resolved_path"])

        mode_breakdown: Dict[str, Dict[str, int]] = {}
        total_batches = 0
        total_entries = 0
        disk_bytes = 0

        for path in sources:
            if os.path.isfile(path):
                disk_bytes += os.path.getsize(path)
            mgr = self if path == self.db_path else DatabaseManager(db_path=path, is_shard=True)
            with mgr.connection_scope() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT COALESCE(progression_mode, 'alpha_bijective') AS mode, requested_entries FROM generation_batches;"
                )
                for row in cur.fetchall():
                    mode_k = row["mode"]
                    cnt = _decode_db_count(row["requested_entries"])
                    bucket = mode_breakdown.setdefault(mode_k, {"batches": 0, "entries": 0})
                    bucket["batches"] += 1
                    bucket["entries"] += cnt
                    total_batches += 1
                    total_entries += cnt

        return {
            "total_batches": total_batches,
            "total_entries": total_entries,
            "disk_bytes": disk_bytes,
            "shard_count": len(shards),
            "mode_breakdown": mode_breakdown,
        }

    def compare_batches(self, batch_id_a: int, batch_id_b: int) -> Dict[str, Any]:
        """
        Side-by-side comparison between two saved batches showing mode/stride/mantra
        differences, entry delta, and whether Batch A chains seamlessly into Batch B.
        """
        ba = self.get_batch_by_id(batch_id_a)
        bb = self.get_batch_by_id(batch_id_b)
        if not ba or not bb:
            raise ValueError("Both batch IDs must exist in the active database to compare.")
        chain_a_to_b = ba["last_sequence"] == bb["starting_code"]
        chain_b_to_a = bb["last_sequence"] == ba["starting_code"]
        return {
            "batch_a": ba,
            "batch_b": bb,
            "same_mode": (ba.get("progression_mode") == bb.get("progression_mode")),
            "same_stride": (int(ba.get("stride") or 1) == int(bb.get("stride") or 1)),
            "same_mantra": ((ba.get("mantra_text") or "") == (bb.get("mantra_text") or "")),
            "entry_delta": int(bb["requested_entries"]) - int(ba["requested_entries"]),
            "chain_a_to_b": chain_a_to_b,
            "chain_b_to_a": chain_b_to_a,
        }

    def run_integrity_check(self) -> Dict[str, Any]:
        with self.connection_scope() as conn:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            active_res = str(row[0]) if row else "unknown"
        shards = self.get_shards() if not self.is_shard else []
        shard_results: List[Dict[str, Any]] = []
        for s in shards:
            path = s.get("resolved_path", "")
            ok = False
            msg = "Missing shard file"
            if path and os.path.isfile(path):
                try:
                    sub = DatabaseManager(db_path=path, is_shard=True)
                    with sub.connection_scope() as sc:
                        sr = sc.execute("PRAGMA integrity_check;").fetchone()
                        msg = str(sr[0]) if sr else "unknown"
                        ok = (msg.lower() == "ok")
                except Exception as exc:
                    msg = str(exc)
            shard_results.append({"filename": s.get("chunk_filename", ""), "ok": ok, "status": msg})
        return {
            "active_ok": (active_res.lower() == "ok"),
            "active_status": active_res,
            "shards": shard_results,
            "all_ok": (active_res.lower() == "ok") and all(sr["ok"] for sr in shard_results),
        }
