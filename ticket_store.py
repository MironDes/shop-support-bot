import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from telegram import User


class TicketStore:
    def __init__(self, path: Path, legacy_path: Path):
        self.path = path
        with self._connect(write=True) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'tickets'").fetchone():
                return
            db.execute("""
                CREATE TABLE tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    user_first_name TEXT NOT NULL,
                    user_last_name TEXT,
                    username TEXT,
                    status TEXT NOT NULL DEFAULT 'open',
                    assigned_manager_id INTEGER,
                    last_client_message TEXT NOT NULL DEFAULT '',
                    last_manager_message TEXT NOT NULL DEFAULT ''
                )
            """)
            if legacy_path.exists():
                self._import_json(db, legacy_path)

    @contextmanager
    def _connect(self, *, write: bool = False):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _import_json(db: sqlite3.Connection, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        db.executemany("""
            INSERT INTO tickets (
                id, user_id, user_first_name, user_last_name, username, status,
                assigned_manager_id, last_client_message, last_manager_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            (
                ticket["id"], ticket["user_id"], ticket["user_first_name"],
                ticket.get("user_last_name"), ticket.get("username"),
                ticket.get("status", "open"), ticket.get("assigned_manager_id"),
                ticket.get("last_client_message", ""), ticket.get("last_manager_message", ""),
            )
            for ticket in data["tickets"]
        ))
        sequence = data.get("next_id", 1) - 1
        db.execute(
            "INSERT INTO sqlite_sequence (name, seq) "
            "SELECT 'tickets', ? WHERE NOT EXISTS "
            "(SELECT 1 FROM sqlite_sequence WHERE name = 'tickets')",
            (sequence,),
        )
        db.execute("UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'tickets'", (sequence,))

    def get_or_create(self, user: User) -> sqlite3.Row:
        with self._connect(write=True) as db:
            ticket = db.execute(
                "SELECT * FROM tickets WHERE user_id = ? AND status != 'closed' ORDER BY id",
                (user.id,),
            ).fetchone()
            if ticket:
                return ticket
            cursor = db.execute(
                "INSERT INTO tickets (user_id, user_first_name, user_last_name, username) "
                "VALUES (?, ?, ?, ?)",
                (user.id, user.first_name, user.last_name, user.username),
            )
            return db.execute("SELECT * FROM tickets WHERE id = ?", (cursor.lastrowid,)).fetchone()

    def record_client_message(self, user_id: int, text: str) -> sqlite3.Row | None:
        with self._connect(write=True) as db:
            ticket = db.execute(
                "SELECT * FROM tickets WHERE user_id = ? AND status != 'closed' ORDER BY id",
                (user_id,),
            ).fetchone()
            if ticket:
                db.execute("UPDATE tickets SET last_client_message = ? WHERE id = ?", (text, ticket["id"]))
            return ticket

    def list_active(self) -> list[sqlite3.Row]:
        with self._connect() as db:
            return db.execute("SELECT * FROM tickets WHERE status != 'closed' ORDER BY id").fetchall()

    def assign(self, ticket_id: int, manager_id: int) -> sqlite3.Row | None:
        with self._connect(write=True) as db:
            cursor = db.execute(
                "UPDATE tickets SET status = 'assigned', assigned_manager_id = ? "
                "WHERE id = ? AND status != 'closed' "
                "AND (assigned_manager_id IS NULL OR assigned_manager_id = ?)",
                (manager_id, ticket_id, manager_id),
            )
            if cursor.rowcount:
                return db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
            return None

    def assigned_ticket(self, ticket_id: int, manager_id: int) -> sqlite3.Row | None:
        with self._connect() as db:
            return db.execute(
                "SELECT * FROM tickets WHERE id = ? AND status = 'assigned' AND assigned_manager_id = ?",
                (ticket_id, manager_id),
            ).fetchone()

    def finish(self, ticket_id: int, manager_id: int, *, close: bool) -> sqlite3.Row | None:
        with self._connect(write=True) as db:
            ticket = db.execute(
                "SELECT * FROM tickets WHERE id = ? AND status = 'assigned' AND assigned_manager_id = ?",
                (ticket_id, manager_id),
            ).fetchone()
            if ticket:
                db.execute(
                    "UPDATE tickets SET status = ?, assigned_manager_id = ? WHERE id = ?",
                    ("closed" if close else "open", manager_id if close else None, ticket_id),
                )
            return ticket

    def record_manager_message(self, ticket_id: int, manager_id: int, text: str) -> None:
        with self._connect(write=True) as db:
            db.execute(
                "UPDATE tickets SET last_manager_message = ? "
                "WHERE id = ? AND status = 'assigned' AND assigned_manager_id = ?",
                (text, ticket_id, manager_id),
            )
