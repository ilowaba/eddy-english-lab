"""Storage layer for Eddy's English Lab.

Backends
--------
* **PostgreSQL** — used automatically when ``DATABASE_URL`` starts with
  ``postgres://`` or ``postgresql://`` (for example Render Postgres / Neon).
  Everything (curriculum, progress, test results, PIN) is shared by every
  device that opens the app.
* **SQLite** — the local / test fallback at ``Database(path)`` /
  ``DATABASE_PATH`` when ``DATABASE_URL`` is not set.

Tables
------
days          one row per learning day (Day 1 … Day 5, plus dad-created days)
words         core vocabulary words per day
sentences     sentences with chunks / word blocks / structure hint
step_results  one row per completed learning step attempt (words / order / chunks)
tests         dad's 1:1 test sessions
test_items    question snapshots of a test session, with pass / retry grading
settings      key/value settings (seeded flag, dad PIN hash, kid name)
dad_sessions  active dad dashboard session tokens (stored hashed)

All timestamps are stored as UTC ISO-8601 strings ("YYYY-MM-DDTHH:MM:SSZ").
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from security import hash_pin

try:  # psycopg is only needed when DATABASE_URL points at PostgreSQL.
    import psycopg
    from psycopg.rows import dict_row as _pg_dict_row
except ImportError:  # pragma: no cover - SQLite-only installs keep working
    psycopg = None
    _pg_dict_row = None

DEFAULT_JOURNAL_MODE = "DELETE"
_VALID_JOURNAL_MODES = ("DELETE", "TRUNCATE", "PERSIST", "MEMORY", "WAL", "OFF")

STEP_NAMES = ("words", "order", "chunks")


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(dt: datetime) -> str:
    """Format an aware datetime as UTC ISO-8601 with a trailing Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Database URL helpers
# ---------------------------------------------------------------------------

def is_postgres_url(url) -> bool:
    """True when ``url`` is a PostgreSQL connection URL."""
    if not url:
        return False
    return str(url).strip().lower().startswith(("postgres://", "postgresql://"))


def normalize_database_url(url: str) -> str:
    """Return a libpq-compatible URL: ``postgres://`` → ``postgresql://``."""
    url = (url or "").strip()
    if url.lower().startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def journal_mode() -> str:
    """SQLite journal mode applied when the database is initialised.

    Defaults to ``DELETE`` so SQLite does not create mmap-backed ``-shm`` /
    ``-wal`` files, which fail with ``disk I/O error`` on container overlay
    filesystems such as Render's.
    """
    name = (os.environ.get("SQLITE_JOURNAL_MODE") or DEFAULT_JOURNAL_MODE).strip().upper()
    if name not in _VALID_JOURNAL_MODES:
        return DEFAULT_JOURNAL_MODE
    return name


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS days (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day_number  INTEGER NOT NULL UNIQUE,
    title       TEXT    NOT NULL,
    subtitle    TEXT    NOT NULL DEFAULT '',
    emoji       TEXT    NOT NULL DEFAULT '📘',
    description TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS words (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day_id      INTEGER NOT NULL REFERENCES days(id) ON DELETE CASCADE,
    en          TEXT    NOT NULL,
    ko          TEXT    NOT NULL,
    example     TEXT    NOT NULL DEFAULT '',
    example_ko  TEXT    NOT NULL DEFAULT '',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_words_day ON words(day_id, sort_order, id);

CREATE TABLE IF NOT EXISTS sentences (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    day_id         INTEGER NOT NULL REFERENCES days(id) ON DELETE CASCADE,
    sentence       TEXT    NOT NULL,
    korean         TEXT    NOT NULL,
    structure_hint TEXT    NOT NULL DEFAULT '',
    grammar_point  TEXT    NOT NULL DEFAULT '',
    chunks         TEXT    NOT NULL DEFAULT '[]',
    word_blocks    TEXT    NOT NULL DEFAULT '[]',
    sort_order     INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sentences_day ON sentences(day_id, sort_order, id);

CREATE TABLE IF NOT EXISTS step_results (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day_id        INTEGER NOT NULL REFERENCES days(id) ON DELETE CASCADE,
    step          TEXT    NOT NULL CHECK (step IN ('words', 'order', 'chunks')),
    correct_count INTEGER NOT NULL,
    total_count   INTEGER NOT NULL,
    score         INTEGER NOT NULL,
    wrong_items   TEXT    NOT NULL DEFAULT '[]',
    details       TEXT    NOT NULL DEFAULT '{}',
    completed_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_step_results_day ON step_results(day_id, step, id);

CREATE TABLE IF NOT EXISTS tests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day_id       INTEGER REFERENCES days(id) ON DELETE SET NULL,
    scope_label  TEXT    NOT NULL,
    status       TEXT    NOT NULL DEFAULT 'in_progress'
                         CHECK (status IN ('in_progress', 'completed')),
    dad_note     TEXT    NOT NULL DEFAULT '',
    created_at   TEXT    NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tests_status ON tests(status, id);

CREATE TABLE IF NOT EXISTS test_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id    INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
    item_type  TEXT    NOT NULL CHECK (item_type IN ('word', 'sentence')),
    source_id  INTEGER,
    prompt     TEXT    NOT NULL,
    prompt_sub TEXT    NOT NULL DEFAULT '',
    answer     TEXT    NOT NULL,
    answer_sub TEXT    NOT NULL DEFAULT '',
    detail     TEXT    NOT NULL DEFAULT '{}',
    sort_order INTEGER NOT NULL DEFAULT 0,
    result     TEXT    CHECK (result IN ('pass', 'retry')),
    graded_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_test_items_test ON test_items(test_id, sort_order, id);

CREATE TABLE IF NOT EXISTS dad_sessions (
    token_hash TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dad_sessions_exp ON dad_sessions(expires_at);
"""

_POSTGRES_SCHEMA = (
    _SQLITE_SCHEMA
    .replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
)

# SQLSTATEs raised when two connections run "CREATE ... IF NOT EXISTS" at the
# same instant (duplicate_table / unique_violation on the catalog).
_PG_CONCURRENT_DDL_SQLSTATES = {"42P07", "23505"}


def _split_sql(script: str) -> list[str]:
    return [statement.strip() for statement in script.split(";") if statement.strip()]


@contextmanager
def _write_tx(conn: sqlite3.Connection):
    """Run a write transaction with a write lock taken up front."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def _loads(value, default):
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _dumps(value, default="[]") -> str:
    if value is None:
        return default
    return json.dumps(value, ensure_ascii=False)


def _word_dict(row) -> dict:
    d = dict(row)
    return d


def _sentence_dict(row) -> dict:
    d = dict(row)
    d["chunks"] = _loads(d.get("chunks"), [])
    d["word_blocks"] = _loads(d.get("word_blocks"), [])
    return d


def _result_dict(row) -> dict:
    d = dict(row)
    d["wrong_items"] = _loads(d.get("wrong_items"), [])
    d["details"] = _loads(d.get("details"), {})
    return d


def _item_dict(row) -> dict:
    d = dict(row)
    d["detail"] = _loads(d.get("detail"), {})
    return d


class Database:
    """Thin storage facade over PostgreSQL (psycopg 3) or SQLite.

    Backend selection: a PostgreSQL ``url`` (explicit, or the ``DATABASE_URL``
    environment variable) wins whenever it starts with ``postgres://`` or
    ``postgresql://``; otherwise SQLite is used at ``path`` (or
    ``DATABASE_PATH``).
    """

    def __init__(self, path: str | None = None, url: str | None = None):
        if url is None:
            url = os.environ.get("DATABASE_URL", "")
        url = (url or "").strip()

        if is_postgres_url(url):
            if psycopg is None:
                raise RuntimeError(
                    "DATABASE_URL points at PostgreSQL but psycopg is not installed. "
                    "Run: pip install 'psycopg[binary]>=3.2,<4'"
                )
            self.backend = "postgresql"
            self.url = normalize_database_url(url)
            self.path = None
            self._ph = "%s"
        else:
            self.backend = "sqlite"
            self.url = None
            self.path = path or (os.environ.get("DATABASE_PATH") or "").strip() or "eddy.db"
            self._ph = "?"

    @property
    def is_postgres(self) -> bool:
        return self.backend == "postgresql"

    # -- connections -------------------------------------------------------

    def connect(self):
        if self.is_postgres:
            return psycopg.connect(self.url, row_factory=_pg_dict_row, connect_timeout=10)
        conn = sqlite3.connect(self.path, timeout=20, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        return conn

    @contextmanager
    def reader(self):
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def writer(self):
        conn = self.connect()
        try:
            if self.is_postgres:
                with conn.transaction():
                    yield conn
            else:
                with _write_tx(conn):
                    yield conn
        finally:
            conn.close()

    def _insert(self, conn, sql: str, params: tuple) -> int:
        """Run an INSERT and return the new row id (both backends)."""
        if self.is_postgres and "returning" not in sql.lower():
            sql = sql + " RETURNING id"
        cur = conn.execute(sql, params)
        if self.is_postgres:
            row = cur.fetchone()
            return row["id"] if isinstance(row, dict) else row[0]
        return cur.lastrowid

    # -- schema / seed -----------------------------------------------------

    def init(self) -> None:
        if self.is_postgres:
            self._init_postgres()
        else:
            self._init_sqlite()

    def _init_sqlite(self) -> None:
        conn = self.connect()
        try:
            try:
                conn.execute(f"PRAGMA journal_mode = {journal_mode()}")
            except sqlite3.DatabaseError:
                pass
            conn.executescript(_SQLITE_SCHEMA)
        finally:
            conn.close()

    def _init_postgres(self) -> None:
        conn = self.connect()
        try:
            for statement in _split_sql(_POSTGRES_SCHEMA):
                try:
                    with conn.transaction():
                        conn.execute(statement)
                except Exception as exc:  # pragma: no cover - concurrency guard
                    if getattr(exc, "sqlstate", None) in _PG_CONCURRENT_DDL_SQLSTATES:
                        continue
                    raise
        finally:
            conn.close()

    def seed_if_needed(
        self,
        seed_days: list[dict],
        default_pin: str = "1234",
        kid_name: str = "Eddy",
    ) -> None:
        """Insert the default curriculum once, and make sure settings exist.

        A ``seeded`` flag in ``settings`` makes this idempotent: deleting every
        day later will not bring the seed back on the next restart.
        """
        now_iso = to_iso(utcnow())
        p = self._ph
        with self.writer() as conn:
            seeded_row = conn.execute(
                f"SELECT value FROM settings WHERE key = {p}", ("seeded",)
            ).fetchone()
            if seeded_row is None:
                count_row = conn.execute("SELECT COUNT(*) AS c FROM days").fetchone()
                if count_row["c"] == 0:
                    for day in seed_days:
                        day_id = self._insert(
                            conn,
                            "INSERT INTO days (day_number, title, subtitle, emoji, description, "
                            "created_at, updated_at) "
                            f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})",
                            (
                                int(day["day_number"]),
                                day["title"],
                                day.get("subtitle", ""),
                                day.get("emoji", "📘"),
                                day.get("description", ""),
                                now_iso,
                                now_iso,
                            ),
                        )
                        for i, word in enumerate(day.get("words", [])):
                            self._insert(
                                conn,
                                "INSERT INTO words (day_id, en, ko, example, example_ko, sort_order, "
                                f"created_at, updated_at) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})",
                                (
                                    day_id,
                                    word["en"],
                                    word["ko"],
                                    word.get("example", ""),
                                    word.get("example_ko", ""),
                                    i,
                                    now_iso,
                                    now_iso,
                                ),
                            )
                        for i, sentence in enumerate(day.get("sentences", [])):
                            self._insert(
                                conn,
                                "INSERT INTO sentences (day_id, sentence, korean, structure_hint, "
                                "grammar_point, chunks, word_blocks, sort_order, created_at, updated_at) "
                                f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})",
                                (
                                    day_id,
                                    sentence["sentence"],
                                    sentence["korean"],
                                    sentence.get("structure_hint", ""),
                                    sentence.get("grammar_point", ""),
                                    _dumps(sentence.get("chunks", [])),
                                    _dumps(sentence.get("word_blocks", [])),
                                    i,
                                    now_iso,
                                    now_iso,
                                ),
                            )
                conn.execute(
                    f"INSERT INTO settings (key, value, updated_at) VALUES ({p}, {p}, {p}) "
                    "ON CONFLICT(key) DO NOTHING",
                    ("seeded", "1", now_iso),
                )

            pin_row = conn.execute(
                f"SELECT value FROM settings WHERE key = {p}", ("dad_pin",)
            ).fetchone()
            if pin_row is None:
                conn.execute(
                    f"INSERT INTO settings (key, value, updated_at) VALUES ({p}, {p}, {p})",
                    ("dad_pin", hash_pin(default_pin), now_iso),
                )
            name_row = conn.execute(
                f"SELECT value FROM settings WHERE key = {p}", ("kid_name",)
            ).fetchone()
            if name_row is None:
                conn.execute(
                    f"INSERT INTO settings (key, value, updated_at) VALUES ({p}, {p}, {p})",
                    ("kid_name", kid_name, now_iso),
                )

    # -- settings ----------------------------------------------------------

    def get_setting(self, key: str) -> str | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT value FROM settings WHERE key = {p}", (key,)
            ).fetchone()
        return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        p = self._ph
        now_iso = to_iso(utcnow())
        with self.writer() as conn:
            conn.execute(
                f"INSERT INTO settings (key, value, updated_at) VALUES ({p}, {p}, {p}) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, value, now_iso),
            )

    # -- dad sessions ------------------------------------------------------

    def create_session(self, token_hash: str, expires_at: str) -> None:
        p = self._ph
        now_iso = to_iso(utcnow())
        with self.writer() as conn:
            conn.execute(f"DELETE FROM dad_sessions WHERE expires_at <= {p}", (now_iso,))
            conn.execute(
                f"INSERT INTO dad_sessions (token_hash, created_at, expires_at) VALUES ({p}, {p}, {p})",
                (token_hash, now_iso, expires_at),
            )

    def get_session(self, token_hash: str) -> dict | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT * FROM dad_sessions WHERE token_hash = {p}", (token_hash,)
            ).fetchone()
        return dict(row) if row else None

    def delete_session(self, token_hash: str) -> None:
        p = self._ph
        with self.writer() as conn:
            conn.execute(
                f"DELETE FROM dad_sessions WHERE token_hash = {p}", (token_hash,)
            )

    def delete_sessions_except(self, token_hash: str) -> None:
        p = self._ph
        with self.writer() as conn:
            conn.execute(
                f"DELETE FROM dad_sessions WHERE token_hash <> {p}", (token_hash,)
            )

    # -- days --------------------------------------------------------------

    def list_days(self) -> list[dict]:
        with self.reader() as conn:
            rows = conn.execute(
                "SELECT * FROM days ORDER BY day_number ASC, id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_day(self, day_id: int) -> dict | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT * FROM days WHERE id = {p}", (int(day_id),)
            ).fetchone()
        return dict(row) if row else None

    def create_day(
        self,
        *,
        title: str,
        subtitle: str = "",
        emoji: str = "📘",
        description: str = "",
        day_number: int | None = None,
    ) -> dict:
        p = self._ph
        now_iso = to_iso(utcnow())
        with self.writer() as conn:
            if day_number is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(day_number), 0) AS m FROM days"
                ).fetchone()
                day_number = int(row["m"]) + 1
            day_id = self._insert(
                conn,
                "INSERT INTO days (day_number, title, subtitle, emoji, description, created_at, updated_at) "
                f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})",
                (int(day_number), title, subtitle, emoji, description, now_iso, now_iso),
            )
        return self.get_day(day_id)

    def update_day(self, day_id: int, **fields) -> dict | None:
        allowed = ("title", "subtitle", "emoji", "description")
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get_day(day_id)
        p = self._ph
        now_iso = to_iso(utcnow())
        sets = ", ".join(f"{k} = {p}" for k in updates)
        params = list(updates.values()) + [now_iso, int(day_id)]
        with self.writer() as conn:
            cur = conn.execute(
                f"UPDATE days SET {sets}, updated_at = {p} WHERE id = {p}", tuple(params)
            )
            if cur.rowcount == 0:
                return None
        return self.get_day(day_id)

    def delete_day(self, day_id: int) -> bool:
        p = self._ph
        with self.writer() as conn:
            cur = conn.execute(f"DELETE FROM days WHERE id = {p}", (int(day_id),))
            return cur.rowcount == 1

    # -- words -------------------------------------------------------------

    def list_words(self, day_id: int | None = None) -> list[dict]:
        p = self._ph
        sql = "SELECT * FROM words"
        params: tuple = ()
        if day_id is not None:
            sql += f" WHERE day_id = {p}"
            params = (int(day_id),)
        sql += " ORDER BY day_id ASC, sort_order ASC, id ASC"
        with self.reader() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_word_dict(r) for r in rows]

    def get_word(self, word_id: int) -> dict | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT * FROM words WHERE id = {p}", (int(word_id),)
            ).fetchone()
        return _word_dict(row) if row else None

    def create_word(
        self,
        day_id: int,
        *,
        en: str,
        ko: str,
        example: str = "",
        example_ko: str = "",
    ) -> dict:
        p = self._ph
        now_iso = to_iso(utcnow())
        with self.writer() as conn:
            row = conn.execute(
                f"SELECT COALESCE(MAX(sort_order), -1) AS m FROM words WHERE day_id = {p}",
                (int(day_id),),
            ).fetchone()
            order = int(row["m"]) + 1
            word_id = self._insert(
                conn,
                "INSERT INTO words (day_id, en, ko, example, example_ko, sort_order, created_at, updated_at) "
                f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})",
                (int(day_id), en, ko, example, example_ko, order, now_iso, now_iso),
            )
        return self.get_word(word_id)

    def update_word(self, word_id: int, **fields) -> dict | None:
        allowed = ("en", "ko", "example", "example_ko")
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get_word(word_id)
        p = self._ph
        now_iso = to_iso(utcnow())
        sets = ", ".join(f"{k} = {p}" for k in updates)
        params = list(updates.values()) + [now_iso, int(word_id)]
        with self.writer() as conn:
            cur = conn.execute(
                f"UPDATE words SET {sets}, updated_at = {p} WHERE id = {p}", tuple(params)
            )
            if cur.rowcount == 0:
                return None
        return self.get_word(word_id)

    def delete_word(self, word_id: int) -> bool:
        p = self._ph
        with self.writer() as conn:
            cur = conn.execute(f"DELETE FROM words WHERE id = {p}", (int(word_id),))
            return cur.rowcount == 1

    # -- sentences ---------------------------------------------------------

    def list_sentences(self, day_id: int | None = None) -> list[dict]:
        p = self._ph
        sql = "SELECT * FROM sentences"
        params: tuple = ()
        if day_id is not None:
            sql += f" WHERE day_id = {p}"
            params = (int(day_id),)
        sql += " ORDER BY day_id ASC, sort_order ASC, id ASC"
        with self.reader() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_sentence_dict(r) for r in rows]

    def get_sentence(self, sentence_id: int) -> dict | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT * FROM sentences WHERE id = {p}", (int(sentence_id),)
            ).fetchone()
        return _sentence_dict(row) if row else None

    def create_sentence(
        self,
        day_id: int,
        *,
        sentence: str,
        korean: str,
        structure_hint: str = "",
        grammar_point: str = "",
        chunks: list | None = None,
        word_blocks: list | None = None,
    ) -> dict:
        p = self._ph
        now_iso = to_iso(utcnow())
        with self.writer() as conn:
            row = conn.execute(
                f"SELECT COALESCE(MAX(sort_order), -1) AS m FROM sentences WHERE day_id = {p}",
                (int(day_id),),
            ).fetchone()
            order = int(row["m"]) + 1
            sentence_id = self._insert(
                conn,
                "INSERT INTO sentences (day_id, sentence, korean, structure_hint, grammar_point, "
                "chunks, word_blocks, sort_order, created_at, updated_at) "
                f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})",
                (
                    int(day_id),
                    sentence,
                    korean,
                    structure_hint,
                    grammar_point,
                    _dumps(chunks or []),
                    _dumps(word_blocks or []),
                    order,
                    now_iso,
                    now_iso,
                ),
            )
        return self.get_sentence(sentence_id)

    def update_sentence(self, sentence_id: int, **fields) -> dict | None:
        allowed = (
            "sentence", "korean", "structure_hint", "grammar_point",
            "chunks", "word_blocks",
        )
        updates = {}
        for key, value in fields.items():
            if key not in allowed or value is None:
                continue
            if key in ("chunks", "word_blocks"):
                updates[key] = _dumps(value)
            else:
                updates[key] = value
        if not updates:
            return self.get_sentence(sentence_id)
        p = self._ph
        now_iso = to_iso(utcnow())
        sets = ", ".join(f"{k} = {p}" for k in updates)
        params = list(updates.values()) + [now_iso, int(sentence_id)]
        with self.writer() as conn:
            cur = conn.execute(
                f"UPDATE sentences SET {sets}, updated_at = {p} WHERE id = {p}", tuple(params)
            )
            if cur.rowcount == 0:
                return None
        return self.get_sentence(sentence_id)

    def delete_sentence(self, sentence_id: int) -> bool:
        p = self._ph
        with self.writer() as conn:
            cur = conn.execute(f"DELETE FROM sentences WHERE id = {p}", (int(sentence_id),))
            return cur.rowcount == 1

    # -- step results ------------------------------------------------------

    def add_step_result(
        self,
        day_id: int,
        step: str,
        *,
        correct_count: int,
        total_count: int,
        score: int,
        wrong_items: list,
        details: dict,
    ) -> dict:
        p = self._ph
        completed_at = to_iso(utcnow())
        with self.writer() as conn:
            result_id = self._insert(
                conn,
                "INSERT INTO step_results (day_id, step, correct_count, total_count, score, "
                "wrong_items, details, completed_at) "
                f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})",
                (
                    int(day_id),
                    step,
                    int(correct_count),
                    int(total_count),
                    int(score),
                    _dumps(wrong_items),
                    _dumps(details, "{}"),
                    completed_at,
                ),
            )
        return self.get_step_result(result_id)

    def get_step_result(self, result_id: int) -> dict | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT * FROM step_results WHERE id = {p}", (int(result_id),)
            ).fetchone()
        return _result_dict(row) if row else None

    def latest_results(self, day_id: int | None = None) -> dict[tuple[int, str], dict]:
        """Latest result per (day_id, step), each with its ``attempts`` count."""
        p = self._ph
        sql = (
            "SELECT r.* FROM step_results r "
            "JOIN (SELECT day_id, step, MAX(id) AS max_id FROM step_results "
            "      GROUP BY day_id, step) latest ON r.id = latest.max_id"
        )
        params: list = []
        if day_id is not None:
            sql += f" WHERE r.day_id = {p}"
            params.append(int(day_id))
        sql += " ORDER BY r.day_id ASC, r.step ASC"
        count_sql = (
            "SELECT day_id, step, COUNT(*) AS attempts FROM step_results"
        )
        count_params: list = []
        if day_id is not None:
            count_sql += f" WHERE day_id = {p}"
            count_params.append(int(day_id))
        count_sql += " GROUP BY day_id, step"

        with self.reader() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            count_rows = conn.execute(count_sql, tuple(count_params)).fetchall()

        attempts = {
            (int(r["day_id"]), r["step"]): int(r["attempts"]) for r in count_rows
        }
        out: dict[tuple[int, str], dict] = {}
        for row in rows:
            d = _result_dict(row)
            d["attempts"] = attempts.get((int(d["day_id"]), d["step"]), 1)
            out[(int(d["day_id"]), d["step"])] = d
        return out

    # -- tests -------------------------------------------------------------

    def create_test(
        self,
        *,
        day_id: int | None,
        scope_label: str,
        items: list[dict],
    ) -> dict:
        p = self._ph
        created_at = to_iso(utcnow())
        with self.writer() as conn:
            test_id = self._insert(
                conn,
                "INSERT INTO tests (day_id, scope_label, status, dad_note, created_at) "
                f"VALUES ({p}, {p}, 'in_progress', '', {p})",
                (day_id, scope_label, created_at),
            )
            for i, item in enumerate(items):
                self._insert(
                    conn,
                    "INSERT INTO test_items (test_id, item_type, source_id, prompt, prompt_sub, "
                    "answer, answer_sub, detail, sort_order) "
                    f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})",
                    (
                        test_id,
                        item["item_type"],
                        item.get("source_id"),
                        item["prompt"],
                        item.get("prompt_sub", ""),
                        item["answer"],
                        item.get("answer_sub", ""),
                        _dumps(item.get("detail", {}), "{}"),
                        i,
                    ),
                )
        return self.get_test(test_id)

    def _test_items(self, conn, test_id: int) -> list[dict]:
        p = self._ph
        rows = conn.execute(
            f"SELECT * FROM test_items WHERE test_id = {p} ORDER BY sort_order ASC, id ASC",
            (int(test_id),),
        ).fetchall()
        return [_item_dict(r) for r in rows]

    def get_test(self, test_id: int) -> dict | None:
        p = self._ph
        with self.reader() as conn:
            row = conn.execute(
                f"SELECT * FROM tests WHERE id = {p}", (int(test_id),)
            ).fetchone()
            if not row:
                return None
            items = self._test_items(conn, test_id)
        test = dict(row)
        test["items"] = items
        test["total_items"] = len(items)
        test["pass_count"] = sum(1 for i in items if i["result"] == "pass")
        test["retry_count"] = sum(1 for i in items if i["result"] == "retry")
        test["ungraded_count"] = sum(1 for i in items if i["result"] is None)
        return test

    def list_tests(self, limit: int = 50) -> list[dict]:
        p = self._ph
        sql = (
            "SELECT t.*, "
            " (SELECT COUNT(*) FROM test_items i WHERE i.test_id = t.id) AS total_items, "
            " (SELECT COUNT(*) FROM test_items i WHERE i.test_id = t.id AND i.result = 'pass') AS pass_count, "
            " (SELECT COUNT(*) FROM test_items i WHERE i.test_id = t.id AND i.result = 'retry') AS retry_count, "
            " (SELECT COUNT(*) FROM test_items i WHERE i.test_id = t.id AND i.result IS NULL) AS ungraded_count "
            f"FROM tests t ORDER BY t.id DESC LIMIT {p}"
        )
        with self.reader() as conn:
            rows = conn.execute(sql, (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def grade_test_item(self, test_id: int, item_id: int, result: str | None) -> bool:
        p = self._ph
        graded_at = to_iso(utcnow()) if result else None
        with self.writer() as conn:
            cur = conn.execute(
                f"UPDATE test_items SET result = {p}, graded_at = {p} "
                f"WHERE id = {p} AND test_id = {p}",
                (result, graded_at, int(item_id), int(test_id)),
            )
            return cur.rowcount == 1

    def update_test_note(self, test_id: int, dad_note: str) -> bool:
        p = self._ph
        with self.writer() as conn:
            cur = conn.execute(
                f"UPDATE tests SET dad_note = {p} WHERE id = {p}",
                (dad_note, int(test_id)),
            )
            return cur.rowcount == 1

    def finish_test(self, test_id: int, dad_note: str | None = None) -> dict | None:
        p = self._ph
        now_iso = to_iso(utcnow())
        with self.writer() as conn:
            if dad_note is not None:
                conn.execute(
                    f"UPDATE tests SET status = 'completed', completed_at = {p}, dad_note = {p} "
                    f"WHERE id = {p} AND status = 'in_progress'",
                    (now_iso, dad_note, int(test_id)),
                )
            else:
                conn.execute(
                    f"UPDATE tests SET status = 'completed', completed_at = {p} "
                    f"WHERE id = {p} AND status = 'in_progress'",
                    (now_iso, int(test_id)),
                )
        return self.get_test(test_id)

    def delete_test(self, test_id: int) -> bool:
        p = self._ph
        with self.writer() as conn:
            cur = conn.execute(f"DELETE FROM tests WHERE id = {p}", (int(test_id),))
            return cur.rowcount == 1


if __name__ == "__main__":  # tiny manual check: python db.py <db-path-or-postgres-url>
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "eddy.db"
    if is_postgres_url(target):
        d = Database(url=target)
        d.init()
        print("Initialised PostgreSQL database for Eddy's English Lab")
    else:
        d = Database(target)
        d.init()
        print(f"Initialised SQLite database at {target}")
