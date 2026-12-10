import json
import sqlite3
import time
from contextlib import contextmanager


class Database:
    def __init__(self, path):
        self.path = str(path)
        self.on_write = None
        with self.connect() as conn:
            conn.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, content_key TEXT,
                    status TEXT NOT NULL DEFAULT 'queued', payload TEXT NOT NULL DEFAULT '{}',
                    video_url TEXT, container_id TEXT, media_id TEXT, error TEXT,
                    created REAL NOT NULL, updated REAL NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS unique_content ON jobs(content_key)
                    WHERE content_key IS NOT NULL;
                CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS news (
                    key TEXT PRIMARY KEY, payload TEXT NOT NULL, created REAL NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0
                );
            """)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(jobs)")}
            if "attempts" not in columns:
                conn.execute("ALTER TABLE jobs ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
            if "retry_after" not in columns:
                conn.execute("ALTER TABLE jobs ADD COLUMN retry_after REAL NOT NULL DEFAULT 0")

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            changed = conn.total_changes > 0
            conn.close()
        if changed and self.on_write:
            self.on_write()

    def enqueue(self, job_id: str, kind: str, payload=None) -> bool:
        if kind not in ("tech", "quran"):
            raise ValueError("Invalid content type")
        with self.connect() as conn:
            return bool(conn.execute(
                "INSERT OR IGNORE INTO jobs(id,kind,payload,created,updated) VALUES(?,?,?,?,?)",
                (job_id, kind, json.dumps(payload or {}, ensure_ascii=False), time.time(), time.time()),
            ).rowcount)

    def update(self, job_id: str, **fields):
        if not fields or set(fields) - {
            "status", "payload", "content_key", "video_url", "container_id", "media_id", "error",
            "attempts", "retry_after"
        }:
            raise ValueError("Invalid job fields")
        fields["updated"] = time.time()
        with self.connect() as conn:
            conn.execute(f"UPDATE jobs SET {','.join(k+'=?' for k in fields)} WHERE id=?",
                         (*fields.values(), job_id))

    def get(self, job_id):
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            return dict(row) if row else None

    def claim(self):
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM jobs WHERE status='queued' OR "
                "(status='failed' AND attempts<3 AND retry_after<=?) ORDER BY created LIMIT 1",
                (time.time(),),
            ).fetchone()
            if row:
                conn.execute("UPDATE jobs SET status='generating', attempts=attempts+1, updated=? WHERE id=?",
                             (time.time(), row["id"]))
                return dict(row)

    def recover(self):
        with self.connect() as conn:
            conn.execute("UPDATE jobs SET status=CASE WHEN container_id IS NOT NULL THEN 'queued' "
                         "WHEN status='generating' THEN 'queued' ELSE 'review' END "
                         "WHERE status IN ('generating','uploading','publishing')")

    def setting(self, key, default=None):
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        with self.connect() as conn:
            conn.execute("INSERT INTO kv VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, json.dumps(value, ensure_ascii=False)))

    def recent(self):
        with self.connect() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT id,kind,status,media_id FROM jobs ORDER BY created DESC LIMIT 8")]
