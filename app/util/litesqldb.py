"""Lichte SQLite-opslag (stdlib sqlite3) voor portfolio-werken, LoRA's, services per host en trainingsjobs.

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
from datetime import datetime, timezone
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
CREATE TABLE IF NOT EXISTS training_jobs (
    -- host als adres, niet als node-index: die verschuift als INFERENCE_HOSTS verandert
    host TEXT NOT NULL, job_id TEXT NOT NULL, user_id TEXT NOT NULL, name TEXT NOT NULL,
    dataset TEXT NOT NULL, status TEXT NOT NULL, lora_sha256 TEXT, started_at TEXT NOT NULL,
    PRIMARY KEY (host, job_id)
);
CREATE INDEX IF NOT EXISTS works_user ON works (user_id, date);
CREATE INDEX IF NOT EXISTS loras_user ON loras (user_id);
CREATE INDEX IF NOT EXISTS loras_sha ON loras (sha256);
CREATE INDEX IF NOT EXISTS training_jobs_user ON training_jobs (user_id);
"""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return closing(conn)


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


# --- trainingsjobs


def add_job(host, job_id, user_id, name, dataset, status="queued"):
    _run(
        "INSERT INTO training_jobs (host, job_id, user_id, name, dataset, status, started_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        host, job_id, user_id, name, dataset, status, _now(),
    )


def update_job(host, job_id, status, lora_sha256=None):
    _run(
        "UPDATE training_jobs SET status = ?, lora_sha256 = COALESCE(?, lora_sha256) WHERE host = ? AND job_id = ?",
        status, lora_sha256, host, job_id,
    )


def jobs(user_id=None, status=None):
    """Trainingsjobs, eventueel van één gebruiker en/of met één status."""
    return _all(
        "SELECT * FROM training_jobs WHERE (? IS NULL OR user_id = ?) AND (? IS NULL OR status = ?)"
        " ORDER BY started_at",
        user_id, user_id, status, status,
    )
