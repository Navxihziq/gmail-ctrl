"""SQLite persistence — tracks processed emails so re-runs skip already-done work."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

_DB_PATH = "gmail_ctrl.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_emails (
    id              TEXT PRIMARY KEY,
    subject         TEXT,
    sender          TEXT,
    date            TEXT,
    gmail_url       TEXT,
    category        TEXT,
    summary         TEXT,
    action          TEXT,
    priority        INTEGER,
    should_archive  INTEGER,
    archive_reason  TEXT,
    processed_at    TEXT DEFAULT (datetime('now'))
);
"""


@contextmanager
def _conn():
    con = sqlite3.connect(_DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db() -> None:
    """Create tables if they don't exist."""
    with _conn() as con:
        con.executescript(_SCHEMA)
        # Migrate old #inbox/ URLs to #all/ so links work after archiving
        con.execute(
            "UPDATE processed_emails SET gmail_url = REPLACE(gmail_url, '#inbox/', '#all/') "
            "WHERE gmail_url LIKE '%#inbox/%'"
        )


def already_processed(message_ids: list[str]) -> set[str]:
    """Return the subset of message_ids that are already in the DB."""
    if not message_ids:
        return set()
    placeholders = ",".join("?" * len(message_ids))
    with _conn() as con:
        rows = con.execute(
            f"SELECT id FROM processed_emails WHERE id IN ({placeholders})",
            message_ids,
        ).fetchall()
    return {row["id"] for row in rows}


def save_results(emails) -> None:
    """Upsert a list of ProcessedEmail into the DB."""
    if not emails:
        return
    rows = [
        (
            e.id, e.subject, e.sender, e.date, e.gmail_url,
            e.category, e.summary, e.action, e.priority,
            int(e.should_archive), e.archive_reason,
        )
        for e in emails
    ]
    with _conn() as con:
        con.executemany(
            """INSERT OR REPLACE INTO processed_emails
               (id, subject, sender, date, gmail_url, category, summary,
                action, priority, should_archive, archive_reason)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            rows,
        )


def migrate_account_email(account_email: str) -> None:
    """Update any u/0/ or u/1/ URLs in the DB to use the authenticated email address."""
    with _conn() as con:
        con.execute(
            "UPDATE processed_emails SET gmail_url = "
            "REPLACE(REPLACE(gmail_url, '/u/0/', '/u/' || ? || '/'), '/u/1/', '/u/' || ? || '/')"
            " WHERE gmail_url NOT LIKE '%/u/' || ? || '/%'",
            (account_email, account_email, account_email),
        )


def load_all_processed() -> list:
    """Load all processed emails from the DB as ProcessedEmail objects."""
    from .summarize import ProcessedEmail
    with _conn() as con:
        rows = con.execute(
            "SELECT id, subject, sender, date, gmail_url, category, summary, "
            "action, priority, should_archive, archive_reason FROM processed_emails "
            "ORDER BY processed_at DESC"
        ).fetchall()
    return [
        ProcessedEmail(
            id=r["id"], subject=r["subject"], sender=r["sender"], date=r["date"],
            gmail_url=r["gmail_url"], category=r["category"], summary=r["summary"],
            action=r["action"], priority=r["priority"],
            should_archive=bool(r["should_archive"]), archive_reason=r["archive_reason"],
        )
        for r in rows
    ]


def count_processed() -> int:
    with _conn() as con:
        return con.execute("SELECT COUNT(*) FROM processed_emails").fetchone()[0]
