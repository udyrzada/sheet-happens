from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


class History:
    """Diário local antes da escrita, para desfazer inclusive após reiniciar o programa."""

    def __init__(self, path: Path, limit: int = 50):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.limit = path, limit
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS changes (
                id INTEGER PRIMARY KEY, spreadsheet TEXT NOT NULL, sheet INTEGER NOT NULL,
                status TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL)""")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def start(self, spreadsheet: str, sheet: int, payload: dict) -> int:
        with self.connect() as db:
            cur = db.execute("INSERT INTO changes(spreadsheet,sheet,status,payload,created) VALUES(?,?,?,?,?)",
                             (spreadsheet, sheet, "pending", json.dumps(payload, ensure_ascii=False),
                              datetime.now(UTC).isoformat()))
            return cur.lastrowid

    def status(self, entry_id: int, status: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE changes SET status=? WHERE id=?", (status, entry_id))
            # Nunca apaga registros de recuperação pendentes.
            db.execute("DELETE FROM changes WHERE id IN (SELECT id FROM changes "
                       "WHERE status IN ('applied','undone') ORDER BY id DESC LIMIT -1 OFFSET ?)", (self.limit,))

    def latest(self, spreadsheet: str, sheet: int) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT id,status,payload FROM changes WHERE spreadsheet=? AND sheet=? "
                             "AND status IN ('pending','applied','uncertain','undo_pending') "
                             "ORDER BY id DESC LIMIT 1", (spreadsheet, sheet)).fetchone()
        if row:
            return {"id": row[0], "status": row[1], "payload": json.loads(row[2])}
        return None
