# Changelog

Newest version at the top. One version per shipped change, numbered V1, V2, V3, ...

## V1 - 2026-11-17
- Postgres in `docker-compose.yml`: service `db` (postgres:17-alpine, volume `pgdata`, healthcheck,
  127.0.0.1:5432). Backend wacht op `db` en krijgt `DATABASE_URL` naar `db`. `.env.example`: `DB_PATH`
  weg, `POSTGRES_PASSWORD` erbij.
- SQLite weg: `app/util/litesqldb.py` → `app/util/store.py` op Postgres (zelfde functies). `user_id` is
  nu `users.id` met `ON DELETE CASCADE`; `tags TEXT[]`, `payload/result JSONB`, tijden `TIMESTAMPTZ`.
  Nieuw: `store.initialize()` (in `lifespan`) en `store.unused_shas()`. Imports aangepast in routes,
  scheduler, trainer en `inference/nodes.py`.
- `app/util/users.py`: `current_user` haalt de gebruiker uit het Bearer-token (401 zonder geldig
  token); `image_user` accepteert ook `?token=` op `GET /api/portfolio/images/{name}`.
  `unauthorized()` verhuisd hierheen uit `app/routes/auth.py`.
- `DELETE /auth/me` ruimt ook de map `PORTFOLIO_DIR/<id>` en ongebruikte LoRA-bestanden op
  (`drop_lora_file()` uit `remove_lora` in `app/routes/ai.py` gehaald).
- Frontend: loginscherm `src/pages/Login.jsx`, `src/services/auth.js` (token in localStorage,
  `imageUrl()`), `request()` stuurt `Authorization` en logt uit bij 401. Gebruikersnaam in de header,
  Uitloggen in Instellingen. `/auth` wordt doorgestuurd in `nginx.conf` en `vite.config.js`.
- Tests: nieuw `tests/test_store.py` (integratie op Postgres); `tests/test_app.py` patcht
  `store.initialize`.
- Check: `python -m pytest tests` (met `DATABASE_URL` en `MFA_ENCRYPTION_KEY`) en
  `cd FrontEnd && npm run build`.
