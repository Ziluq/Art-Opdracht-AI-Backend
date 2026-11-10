"""Lichte SQLite-opslag (stdlib sqlite3) voor portfolio-werken, LoRA's, services per host, de takenwachtrij
voor de GPU-nodes en gegenereerde beelden.

Los van de permanente db.py uit een andere branch; later samenvoegen. Elke functie opent een eigen
verbinding, dus veilig vanuit FastAPI's threadpool.

Klaar voor meerdere gebruikers: alles wat van iemand is heeft een user_id (uit app.util.users), en
functies die één rij lezen of verwijderen vragen de user_id mee, zodat niemand bij andermans rij kan.
LoRA-bestanden zelf staan gedeeld op sha256 (zelfde bestand = één kopie); de rij bepaalt van wie hij is.
"""

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", "data/app.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS works (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, medium TEXT NOT NULL,
    description TEXT NOT NULL, tags TEXT NOT NULL, date TEXT NOT NULL, image TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loras (
    -- sha256 niet uniek: twee rijen kunnen hetzelfde bestand hebben
    id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, name TEXT NOT NULL, sha256 TEXT NOT NULL,
    base_model TEXT NOT NULL, trigger_word TEXT NOT NULL, dataset_id TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS node_services (
    host TEXT PRIMARY KEY, imagegen INTEGER NOT NULL, ollama INTEGER NOT NULL, toolkit INTEGER NOT NULL,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    -- Wachtrij voor de GPU-nodes (app.util.scheduler). host is het adres waarop hij draait, gezet bij de start.
    id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, host TEXT,
    payload TEXT NOT NULL, result TEXT, progress REAL NOT NULL DEFAULT 0, info TEXT, error TEXT,
    created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS generations (
    -- lora_name en lora_sha256 los opgeslagen: de metadata klopt nog na hernoemen of verwijderen van de LoRA
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, prompt TEXT NOT NULL, seed INTEGER NOT NULL,
    base_model TEXT NOT NULL, lora_id INTEGER, lora_name TEXT NOT NULL, lora_sha256 TEXT NOT NULL,
    image TEXT NOT NULL, date TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS works_user ON works (user_id, date);
CREATE INDEX IF NOT EXISTS loras_user ON loras (user_id);
CREATE INDEX IF NOT EXISTS loras_sha ON loras (sha256);
CREATE INDEX IF NOT EXISTS tasks_status ON tasks (status, id);
CREATE INDEX IF NOT EXISTS tasks_user ON tasks (user_id, id);
CREATE INDEX IF NOT EXISTS generations_user ON generations (user_id, date);
"""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    return closing(conn)


def _migrate(conn):
    """Lopende trainingen uit de oude tabel training_jobs overnemen in tasks, eenmalig per rij.

    ponytail: weghalen zodra er geen database van vóór de wachtrij meer is.
    """
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'training_jobs'").fetchone():
        return
    with conn:
        for r in conn.execute(
            "SELECT * FROM training_jobs WHERE status IN ('queued', 'running', 'stopping')"
        ).fetchall():
            payload = {"name": r["name"], "work_ids": json.loads(r["work_ids"]), "job_id": r["job_id"],
                       "dataset": r["dataset"]}
            conn.execute(
                "INSERT INTO tasks (user_id, kind, status, host, payload, progress, created_at, started_at)"
                " VALUES (?, 'train', 'running', ?, ?, ?, ?, ?)",
                (r["user_id"], r["host"], json.dumps(payload), r["progress"], r["started_at"], r["started_at"]),
            )
            conn.execute("UPDATE training_jobs SET status = 'migrated' WHERE id = ?", (r["id"],))


def _all(sql, *args):
    with _db() as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def _run(sql, *args):
    with _db() as conn, conn:
        return conn.execute(sql, args)


# --- portfolio


def add_work(user_id, work):
    _run(
        "INSERT INTO works (id, user_id, title, medium, description, tags, date, image)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        work["id"], user_id, work["title"], work["medium"], work["description"],
        json.dumps(work["tags"], ensure_ascii=False), work["date"], work["image"],
    )


def list_works(user_id):
    works = _all(
        "SELECT id, title, medium, description, tags, date, image FROM works WHERE user_id = ? ORDER BY date DESC",
        user_id,
    )
    for w in works:
        w["tags"] = json.loads(w["tags"])
    return works


def delete_work(user_id, work_id):
    """Verwijdert het werk. Geeft de image-URL terug, of None als het werk niet (meer) bestaat."""
    with _db() as conn, conn:
        row = conn.execute("SELECT image FROM works WHERE id = ? AND user_id = ?", (work_id, user_id)).fetchone()
        if row is None:
            return None
        conn.execute("DELETE FROM works WHERE id = ? AND user_id = ?", (work_id, user_id))
        return row["image"]


# --- LoRA's (base_model en trigger_word uit toolkit.download_lora, niet overtypen)


def add_lora(user_id, name, sha256, base_model, trigger_word, dataset_id=None):
    return _run(
        "INSERT INTO loras (user_id, name, sha256, base_model, trigger_word, dataset_id, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        user_id, name, sha256, base_model, trigger_word, dataset_id, _now(),
    ).lastrowid


def loras(user_id):
    return _all("SELECT * FROM loras WHERE user_id = ? ORDER BY id", user_id)


def get_lora(user_id, lora_id):
    """De LoRA als hij van deze gebruiker is, anders None. Gebruik dit vóór elke generate."""
    rows = _all("SELECT * FROM loras WHERE id = ? AND user_id = ?", lora_id, user_id)
    return rows[0] if rows else None


def rename_lora(user_id, lora_id, name):
    """True als de LoRA van deze gebruiker is en hernoemd is."""
    return _run("UPDATE loras SET name = ? WHERE id = ? AND user_id = ?", name, lora_id, user_id).rowcount == 1


def delete_lora(user_id, lora_id):
    """Verwijdert de rij als hij van deze gebruiker is. True als geen enkele rij (van wie dan ook) het
    bestand nog gebruikt: verwijder dan het bestand en roep imagegen.delete_lora(sha) aan."""
    with _db() as conn, conn:
        row = conn.execute("SELECT sha256 FROM loras WHERE id = ? AND user_id = ?", (lora_id, user_id)).fetchone()
        if row is None:
            return False
        conn.execute("DELETE FROM loras WHERE id = ?", (lora_id,))
        return conn.execute("SELECT 1 FROM loras WHERE sha256 = ?", (row["sha256"],)).fetchone() is None


# --- services per host (uitvoer van nodes.services())


def save_services(result):
    now = _now()
    with _db() as conn, conn:
        conn.executemany(
            "INSERT OR REPLACE INTO node_services (host, imagegen, ollama, toolkit, checked_at)"
            " VALUES (?, ?, ?, ?, ?)",
            [(h, s["imagegen"], s["ollama"], s["toolkit"], now) for h, s in result.items()],
        )


def services():
    rows = _all("SELECT * FROM node_services ORDER BY host")
    for r in rows:
        for k in ("imagegen", "ollama", "toolkit"):
            r[k] = bool(r[k])
    return rows


# --- taken: de wachtrij voor de GPU-nodes (app.util.scheduler voert ze uit)
#
# status: queued -> running -> done | error. Volgorde = id (wie eerst komt, eerst maalt), over alle gebruikers.

SHOW_DONE_MINUTES = 10  # zo lang ziet de gebruiker een klare taak nog in GET /api/tasks
KEEP_DONE_DAYS = 1  # daarna weg uit de database (het resultaat zelf staat in generations of loras)
_POSITION = (
    "SELECT t.*, CASE WHEN t.status = 'queued' THEN (SELECT COUNT(*) FROM tasks o"
    " WHERE o.status = 'queued' AND o.id < t.id) END AS queue_position FROM tasks t"
)


def _task(row):
    row["payload"] = json.loads(row["payload"])
    row["result"] = json.loads(row["result"]) if row["result"] else None
    return row


def add_task(user_id, kind, payload):
    return _run(
        "INSERT INTO tasks (user_id, kind, status, payload, created_at) VALUES (?, ?, 'queued', ?, ?)",
        user_id, kind, json.dumps(payload), _now(),
    ).lastrowid


def claim_task(id, host):
    """True als de taak nu op deze host draait. False als hij intussen weg is (geannuleerd of al geclaimd)."""
    return _run(
        "UPDATE tasks SET status = 'running', host = ?, started_at = ? WHERE id = ? AND status = 'queued'",
        host, _now(), id,
    ).rowcount == 1


_FIELDS = {"status", "host", "payload", "result", "progress", "info", "error"}


def update_task(id, **fields):
    assert fields and fields.keys() <= _FIELDS, fields
    if fields.get("status") in ("done", "error"):
        fields["finished_at"] = _now()
    for k in ("payload", "result"):
        if k in fields:
            fields[k] = json.dumps(fields[k])
    _run(f"UPDATE tasks SET {', '.join(k + ' = ?' for k in fields)} WHERE id = ?", *fields.values(), id)


def tasks(status):
    """Alle taken met deze status, oudste eerst (voor de scheduler)."""
    return [_task(r) for r in _all(_POSITION + " WHERE t.status = ? ORDER BY t.id", status)]


def user_tasks(user_id):
    """Wat de gebruiker moet zien: wachtend, bezig, mislukt, en wat net klaar is."""
    since = (datetime.now(timezone.utc) - timedelta(minutes=SHOW_DONE_MINUTES)).isoformat()
    return [
        _task(r)
        for r in _all(
            _POSITION + " WHERE t.user_id = ? AND (t.status != 'done' OR t.finished_at > ?) ORDER BY t.id",
            user_id, since,
        )
    ]


def delete_task(user_id, id):
    """Wachtend: uit de wachtrij. Klaar of mislukt: uit de lijst. None = bestaat niet, False = draait nu."""
    with _db() as conn, conn:
        row = conn.execute("SELECT status FROM tasks WHERE id = ? AND user_id = ?", (id, user_id)).fetchone()
        if row is None:
            return None
        if row["status"] == "running":
            return False
        conn.execute("DELETE FROM tasks WHERE id = ?", (id,))
        return True


def prune_tasks():
    since = (datetime.now(timezone.utc) - timedelta(days=KEEP_DONE_DAYS)).isoformat()
    _run("DELETE FROM tasks WHERE status = 'done' AND finished_at < ?", since)


# --- gegenereerde beelden


def add_generation(user_id, g):
    _run(
        "INSERT INTO generations (id, user_id, prompt, seed, base_model, lora_id, lora_name, lora_sha256, image, date)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        g["id"], user_id, g["prompt"], g["seed"], g["base_model"], g["lora_id"], g["lora_name"], g["lora_sha256"],
        g["image"], g["date"],
    )


def list_generations(user_id):
    return _all(
        "SELECT id, prompt, seed, base_model, lora_id, lora_name, lora_sha256, image, date FROM generations"
        " WHERE user_id = ? ORDER BY date DESC",
        user_id,
    )


def delete_generation(user_id, id):
    """Verwijdert het beeld. Geeft de image-URL terug, of None als het niet (meer) bestaat."""
    with _db() as conn, conn:
        row = conn.execute("SELECT image FROM generations WHERE id = ? AND user_id = ?", (id, user_id)).fetchone()
        if row is None:
            return None
        conn.execute("DELETE FROM generations WHERE id = ?", (id,))
        return row["image"]
