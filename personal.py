import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from functools import lru_cache

from storage import DATA

DATABASE = DATA / "dex.sqlite3"
UNITS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def database(path=None):
    connection = sqlite3.connect(path or DATABASE, timeout=4)
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS entries (
            kind TEXT, name TEXT, value TEXT NOT NULL, PRIMARY KEY(kind, name)
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, due REAL NOT NULL, message TEXT NOT NULL
        );
    """)
    return connection


def save(kind, name, value):
    with closing(database()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO entries VALUES (?, ?, ?)", (kind, name.casefold(), value)
        )


def entries(kind):
    with closing(database()) as db:
        return dict(
            db.execute("SELECT name, value FROM entries WHERE kind=? ORDER BY name", (kind,))
        )


@lru_cache(maxsize=1)
def next_due(path):
    with closing(database(path)) as db:
        return db.execute("SELECT min(due) FROM reminders").fetchone()[0]


def due_reminders():
    due = next_due(DATABASE)
    if due is None or due > time.time():
        return []
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute(
            "SELECT id, message FROM reminders WHERE due<=? ORDER BY due", (time.time(),)
        ).fetchall()
        db.executemany("DELETE FROM reminders WHERE id=?", [(row[0],) for row in rows])
    next_due.cache_clear()
    return [message for _, message in rows]


def add_reminder(due, message):
    with closing(database()) as db, db:
        row = db.execute("INSERT INTO reminders(due,message) VALUES (?,?)", (due, message))
    next_due.cache_clear()
    return f"Reminder {row.lastrowid} set for {datetime.fromtimestamp(due):%d %b, %I:%M:%S %p}."


def personal_command(text):
    text = text.strip().rstrip(".?!")
    cmd = text.casefold()
    clock = re.fullmatch(
        r"remind me (tomorrow )?at (\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)? to (.+)",
        text,
        re.IGNORECASE,
    )
    if clock:
        hour = int(clock[2])
        minute = int(clock[3] or 0)
        if minute > 59 or hour > 23 or (clock[4] and not 1 <= hour <= 12):
            return "Use a time like 8:30 PM or 20:30."
        if clock[4]:
            hour = hour % 12 + (12 if clock[4][0].lower() == "p" else 0)
        now = datetime.now()
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if clock[1] or due <= now:
            due += timedelta(days=1)
        return add_reminder(due.timestamp(), clock[5])
    match = re.fullmatch(
        r"(?:remind me in|set (?:a )?timer (?:for )?)\s*(\d+|a|an|one|two|three|five|ten) "
        r"(second|minute|hour|day)s?(?: to (.+))?",
        text,
        re.IGNORECASE,
    )
    if match:
        number = match[1].casefold()
        amounts = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10}
        count = int(number) if number.isdigit() else amounts[number]
        seconds = count * UNITS[match[2].casefold()]
        if not 1 <= seconds <= 365 * 86400:
            return "Choose a time between one second and one year."
        message = match[3] or "Time's up."
        return add_reminder(time.time() + seconds, message)
    if cmd.startswith(("remind me ", "set a timer ", "set timer ")):
        return "Try 'remind me in 10 minutes to stretch' or 'remind me at 6 PM to call Sam'."
    if cmd in {"list reminders", "my reminders", "show reminders", "list timers"}:
        with closing(database()) as db:
            rows = db.execute("SELECT id, due, message FROM reminders ORDER BY due").fetchall()
        return (
            "\n".join(
                f"{i} · {datetime.fromtimestamp(due):%d %b, %I:%M:%S %p} · {msg}"
                for i, due, msg in rows
            )
            or "No reminders pending."
        )
    match = re.fullmatch(r"cancel (?:timer|reminder) (\d+)", cmd)
    if match:
        with closing(database()) as db, db:
            removed = db.execute("DELETE FROM reminders WHERE id=?", (match[1],)).rowcount
        next_due.cache_clear()
        return "Cancelled." if removed else "I couldn't find that reminder."
    match = re.fullmatch(r"remember (?:that )?(?:my )?(.{1,60}?) is (.+)", text, re.IGNORECASE)
    if match:
        save("memory", match[1], match[2])
        return f"Saved {match[1]}."
    match = re.fullmatch(r"(?:what(?:'s| is) my|recall) (.+)", cmd)
    if match:
        return entries("memory").get(match[1])
    match = re.fullmatch(r"(?:forget (?:my )?(.+)|remove (routine|shortcut) (.+))", cmd)
    if match:
        kind, name = match[2] or "memory", match[1] or match[3]
        with closing(database()) as db, db:
            removed = db.execute(
                "DELETE FROM entries WHERE kind=? AND name=?", (kind, name)
            ).rowcount
        return f"Removed {name}." if removed else "I couldn't find that entry."
    if cmd in {"list memories", "list routines", "list shortcuts"}:
        kind = {
            "list memories": "memory",
            "list routines": "routine",
            "list shortcuts": "shortcut",
        }[cmd]
        return (
            "\n".join(f"{name} — {value}" for name, value in entries(kind).items())
            or "Nothing saved yet."
        )
    return None
