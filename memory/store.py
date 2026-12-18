from __future__ import annotations

import re
import shutil
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from config.settings import MEMORY_BACKUP_DIR, MEMORY_DB_PATH


class MemoryError(RuntimeError):
    pass


@dataclass(frozen=True)
class MemoryRecord:
    id: int
    role: str
    content: str
    session_id: str
    created_at: str


@dataclass(frozen=True)
class Preference:
    key: str
    value: str
    approved_by: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class Project:
    name: str
    details: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class AppUsage:
    app: str
    count: int
    last_used_at: str


SENSITIVE_PATTERNS = [
    re.compile(r"(?i)\b(password|passwd|pwd)\b\s*[:=]?\s*\S+"),
    re.compile(r"(?i)\b(api[_ -]?key|secret|token|access[_ -]?token|refresh[_ -]?token)\b\s*[:=]?\s*\S+"),
    re.compile(r"(?i)\b(credit[_ -]?card|cvv|iban|account[_ -]?number)\b\s*[:=]?\s*\S+"),
    re.compile(r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+"),
]


class MemoryDatabase:
    def __init__(self, db_path: str | Path = MEMORY_DB_PATH, backup_dir: str | Path = MEMORY_BACKUP_DIR) -> None:
        self.db_path = Path(db_path)
        self.backup_dir = Path(backup_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self) -> None:
        with self._db() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversation (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('system','user','assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conversation_session ON conversation(session_id, id);

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    approved_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    name TEXT PRIMARY KEY,
                    details TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_usage (
                    app TEXT PRIMARY KEY,
                    count INTEGER NOT NULL DEFAULT 0,
                    last_used_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def sanitize_text(text: str) -> str:
        value = (text or "").strip()
        for pattern in SENSITIVE_PATTERNS:
            value = pattern.sub("[redacted-sensitive-information]", value)
        return value

    def add_message(self, role: str, content: str, session_id: str = "default") -> MemoryRecord:
        if role not in {"system", "user", "assistant"}:
            raise MemoryError(f"Invalid message role: {role}")
        clean = self.sanitize_text(content)
        if not clean:
            raise MemoryError("Cannot store empty message.")
        now = self._now()
        with self._db() as conn:
            cursor = conn.execute(
                "INSERT INTO conversation(session_id, role, content, created_at) VALUES (?,?,?,?)",
                (session_id, role, clean, now),
            )
            record_id = int(cursor.lastrowid)
        return MemoryRecord(id=record_id, role=role, content=clean, session_id=session_id, created_at=now)

    def get_recent_messages(self, limit: int = 20, session_id: Optional[str] = None) -> list[MemoryRecord]:
        if limit <= 0:
            return []
        with self._db() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT * FROM conversation WHERE session_id=? ORDER BY id DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM conversation ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_memory_record(r) for r in reversed(rows)]

    @staticmethod
    def _row_to_memory_record(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            id=int(row["id"]),
            role=str(row["role"]),
            content=str(row["content"]),
            session_id=str(row["session_id"]),
            created_at=str(row["created_at"]),
        )

    def search_messages(self, query: str, limit: int = 10) -> list[MemoryRecord]:
        term = (query or "").strip()
        if not term or limit <= 0:
            return []
        like = f"%{term}%"
        with self._db() as conn:
            rows = conn.execute(
                "SELECT * FROM conversation WHERE content LIKE ? ORDER BY id DESC LIMIT ?",
                (like, limit),
            ).fetchall()
        return [self._row_to_memory_record(r) for r in reversed(rows)]

    def get_relevant_context(self, query: str, limit: int = 5) -> str:
        term = (query or "").strip()
        if not term:
            return ""
        words = [w for w in re.findall(r"[A-Za-z0-9_]+", term.lower()) if len(w) >= 3]
        if not words:
            return ""
        snippets: list[str] = []
        seen: set[int] = set()
        with self._db() as conn:
            for word in words[:5]:
                rows = conn.execute(
                    "SELECT * FROM conversation WHERE LOWER(content) LIKE ? ORDER BY id DESC LIMIT ?",
                    (f"%{word}%", limit),
                ).fetchall()
                for row in rows:
                    rid = int(row["id"])
                    if rid in seen:
                        continue
                    seen.add(rid)
                    record = self._row_to_memory_record(row)
                    snippets.append(f"- {record.role}: {record.content}")
                    if len(snippets) >= limit:
                        break
                if len(snippets) >= limit:
                    break
        return "\n".join(snippets)

    def set_preference(self, key: str, value: str, approved_by: str = "ui") -> Preference:
        clean_key = self.sanitize_text(key).lower()
        clean_value = self.sanitize_text(value)
        if not clean_key or not clean_value:
            raise MemoryError("Preference key and value are required.")
        if approved_by != "ui":
            raise MemoryError("User preferences require explicit UI approval.")
        now = self._now()
        with self._db() as conn:
            conn.execute(
                """
                INSERT INTO preferences(key, value, approved_by, created_at, updated_at)
                VALUES (?,?,?,?,?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, approved_by=excluded.approved_by, updated_at=excluded.updated_at
                """,
                (clean_key, clean_value, approved_by, now, now),
            )
        return self.get_preference(clean_key)  # type: ignore[return-value]

    def get_preference(self, key: str) -> Optional[Preference]:
        with self._db() as conn:
            row = conn.execute("SELECT * FROM preferences WHERE key=?", (self.sanitize_text(key).lower(),)).fetchone()
        if row is None:
            return None
        return Preference(
            key=str(row["key"]),
            value=str(row["value"]),
            approved_by=str(row["approved_by"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def list_preferences(self) -> list[Preference]:
        with self._db() as conn:
            rows = conn.execute("SELECT * FROM preferences ORDER BY updated_at DESC").fetchall()
        return [Preference(str(r["key"]), str(r["value"]), str(r["approved_by"]), str(r["created_at"]), str(r["updated_at"])) for r in rows]

    def add_project(self, name: str, details: str = "") -> Project:
        clean_name = self.sanitize_text(name)
        clean_details = self.sanitize_text(details)
        if not clean_name:
            raise MemoryError("Project name is required.")
        now = self._now()
        with self._db() as conn:
            conn.execute(
                """
                INSERT INTO projects(name, details, created_at, updated_at)
                VALUES (?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET details=excluded.details, updated_at=excluded.updated_at
                """,
                (clean_name, clean_details, now, now),
            )
        return self.get_project(clean_name)  # type: ignore[return-value]

    def get_project(self, name: str) -> Optional[Project]:
        with self._db() as conn:
            row = conn.execute("SELECT * FROM projects WHERE name=?", (self.sanitize_text(name),)).fetchone()
        if row is None:
            return None
        return Project(str(row["name"]), str(row["details"]), str(row["created_at"]), str(row["updated_at"]))

    def list_projects(self) -> list[Project]:
        with self._db() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        return [Project(str(r["name"]), str(r["details"]), str(r["created_at"]), str(r["updated_at"])) for r in rows]

    def record_app_usage(self, app: str) -> AppUsage:
        clean_app = self.sanitize_text(app).lower()
        if not clean_app:
            raise MemoryError("App name is required.")
        now = self._now()
        with self._db() as conn:
            conn.execute(
                """
                INSERT INTO app_usage(app, count, last_used_at)
                VALUES (?,1,?)
                ON CONFLICT(app) DO UPDATE SET count=count+1, last_used_at=excluded.last_used_at
                """,
                (clean_app, now),
            )
            row = conn.execute("SELECT * FROM app_usage WHERE app=?", (clean_app,)).fetchone()
        return AppUsage(str(row["app"]), int(row["count"]), str(row["last_used_at"]))

    def list_frequent_apps(self, limit: int = 10) -> list[AppUsage]:
        if limit <= 0:
            return []
        with self._db() as conn:
            rows = conn.execute("SELECT * FROM app_usage ORDER BY count DESC, last_used_at DESC LIMIT ?", (limit,)).fetchall()
        return [AppUsage(str(r["app"]), int(r["count"]), str(r["last_used_at"])) for r in rows]

    def list_memories(self) -> dict[str, Any]:
        return {
            "preferences": [p.__dict__ for p in self.list_preferences()],
            "projects": [p.__dict__ for p in self.list_projects()],
            "apps": [a.__dict__ for a in self.list_frequent_apps()],
            "conversation_count": len(self.get_recent_messages(limit=100000)),
        }

    def delete_preference(self, key: str) -> bool:
        with self._db() as conn:
            cursor = conn.execute("DELETE FROM preferences WHERE key=?", (self.sanitize_text(key).lower(),))
        return cursor.rowcount > 0

    def delete_project(self, name: str) -> bool:
        with self._db() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE name=?", (self.sanitize_text(name),))
        return cursor.rowcount > 0

    def delete_app_usage(self, app: str) -> bool:
        with self._db() as conn:
            cursor = conn.execute("DELETE FROM app_usage WHERE app=?", (self.sanitize_text(app).lower(),))
        return cursor.rowcount > 0

    def delete_conversation(self, session_id: Optional[str] = None) -> int:
        with self._db() as conn:
            if session_id:
                cursor = conn.execute("DELETE FROM conversation WHERE session_id=?", (session_id,))
            else:
                cursor = conn.execute("DELETE FROM conversation")
        return int(cursor.rowcount)

    def delete_memory(self, category: str, key: str) -> bool:
        category = (category or "").strip().lower()
        if category in {"preference", "preferences"}:
            return self.delete_preference(key)
        if category in {"project", "projects"}:
            return self.delete_project(key)
        if category in {"app", "apps", "application", "applications"}:
            return self.delete_app_usage(key)
        if category in {"conversation", "conversations", "chat"}:
            return self.delete_conversation(key or None) > 0
        raise MemoryError(f"Unknown memory category: {category}")

    def backup(self, backup_name: Optional[str] = None) -> Path:
        if not self.db_path.exists():
            raise MemoryError("Database file does not exist; nothing to back up.")
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = backup_name or f"jarvis_memory_{stamp}.sqlite3"
        if not name.endswith(".sqlite3"):
            name += ".sqlite3"
        target = self.backup_dir / Path(name).name
        shutil.copy2(self.db_path, target)
        return target

    def list_backups(self) -> list[Path]:
        if not self.backup_dir.exists():
            return []
        return sorted(self.backup_dir.glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True)

    def restore_backup(self, backup_path: str | Path) -> None:
        source = Path(backup_path)
        if not source.exists() or not source.is_file():
            raise MemoryError("Backup file not found.")
        with self._db() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        shutil.copy2(source, self.db_path)
        self._initialize()
