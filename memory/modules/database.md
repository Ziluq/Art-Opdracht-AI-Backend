# Database (PostgreSQL)

## Where things live
- `app/util/Database.py` — class `Database`: tabellen `users`, `auth_sessions` + 2FA-kolommen; laadt `.env`.
- `app/util/store.py` — module-functies voor `works`, `loras`, `tasks`, `generations`, `conversations`,
  `node_services`, `platform_settings` (key/value voor het hele platform, V29). Nieuwe kolommen via `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` in SCHEMA.
  `initialize()` maakt de tabellen (SCHEMA); `unused_shas()` voor LoRA-opruimen.
- `app/__init__.py` `lifespan` — volgorde: `Database().initialize()`, `initialize_mfa()`, `store.initialize()`.
- `push.bat` bouwt+pusht `jsimons/art-ai-backend` en `jsimons/art-ai-frontend`; compose heeft `image:` naast `build:` (V33), andere machine: alleen compose + `.env`, `pull` + `up -d`.
- `docker-compose.yml` — service `db` (postgres:17-alpine, volume `pgdata`, 127.0.0.1:5432); backend krijgt
  `DATABASE_URL` naar `db` via `environment` (overschrijft `.env`).

## How it fits together
- Alle `user_id`-kolommen zijn `BIGINT REFERENCES users(id) ON DELETE CASCADE`.
- `store` opent per aanroep een psycopg-verbinding (`dict_row`), geen pool. `with conn` = commit/rollback.
- `tags` = `TEXT[]`, `payload`/`result` = `JSONB` (schrijven via `Jsonb(...)`, lezen geeft dict), tijden `TIMESTAMPTZ`.
- Functienamen/signaturen zijn gelijk aan het oude `litesqldb.py`; aanroepers veranderden alleen van import.

## Notes / gotchas
- `store.initialize()` moet ná `Database.initialize()` (FK naar users).
- `store._db()` leest `DATABASE_URL` uit `os.environ`; dat staat er pas na `Database()` (load_dotenv) of via env.

- `conversations.lora_id` -> `ON DELETE SET NULL`; `generations.conversation_id` -> `ON DELETE CASCADE`
  (de bestanden haalt de route weg via de URL's die `delete_conversation` teruggeeft).

_Last updated: 2026-11-25, conversations erbij._
- Docent-handleiding: `docs/Handleiding ArtLab - Docker Desktop.pdf`, bron `docs/handleiding/handleiding.html` + `img/`
  (PDF maken: Playwright `page.pdf` met Chrome). Gotchas uit de test: `docker-compose.yml` heeft geen `restart:`,
  dus `website` start niet vanzelf na een reboot (inference wel); 5173/8080 luisteren op 0.0.0.0 (LAN), de
  inference-poorten op 127.0.0.1 en zijn via `host.docker.internal` toch bereikbaar vanuit de backend-container.
  Draait `run.py` tegelijk, dan pakt `localhost:5173` de Vite-server (::1), niet Docker.
