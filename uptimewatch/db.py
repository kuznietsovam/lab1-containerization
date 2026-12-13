"""SQL storage. The same code serves SQLite (local run / single container with a volume) and MariaDB (docker compose)."""
import os
import sqlite3
import time
from contextlib import contextmanager

import pymysql
import pymysql.cursors

SQLITE_DDL = [
    """CREATE TABLE IF NOT EXISTS targets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, url TEXT NOT NULL,
        interval_sec INTEGER NOT NULL DEFAULT 10, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS checks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
        ts INTEGER NOT NULL, ok INTEGER NOT NULL, status_code INTEGER NOT NULL DEFAULT 0,
        latency_ms INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_checks_target_ts ON checks(target_id, ts)",
]
MYSQL_DDL = [
    """CREATE TABLE IF NOT EXISTS targets (
        id BIGINT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE, url VARCHAR(500) NOT NULL,
        interval_sec INT NOT NULL DEFAULT 10, created_at BIGINT NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS checks (
        id BIGINT AUTO_INCREMENT PRIMARY KEY, target_id BIGINT NOT NULL, ts BIGINT NOT NULL, ok TINYINT NOT NULL,
        status_code INT NOT NULL DEFAULT 0, latency_ms BIGINT NOT NULL DEFAULT 0, error VARCHAR(500) NOT NULL DEFAULT '',
        INDEX idx_checks_target_ts (target_id, ts),
        CONSTRAINT fk_checks_target FOREIGN KEY (target_id) REFERENCES targets(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]


class NotFound(Exception):
    pass


class Duplicate(Exception):
    pass


class Store:
    def __init__(self, cfg, wait_seconds: int = 60):
        self.driver = cfg.db_driver
        self.cfg = cfg
        if self.driver == "sqlite":
            folder = os.path.dirname(cfg.sqlite_path)
            if folder:
                os.makedirs(folder, exist_ok=True)
        deadline = time.time() + wait_seconds  # the DB container may still be starting
        while True:
            try:
                self._migrate()
                return
            except Exception:
                if time.time() > deadline:
                    raise
                time.sleep(2)

    # -- connections: one short-lived connection per operation (simple and safe with threads)
    @contextmanager
    def _conn(self):
        if self.driver == "sqlite":
            con = sqlite3.connect(self.cfg.sqlite_path, timeout=5)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys = ON")
            con.execute("PRAGMA journal_mode = WAL")
        else:
            con = pymysql.connect(host=self.cfg.db_host, port=self.cfg.db_port, user=self.cfg.db_user,
                                  password=self.cfg.db_password, database=self.cfg.db_name, charset="utf8mb4",
                                  cursorclass=pymysql.cursors.DictCursor, connect_timeout=5, autocommit=False)
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _q(self, con, sql, args=()):
        cur = con.cursor()
        cur.execute(sql if self.driver == "sqlite" else sql.replace("?", "%s"), args)
        return cur

    def _migrate(self):
        with self._conn() as con:
            for ddl in (SQLITE_DDL if self.driver == "sqlite" else MYSQL_DDL):
                self._q(con, ddl)

    def ping(self):
        with self._conn() as con:
            self._q(con, "SELECT 1").fetchone()

    # -- targets
    def create_target(self, name, url, interval_sec):
        now = int(time.time())
        try:
            with self._conn() as con:
                cur = self._q(con, "INSERT INTO targets (name, url, interval_sec, created_at) VALUES (?, ?, ?, ?)",
                              (name, url, interval_sec, now))
                new_id = cur.lastrowid
        except (sqlite3.IntegrityError, pymysql.err.IntegrityError) as exc:
            raise Duplicate(str(exc)) from exc
        return {"id": new_id, "name": name, "url": url, "interval_sec": interval_sec, "created_at": now}

    def list_targets(self):
        with self._conn() as con:
            return [dict(r) for r in self._q(con, "SELECT id, name, url, interval_sec, created_at FROM targets ORDER BY id").fetchall()]

    def get_target(self, target_id):
        with self._conn() as con:
            row = self._q(con, "SELECT id, name, url, interval_sec, created_at FROM targets WHERE id = ?", (target_id,)).fetchone()
        if row is None:
            raise NotFound()
        return dict(row)

    def delete_target(self, target_id):
        with self._conn() as con:
            if self._q(con, "DELETE FROM targets WHERE id = ?", (target_id,)).rowcount == 0:
                raise NotFound()

    # -- checks
    def add_check(self, target_id, ts, ok, status_code, latency_ms, error=""):
        with self._conn() as con:
            self._q(con, "INSERT INTO checks (target_id, ts, ok, status_code, latency_ms, error) VALUES (?, ?, ?, ?, ?, ?)",
                    (target_id, ts, 1 if ok else 0, status_code, latency_ms, (error or "")[:500]))

    def last_checks(self, target_id, limit=20):
        with self._conn() as con:
            rows = self._q(con, "SELECT id, target_id, ts, ok, status_code, latency_ms, error FROM checks "
                                "WHERE target_id = ? ORDER BY ts DESC, id DESC LIMIT ?", (target_id, int(limit))).fetchall()
        return [{**dict(r), "ok": bool(r["ok"])} for r in rows]

    def summaries(self, window=20):
        out = []
        for t in self.list_targets():
            cs = self.last_checks(t["id"], window)
            row = {**t, "last_ok": None, "last_status": 0, "last_latency_ms": 0, "last_ts": 0, "checks": len(cs), "uptime_pct": 0.0}
            if cs:
                row.update(last_ok=cs[0]["ok"], last_status=cs[0]["status_code"], last_latency_ms=cs[0]["latency_ms"], last_ts=cs[0]["ts"],
                           uptime_pct=sum(1 for c in cs if c["ok"]) * 100.0 / len(cs))
            out.append(row)
        return out
