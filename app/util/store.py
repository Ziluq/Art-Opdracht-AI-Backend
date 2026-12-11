"""Opslag in PostgreSQL (dezelfde database als de accounts) voor portfolio-werken, LoRA's, services per host,
de takenwachtrij voor de GPU-nodes, gegenereerde beelden en de gesprekken met de sparringpartner.

Elke functie opent een eigen verbinding, dus veilig vanuit FastAPI's threadpool en de scheduler.
Alles wat van iemand is heeft een user_id (users.id uit de auth), en functies die één rij lezen of verwijderen
vragen de user_id mee, zodat niemand bij andermans rij kan. Verwijder je een account, dan gaan zijn rijen mee
(ON DELETE CASCADE). LoRA-bestanden zelf staan gedeeld op sha256 (zelfde bestand = één kopie); de rij bepaalt
van wie hij is.
"""

import os
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = """
CREATE TABLE IF NOT EXISTS works (
    id TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL, medium TEXT NOT NULL, description TEXT NOT NULL, tags TEXT[] NOT NULL,
    date TIMESTAMPTZ NOT NULL, image TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loras (
    -- sha256 niet uniek: twee rijen kunnen hetzelfde bestand hebben
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE, name TEXT NOT NULL, sha256 TEXT NOT NULL,
    base_model TEXT NOT NULL, trigger_word TEXT NOT NULL, dataset_id TEXT, created_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS node_services (
    host TEXT PRIMARY KEY, imagegen BOOLEAN NOT NULL, ollama BOOLEAN NOT NULL, toolkit BOOLEAN NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    -- Wachtrij voor de GPU-nodes (app.util.scheduler). host is het adres waarop hij draait, gezet bij de start.
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE, kind TEXT NOT NULL, status TEXT NOT NULL,
    host TEXT, payload JSONB NOT NULL, result JSONB, progress DOUBLE PRECISION NOT NULL DEFAULT 0, info TEXT,
    error TEXT, created_at TIMESTAMPTZ NOT NULL, started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS generations (
    -- lora_name en lora_sha256 los opgeslagen: de metadata klopt nog na hernoemen of verwijderen van de LoRA
    id TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE, prompt TEXT NOT NULL,
    seed BIGINT NOT NULL, base_model TEXT NOT NULL, lora_id BIGINT, lora_name TEXT NOT NULL,
    lora_sha256 TEXT NOT NULL, image TEXT NOT NULL, date TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    -- Gesprek met de sparringpartner. messages = Ollama-berichten plus attachments/meta voor de UI.
    id TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL,
    lora_id BIGINT REFERENCES loras(id) ON DELETE SET NULL, messages JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL
);
-- Instellingen voor het hele platform, bv. key 'system_prompt'. Geen rij = de standaard uit de code.
CREATE TABLE IF NOT EXISTS platform_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- Zelf toegevoegde modellen, voor iedereen. kind 'image': label + settings zoals trainer.IMAGE_MODELS.
-- kind 'chat': settings = Ollama-opties (het model zelf staat op de node). Geen rij = standaardinstellingen.
CREATE TABLE IF NOT EXISTS custom_models (
    kind TEXT NOT NULL, name TEXT NOT NULL, label TEXT NOT NULL, settings JSONB NOT NULL, PRIMARY KEY (kind, name)
);
-- Het taalmodel dat de student in Instellingen koos. NULL = de standaard (sparring.CHAT_MODEL).
ALTER TABLE users ADD COLUMN IF NOT EXISTS chat_model TEXT;
-- Het beeldmodel uit Instellingen, voor beelden zonder LoRA en nieuwe trainingen. NULL = trainer.BASE_MODEL.
ALTER TABLE users ADD COLUMN IF NOT EXISTS image_model TEXT;
-- analysis: palet en beeldbeschrijving van de sparringpartner, één keer per werk gemaakt
ALTER TABLE works ADD COLUMN IF NOT EXISTS analysis JSONB;
-- 0 = zonder LoRA. Beelden uit een gesprek verdwijnen met het gesprek.
ALTER TABLE generations ADD COLUMN IF NOT EXISTS lora_scale DOUBLE PRECISION NOT NULL DEFAULT 1;
ALTER TABLE generations ADD COLUMN IF NOT EXISTS
    conversation_id TEXT REFERENCES conversations(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS conversations_user ON conversations (user_id, updated_at);
CREATE INDEX IF NOT EXISTS works_user ON works (user_id, date);
CREATE INDEX IF NOT EXISTS loras_user ON loras (user_id);
CREATE INDEX IF NOT EXISTS loras_sha ON loras (sha256);
CREATE INDEX IF NOT EXISTS tasks_status ON tasks (status, id);
CREATE INDEX IF NOT EXISTS tasks_user ON tasks (user_id, id);
CREATE INDEX IF NOT EXISTS generations_user ON generations (user_id, date);
"""


def _now():
    return datetime.now(timezone.utc)


def _db():
    """Verbinding die rijen als dict geeft. `with _db() as conn`: commit bij succes, rollback bij een fout.

    shortcut: elke aanroep een nieuwe verbinding (geen pool); psycopg_pool erbij als dat te traag wordt.
    """
    # Database() in de lifespan laadt .env, dus DATABASE_URL staat er als de app draait.
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)


def initialize():
    """Tabellen aanmaken. Na Database.initialize(): de users-tabel moet al bestaan."""
    with _db() as conn:
        conn.execute(SCHEMA)


def _all(sql, *args):
    with _db() as conn:
        return conn.execute(sql, args).fetchall()


def _run(sql, *args):
    """Voert uit en geeft (rowcount, eerste rij of None) terug."""
    with _db() as conn:
        cur = conn.execute(sql, args)
        return cur.rowcount, cur.fetchone() if cur.description else None


# --- portfolio


def add_work(user_id, work):
    _run(
        "INSERT INTO works (id, user_id, title, medium, description, tags, date, image)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        work["id"], user_id, work["title"], work["medium"], work["description"], work["tags"], work["date"],
        work["image"],
    )


def list_works(user_id):
    return _all(
        "SELECT id, title, medium, description, tags, date, image, analysis FROM works WHERE user_id = %s"
        " ORDER BY date DESC",
        user_id,
    )


def set_work_analysis(user_id, work_id, analysis):
    _run("UPDATE works SET analysis = %s WHERE id = %s AND user_id = %s", Jsonb(analysis), work_id, user_id)


def delete_work(user_id, work_id):
    """Verwijdert het werk. Geeft de image-URL terug, of None als het werk niet (meer) bestaat."""
    _, row = _run("DELETE FROM works WHERE id = %s AND user_id = %s RETURNING image", work_id, user_id)
    return row["image"] if row else None


# --- LoRA's (base_model en trigger_word uit toolkit.download_lora, niet overtypen)


def add_lora(user_id, name, sha256, base_model, trigger_word, dataset_id=None):
    return _run(
        "INSERT INTO loras (user_id, name, sha256, base_model, trigger_word, dataset_id, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        user_id, name, sha256, base_model, trigger_word, dataset_id, _now(),
    )[1]["id"]


def loras(user_id):
    return _all("SELECT * FROM loras WHERE user_id = %s ORDER BY id", user_id)


def get_lora(user_id, lora_id):
    """De LoRA als hij van deze gebruiker is, anders None. Gebruik dit vóór elke generate."""
    rows = _all("SELECT * FROM loras WHERE id = %s AND user_id = %s", lora_id, user_id)
    return rows[0] if rows else None


def rename_lora(user_id, lora_id, name):
    """True als de LoRA van deze gebruiker is en hernoemd is."""
    return _run("UPDATE loras SET name = %s WHERE id = %s AND user_id = %s", name, lora_id, user_id)[0] == 1


def delete_lora(user_id, lora_id):
    """Verwijdert de rij als hij van deze gebruiker is. True als geen enkele rij (van wie dan ook) het
    bestand nog gebruikt: verwijder dan het bestand en roep imagegen.delete_lora(sha) aan."""
    with _db() as conn:
        row = conn.execute(
            "DELETE FROM loras WHERE id = %s AND user_id = %s RETURNING sha256", (lora_id, user_id)
        ).fetchone()
        if row is None:
            return False
        return conn.execute("SELECT 1 FROM loras WHERE sha256 = %s", (row["sha256"],)).fetchone() is None


def unused_shas(shas):
    """De sha256's uit `shas` die geen enkele LoRA-rij meer gebruikt (bijv. na het verwijderen van een account)."""
    shas = set(shas)
    used = _all("SELECT DISTINCT sha256 FROM loras WHERE sha256 = ANY(%s)", list(shas))
    return shas - {r["sha256"] for r in used}


# --- services per host (uitvoer van nodes.services())


def save_services(result):
    now = _now()
    with _db() as conn:
        conn.cursor().executemany(
            "INSERT INTO node_services (host, imagegen, ollama, toolkit, checked_at) VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (host) DO UPDATE SET imagegen = EXCLUDED.imagegen, ollama = EXCLUDED.ollama,"
            " toolkit = EXCLUDED.toolkit, checked_at = EXCLUDED.checked_at",
            [(h, bool(s["imagegen"]), bool(s["ollama"]), bool(s["toolkit"]), now) for h, s in result.items()],
        )


def services():
    return _all("SELECT * FROM node_services ORDER BY host")


# --- taken: de wachtrij voor de GPU-nodes (app.util.scheduler voert ze uit)
#
# status: queued -> running -> done | error. Volgorde = id (wie eerst komt, eerst maalt), over alle gebruikers.

SHOW_DONE_MINUTES = 10  # zo lang ziet de gebruiker een klare taak nog in GET /api/tasks
KEEP_DONE_DAYS = 1  # daarna weg uit de database, ook als hij mislukt is (het resultaat zelf staat in generations of loras)
_POSITION = (
    "SELECT t.*, CASE WHEN t.status = 'queued' THEN (SELECT COUNT(*) FROM tasks o"
    " WHERE o.status = 'queued' AND o.id < t.id) END AS queue_position FROM tasks t"
)


def add_task(user_id, kind, payload):
    return _run(
        "INSERT INTO tasks (user_id, kind, status, payload, created_at) VALUES (%s, %s, 'queued', %s, %s)"
        " RETURNING id",
        user_id, kind, Jsonb(payload), _now(),
    )[1]["id"]


def claim_task(id, host):
    """True als de taak nu op deze host draait. False als hij intussen weg is (geannuleerd of al geclaimd)."""
    return _run(
        "UPDATE tasks SET status = 'running', host = %s, started_at = %s WHERE id = %s AND status = 'queued'",
        host, _now(), id,
    )[0] == 1


_FIELDS = {"status", "host", "payload", "result", "progress", "info", "error"}


def update_task(id, **fields):
    assert fields and fields.keys() <= _FIELDS, fields
    if fields.get("status") in ("done", "error"):
        fields["finished_at"] = _now()
    for k in ("payload", "result"):
        if k in fields:
            fields[k] = Jsonb(fields[k])
    _run(f"UPDATE tasks SET {', '.join(k + ' = %s' for k in fields)} WHERE id = %s", *fields.values(), id)


def tasks(status):
    """Alle taken met deze status, oudste eerst (voor de scheduler)."""
    return _all(_POSITION + " WHERE t.status = %s ORDER BY t.id", status)


def user_tasks(user_id):
    """Wat de gebruiker moet zien: wachtend, bezig, mislukt, en wat net klaar is."""
    return _all(
        _POSITION + " WHERE t.user_id = %s AND (t.status != 'done' OR t.finished_at > %s) ORDER BY t.id",
        user_id, _now() - timedelta(minutes=SHOW_DONE_MINUTES),
    )


def delete_task(user_id, id):
    """Wachtend: uit de wachtrij. Klaar of mislukt: uit de lijst. None = bestaat niet, False = draait nu."""
    with _db() as conn:
        row = conn.execute(
            "SELECT status FROM tasks WHERE id = %s AND user_id = %s FOR UPDATE", (id, user_id)
        ).fetchone()
        if row is None:
            return None
        if row["status"] == "running":
            return False
        conn.execute("DELETE FROM tasks WHERE id = %s", (id,))
        return True


def prune_tasks():
    """Klare en mislukte taken weg na KEEP_DONE_DAYS. Mislukte ook: die van een verwijderd gesprek ruimt niemand op."""
    _run("DELETE FROM tasks WHERE status IN ('done', 'error') AND finished_at < %s",
         _now() - timedelta(days=KEEP_DONE_DAYS))


# --- gegenereerde beelden (gemaakt door de sparringpartner, in een gesprek)


def add_generation(user_id, g):
    _run(
        "INSERT INTO generations (id, user_id, prompt, seed, base_model, lora_id, lora_name, lora_sha256, lora_scale,"
        " conversation_id, image, date) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        g["id"], user_id, g["prompt"], g["seed"], g["base_model"], g["lora_id"], g["lora_name"], g["lora_sha256"],
        g["lora_scale"], g["conversation_id"], g["image"], g["date"],
    )


# --- instellingen


def chat_model(user_id):
    """Het gekozen taalmodel van de student, of None voor de standaard."""
    rows = _all("SELECT chat_model FROM users WHERE id = %s", user_id)
    return rows[0]["chat_model"] if rows else None


def set_chat_model(user_id, model):
    _run("UPDATE users SET chat_model = %s WHERE id = %s", model, user_id)


def image_model(user_id):
    """Het gekozen beeldmodel van de student, of None voor de standaard."""
    rows = _all("SELECT image_model FROM users WHERE id = %s", user_id)
    return rows[0]["image_model"] if rows else None


def set_image_model(user_id, model):
    _run("UPDATE users SET image_model = %s WHERE id = %s", model, user_id)


def system_prompt():
    """De systeemprompt voor iedereen, of None voor de standaard (sparring.SYSTEM)."""
    rows = _all("SELECT value FROM platform_settings WHERE key = 'system_prompt'")
    return rows[0]["value"] if rows else None


def set_system_prompt(text):
    """None = terug naar de standaard."""
    if text is None:
        _run("DELETE FROM platform_settings WHERE key = 'system_prompt'")
    else:
        _run("INSERT INTO platform_settings (key, value) VALUES ('system_prompt', %s)"
             " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", text)


def custom_models(kind):
    """{naam: {label, settings}} van de zelf toegevoegde modellen van deze soort ('image' of 'chat')."""
    rows = _all("SELECT name, label, settings FROM custom_models WHERE kind = %s ORDER BY label", kind)
    return {r["name"]: {"label": r["label"], "settings": r["settings"]} for r in rows}


def save_custom_model(kind, name, label, settings):
    _run("INSERT INTO custom_models (kind, name, label, settings) VALUES (%s, %s, %s, %s) ON CONFLICT (kind, name)"
         " DO UPDATE SET label = EXCLUDED.label, settings = EXCLUDED.settings", kind, name, label, Jsonb(settings))


def delete_custom_model(kind, name, unchoose=True):
    """Geeft True als er een rij weg is. Wie het model gekozen had, krijgt weer de standaard (ook als het later
    opnieuw wordt toegevoegd), behalve met unchoose=False (een vast model terugzetten: dat blijft bestaan)."""
    column = {"image": "image_model", "chat": "chat_model"}[kind]
    with _db() as conn:
        if unchoose:
            conn.execute(f"UPDATE users SET {column} = NULL WHERE {column} = %s", (name,))
        return conn.execute("DELETE FROM custom_models WHERE kind = %s AND name = %s", (kind, name)).rowcount > 0


def loras_on(base_model):
    """Hoeveel LoRA's (van iedereen) op dit basismodel getraind zijn."""
    return _all("SELECT count(*) AS n FROM loras WHERE base_model = %s", base_model)[0]["n"]


# --- gesprekken met de sparringpartner


def add_conversation(user_id, id, lora_id):
    now = _now()
    _run(
        "INSERT INTO conversations (id, user_id, title, lora_id, messages, created_at, updated_at)"
        " VALUES (%s, %s, '', %s, %s, %s, %s)",
        id, user_id, lora_id, Jsonb([]), now, now,
    )


def list_conversations(user_id):
    return _all(
        "SELECT id, title, lora_id, created_at, updated_at FROM conversations WHERE user_id = %s"
        " ORDER BY updated_at DESC",
        user_id,
    )


def get_conversation(user_id, id):
    """Het gesprek met berichten als het van deze gebruiker is, anders None."""
    rows = _all("SELECT * FROM conversations WHERE id = %s AND user_id = %s", id, user_id)
    return rows[0] if rows else None


def add_messages(user_id, id, messages, title=None):
    """Berichten achteraan toevoegen. title: alleen gezet als het gesprek nog geen titel heeft."""
    _run(
        "UPDATE conversations SET messages = messages || %s, updated_at = %s,"
        " title = CASE WHEN title = '' THEN COALESCE(%s, '') ELSE title END WHERE id = %s AND user_id = %s",
        Jsonb(messages), _now(), title, id, user_id,
    )


def chat_busy(id):
    """True als er voor dit gesprek al een antwoord in de wachtrij staat of gemaakt wordt."""
    return bool(_all(
        "SELECT 1 FROM tasks WHERE kind = 'chat' AND status IN ('queued', 'running')"
        " AND payload->>'conversation_id' = %s",
        id,
    ))


def delete_conversation(user_id, id):
    """Verwijdert het gesprek met zijn beelden (cascade). Geeft de image-URL's terug voor de bestanden, of None."""
    with _db() as conn:
        images = [r["image"] for r in conn.execute(
            "SELECT image FROM generations WHERE conversation_id = %s AND user_id = %s", (id, user_id)
        ).fetchall()]
        row = conn.execute(
            "DELETE FROM conversations WHERE id = %s AND user_id = %s RETURNING id", (id, user_id)
        ).fetchone()
        return images if row else None
