# Changelog

Newest version at the top. One version per shipped change, numbered V1, V2, V3, ...

## V4 - 2026-11-25
- Massaal uploaden, titel optioneel. `app/routes/portfolio.py` `add_work`: `title` is optioneel; leeg wordt de
  bestandsnaam zonder extensie (`FilePath(image.filename).stem`), anders "Naamloos werk". De titel blijft nodig
  voor de training-captions en voor de sparringpartner ("je werk X").
- Detailpagina weg: `FrontEnd/src/pages/WorkDetail.jsx` en route `#/werk/<id>` verwijderd, net als
  `#/sparring/werk/<id>` (`presetWorkId` in `Sparring.jsx`). Werken in de chat openen nu als afbeelding.
- `pages/Portfolio.jsx`: "Werk toevoegen" opent een `<input type="file" multiple>`; slepen op het portfolio
  werkt ook (`.dropping`, `.drop-hint`). Uploads gaan na elkaar met een eigen status per bestand
  (`UploadStatus`): "x van n", mislukte bestanden met reden en "Opnieuw" (niet bij verkeerd type of >12 MB).
  `AddWorkDialog` weg.
- Selecteer-modus (`DeleteSelected`): werken aanvinken, "Alles selecteren", "Verwijder N werken" met
  bevestiging ("Werken houden" krijgt focus). Verwijdert per werk via `DELETE /api/portfolio/<id>`.
- Klik op een werk opent `Viewer` (native `<dialog>`, Esc sluit). `WorkCard` (`components.jsx`) is nu een
  `<button>` met `aria-pressed` in de selecteer-modus; `Art` is versimpeld (geen detail-variant).
- `services/portfolio.js`: `uploadWork(file)` (type en grootte vooraf gecheckt) vervangt `addWork` en
  `readLocalImage`. Dode CSS van de detailpagina en het oude uploadvenster weg.
- Check: `cd FrontEnd && npm run build`; handmatig getest: 6 bestanden tegelijk (1 fout), slepen, venster,
  2 werken selecteren en verwijderen.

## V3 - 2026-11-25
- Na de eerste echte test: `app/util/sparring.py` `_Turn.call` weigert een tool-aanroep die deze beurt al
  gedaan is (`self.done`), want qwen3-vl riep `toon_beelden` 3x hetzelfde aan. `SYSTEM`: werken bij titel
  noemen, nooit id's of toolnamen; elke tool hoogstens één keer per vraag.
- `FrontEnd/src/pages/Sparring.jsx`: tekst van een assistent-bericht mét `tool_calls` wordt niet getoond
  (dat is hardop denken; het antwoord komt erna, anders stond het er dubbel). Lege gesprekkenlijst heeft tekst.
- `_Turn.ask`: bij een 5xx van Ollama na 10 s (`RETRY_SECONDS`) één keer opnieuw en de foutmelding loggen.
  Gezien vlak na een training: Ollama gaf 500 bij het laden van het model.
- Nieuw `POST /api/conversations/<id>/retry` (`app/routes/ai.py`): opnieuw antwoorden op de laatste vraag
  zonder hem dubbel op te slaan (409 als er geen open vraag is of er al een antwoord loopt).
- `Sparring.jsx`: laatste vraag zonder antwoord en niets in de wachtrij → foutmelding + "Probeer opnieuw"
  (ook als het mislukte terwijl de pagina dicht was). Bug weg: bij wisselen van gesprek riep de pagina
  `cancelTask` aan op de taak van het vorige gesprek (kon een wachtende vraag annuleren). Klare taken worden
  alleen nog opgeruimd als ze van dit gesprek en `done` zijn.
- `scheduler._message`: een HTTP-fout van de GPU-server heet nu "gaf een fout", niet "niet bereikbaar".
- SP-04: na "Dat herken ik niet" verdedigde qwen3-vl zijn observatie. `sparring.run` zet bij een bericht dat
  begint met `REJECT` een extra system-bericht (`REJECT_HINT`) vlak voor het antwoord (niet opgeslagen).
  Getest: het model erkent het nu en vraagt door. `SYSTEM` zegt hetzelfde voor vrije tekst.
- Check: `python -m tests.test_sparring` (dekt de dubbele aanroep) en `cd FrontEnd && npm run build`.

## V2 - 2026-11-25
- Plan van Aanpak v2: ArtLab wordt een sparringpartner. Nieuw `app/util/sparring.py`: `run(task, node)`
  beantwoordt een `chat`-taak met Ollama `CHAT_MODEL` (env, standaard `qwen3-vl:8b`) en drie tools:
  `analyseer_portfolio` (Pillow-palet + vision-beschrijving, cache in `works.analysis`), `genereer_beelden`
  (zelfde prompt+seed, sterktes 0..2, 0 = zonder LoRA) en `toon_beelden`. Max 5 tool-rondes, GPU-wissel
  tussen Ollama en de beeldserver per stap, toolfouten gaan als "Fout: ..." terug naar het model.
- `app/util/store.py`: tabel `conversations` (messages JSONB), kolommen `works.analysis`,
  `generations.lora_scale` en `generations.conversation_id` (cascade). Functies `add_conversation`,
  `list_conversations`, `get_conversation`, `add_messages`, `chat_busy`, `delete_conversation`,
  `set_work_analysis`. `list_generations`/`delete_generation` weg.
- `app/routes/ai.py`: `/api/conversations` (GET, POST, GET/DELETE `<id>`, POST `<id>/messages` met 409
  als er al een antwoord loopt). Weg: `/api/generations` en `/api/chat`.
- `app/util/scheduler.py`: `RUN = {chat: sparring.run, train}`, `SERVICE["chat"]` vraagt Ollama en
  beeldserver; `_generate`/`_chat` weg; taken van een onbekend soort gaan bij `recover()` op error.
- `app/util/inference/ollama.py`: `chat()` geeft het hele bericht terug (met `tool_calls`).
- Frontend: AI Atelier, Inspiratie en Overzicht weg. Nav = Mijn portfolio, Sparringpartner, Instellingen.
  Nieuw `pages/Sparring.jsx` (gesprekken, beelden naast elkaar, "Hoe kwam dit tot stand?", spiegelpaneel,
  werkvormen als startknoppen, "Dat herken ik niet", gesprek verwijderen). `Loras.jsx` staat nu onderaan
  `Portfolio.jsx`. Routes `#/sparring/<id>`, `#/sparring/lora/<id>`, `#/sparring/werk/<id>`.
  `TaskStatus` toont alleen trainingen. Dode CSS (atelier, inspiratie, overzicht) weg.
- `requirements.txt`: `pillow` expliciet. `.env.example`: `CHAT_MODEL`. Op de node: `qwen3-vl:8b` gepulld.
- Check: `python -m tests.test_sparring` en `cd FrontEnd && npm run build`.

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
