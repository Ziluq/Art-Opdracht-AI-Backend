# Art-Opdracht-AI-Backend

Backend van de Art-opdracht voor de minor AI for Society. Een FastAPI-app die studenten hun portfolio laat
uploaden, er een LoRA op laat trainen en ze laat praten met een sparringpartner (taalmodel) die beelden maakt
met die LoRA. Het zware werk gebeurt op GPU-nodes; deze backend stuurt ze aan via een wachtrij.

De frontend (ArtLab, React + Vite) staat in [FrontEnd/](FrontEnd/), zie `FrontEnd/README.md`.

## Starten met Docker

Postgres, backend en frontend draaien elk in een eigen container.

```bash
cp .env.example .env   # daarna invullen, zie hieronder
docker compose up --build
```

- Frontend: http://localhost:5173 (eerst inloggen of een account maken)
- Backend: http://localhost:8080/docs (Swagger), http://localhost:8080/redoc

`data/` wordt als volume gemount, niet in de image gebakken. De database staat in het Docker-volume `pgdata` en
is vanaf deze machine bereikbaar op `127.0.0.1:5432` (voor een backend of tests buiten Docker). Compose zet zelf
`DATABASE_URL` naar de `db`-container; die uit `.env` geldt alleen buiten Docker. Docker draait de backend met
één worker; houd dat zo, de wachtrij rekent erop.

### `.env` invullen

| Variabele | Betekenis |
|-----------|-----------|
| `INFERENCE_HOSTS` | Komma-gescheiden, per GPU-node een IP (http) of adres met scheme (`https://node1.example.nl`) |
| `INFERENCE_API_KEY` | `API_KEY` van de inference-server |
| `TOOLKIT_AUTH` | `AI_TOOLKIT_AUTH` van ai-toolkit |
| `INFERENCE_PORT` | Poort van de beeldserver op de nodes (standaard 8000). De backend zelf draait op 8080, dus op één machine botst niets |
| `LORA_DIR` | Map waar LoRA's als `<sha256>.safetensors` staan (standaard `data/loras`) |
| `PORTFOLIO_DIR` | Map voor de afbeeldingen van portfolio-uploads (standaard `data/portfolio`) |
| `POSTGRES_PASSWORD` | Wachtwoord van de Postgres-container (geen `@ : /`, het staat ook in een URL) |
| `DATABASE_URL` | Postgres voor een backend buiten Docker, bv. `postgresql://art_ai:<wachtwoord>@127.0.0.1:5432/art_ai` (`postgresql+psycopg://` mag ook) |
| `MFA_ENCRYPTION_KEY` | Fernet-sleutel voor 2FA-geheimen. Eenmalig maken (zie [Tweestapsverificatie](#tweestapsverificatie-2fa)), daarna niet meer wijzigen |
| `CHAT_MODEL` | Standaard Ollama-model van de sparringpartner (zonder waarde `qwen3-vl:8b`). Moet tools aanroepen en beelden zien. De backend downloadt het zelf op elke node waar het ontbreekt |
| `IMAGE_MODEL` | Standaard-beeldmodel, een van `trainer.IMAGE_MODELS` (anders start de backend niet): `stable-diffusion-v1-5/stable-diffusion-v1-5` (standaard, 512x512), `Qwen/Qwen-Image-2.1` (1024x1024, 24 GB GPU) of `Tongyi-MAI/Z-Image-Turbo` (1024x1024, 9 stappen, guidance 0, past op 16 GB) |

Een student kan in Instellingen een ander taal- of beeldmodel kiezen; deze twee zijn de standaard.

### Op een andere machine, zonder broncode

Handleiding voor de docent (Windows, NVIDIA, Docker Desktop, met screenshots):
`docs/Handleiding ArtLab - Docker Desktop.pdf` (bron: `docs/handleiding/handleiding.html`).


Bouw en push de images hier met `docker login` en `push.bat` (`jsimons/art-ai-backend` en
`jsimons/art-ai-frontend`). Zet op de andere machine alleen `docker-compose.yml` en een ingevulde `.env` in een
map, dan:

```bash
docker compose pull
docker compose up -d
```

Na een wijziging: hier opnieuw `push.bat`, daar weer `pull` en `up -d`. Let op: images op Docker Hub zijn
standaard openbaar, met de broncode van de backend erin (geen `.env`, die staat in `.dockerignore`).

### Alles op één machine

Getest met een RX 7800 XT (16 GB): de GPU-stack uit de inference-repo met
`docker compose -f compose.amd.yaml --profile wsl up -d`, dan hier `docker compose up -d --build` met
`INFERENCE_HOSTS=host.docker.internal` (op Linux ook `extra_hosts: ["host.docker.internal:host-gateway"]` bij
`backend`). Kleinste chatmodel dat de tools echt aanroept: `qwen3-vl:4b-instruct` (de 2b-modellen antwoorden
zonder tools en verzinnen werktitels).

## Lokaal draaien, zonder Docker

Nodig: Python 3.10 of nieuwer, en Node.js 22+ voor de frontend.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env             # invullen
docker compose up -d db          # alleen Postgres in Docker
python run.py                    # backend (8080, met reload) en frontend (5173) samen; Ctrl+C stopt beide
```

Alleen de backend: `uvicorn app:app --port 8080 --env-file .env`. Gebruik voor `--reload` liever `python run.py`:
op Windows komt `--env-file` samen met `--reload` niet aan in het werkproces. De root-URL geeft 404; de routes
staan onder `/api` en `/auth`. `main:app` werkt ook, voor oude startcommando's.

Bij het starten maakt de backend ontbrekende tabellen aan; bestaande gegevens blijven staan.

## Mappen

| Pad | Wat |
|-----|-----|
| `app/__init__.py` | Maakt de FastAPI-app en start de wachtrij |
| `app/routes/` | Routes: `auth.py` (accounts, 2FA), `portfolio.py`, `ai.py` (taken, LoRA's, instellingen, servers, gesprekken) |
| `app/schemas/auth.py` | Invoermodellen voor de accountroutes |
| `app/util/Database.py` | Accounts, sessies en 2FA in Postgres |
| `app/util/store.py` | Werken, LoRA's, takenwachtrij, gemaakte beelden, gesprekken, modelinstellingen en services per host. Functies die één rij lezen of verwijderen vragen de `user_id` mee, zodat niemand bij andermans gegevens kan |
| `app/util/users.py` | `current_user` haalt de gebruiker uit het Bearer-token |
| `app/util/scheduler.py` | De GPU-wachtrij |
| `app/util/trainer.py` | LoRA trainen, de vaste beeldmodellen (`IMAGE_MODELS`) |
| `app/util/sparring.py` | De sparringpartner |
| `app/util/models.py` | Een taalmodel toevoegen aan de nodes |
| `app/util/inference/` | Clients voor de GPU-nodes, zie [GPU-nodes](#gpu-nodes) |
| `FrontEnd/` | De ArtLab-frontend, met eigen Dockerfile |
| `tests/` | Tests, zie [Tests](#tests) |

## Routes

Alle `/api`-routes vragen een sessietoken: `Authorization: Bearer <token>` uit `POST /auth/login`, geldig tot een
uur na het laatste gebruik. Zonder geldig token: `401`. Alleen `GET /api/portfolio/images/<bestand>` accepteert
het token ook als `?token=`, omdat een `<img>` geen header kan sturen. Elke route ziet alleen de gegevens van de
ingelogde gebruiker; andermans gesprek of werk geeft `404`.

**Account** (zie ook [Accounts en 2FA](#accounts-en-2fa))

| Route | Wat |
|-------|-----|
| `POST /auth/register` | Account maken: `{"username", "password"}` |
| `POST /auth/login` | Inloggen: `{"username", "password", "code"?}`. Geeft `access_token` |
| `GET /auth/me` | Je eigen account, met `mfa_enabled` |
| `DELETE /auth/me` | Account definitief verwijderen, met alles erin |
| `POST /auth/2fa/setup` | 2FA instellen: `{"password"}`. Geeft een QR-code (PNG), of JSON met `?format=json` |
| `POST /auth/2fa/confirm` | 2FA aanzetten met wachtwoord en een code uit de app. Geeft 8 herstelcodes |
| `POST /auth/2fa/disable` | 2FA uitzetten met wachtwoord en een appcode of herstelcode |

**Portfolio**

| Route | Wat |
|-------|-----|
| `GET /api/portfolio` | Alle werken, nieuwste eerst |
| `POST /api/portfolio` | Werk uploaden (multipart: `image`, optioneel `title` (standaard de bestandsnaam), `medium`, `description`, `tags` herhaald). Eén bestand per aanvraag; de frontend stuurt er veel na elkaar |
| `GET /api/portfolio/images/<bestand>` | De afbeelding van een werk |
| `DELETE /api/portfolio/<id>` | Werk en afbeelding verwijderen (`204`, of `404` als het werk niet bestaat) |

**Wachtrij en LoRA's**

| Route | Wat |
|-------|-----|
| `GET /api/tasks` | Jouw taken in de GPU-wachtrij: `kind` (`train`, `chat`, `chat_model`), `status` (`queued`, `running`, `done`, `error`), `queue_position` (0 = volgende), `progress`, `info`, `error`, `result` |
| `DELETE /api/tasks/<id>` | Wachtende taak annuleren, of een klare of mislukte uit de lijst halen (`409` als hij loopt) |
| `POST /api/trainings` | LoRA trainen: `{"name", "work_ids"}`, 3 tot 30 werken (JPG, PNG of WebP). Geeft een taak |
| `GET /api/loras` | Getrainde LoRA's |
| `PATCH /api/loras/<id>` | LoRA hernoemen: `{"name"}` |
| `DELETE /api/loras/<id>` | LoRA verwijderen (ook van de GPU-nodes). Gesprekken met deze LoRA gaan door zonder LoRA |

**Sparringpartner**

| Route | Wat |
|-------|-----|
| `GET /api/conversations` | Jouw gesprekken (`id`, `title`, `lora_id`, `updated_at`), nieuwste eerst |
| `POST /api/conversations` | Nieuw gesprek: `{"lora_id"?}` (`null` = zonder LoRA). `201` |
| `GET /api/conversations/<id>` | Gesprek met `messages` (zie [Sparringpartner](#sparringpartner)) |
| `POST /api/conversations/<id>/messages` | Vraag stellen: `{"content"}`. Zet het bericht in het gesprek en geeft een `chat`-taak (`202`); `409` als er al een antwoord loopt |
| `POST /api/conversations/<id>/retry` | Opnieuw antwoorden op de laatste vraag (na een fout), zonder hem dubbel op te slaan. `202`, of `409` |
| `DELETE /api/conversations/<id>` | Gesprek verwijderen, met de beelden die erin gemaakt zijn (`204`) |

**Instellingen en servers** (zie [Modellen kiezen en toevoegen](#modellen-kiezen-en-toevoegen))

| Route | Wat |
|-------|-----|
| `GET /api/settings` | Gekozen taal- en beeldmodel, de lijsten om uit te kiezen, Ollama-opties en de systeemprompt |
| `PUT /api/settings` | `chat_model`, `image_model` (leeg = standaard) en `system_prompt` (voor iedereen; leeg = standaard) |
| `POST /api/settings/chat-models` | Taalmodel toevoegen: `{"name"}`. Geeft een `chat_model`-taak (`202`) |
| `GET /api/settings/chat-models/check?name=` | Bestaat dit model op Ollama of Hugging Face, en kan de sparringpartner ermee werken? Voor het veld terwijl je typt |
| `PUT /api/settings/chat-models/<naam>/options` | Ollama-opties: `temperature`, `top_p`, `top_k`, `repeat_penalty`, `num_ctx` |
| `DELETE /api/settings/chat-models/<naam>` | Taalmodel van alle nodes halen |
| `POST /api/settings/image-models` | Beeldmodel toevoegen: een Hugging Face diffusers-repo met instellingen |
| `PUT /api/settings/image-models/<id>` | Instellingen van een beeldmodel wijzigen (ook van een vast model) |
| `POST /api/settings/image-models/<id>/reset` | Een vast beeldmodel terug naar zijn standaardinstellingen |
| `DELETE /api/settings/image-models/<id>` | Zelf toegevoegd beeldmodel verwijderen (niet als er LoRA's op staan) |
| `GET /api/servers` | Per GPU-host: laatste servicecheck, de taak die er loopt, gedownloade taal- en beeldmodellen |

## Hoe het werkt

### Database

Alles staat in één PostgreSQL-database: accounts (`users`, `auth_sessions` in `app/util/Database.py`) en de
tabellen uit `app/util/store.py` (`works`, `loras`, `tasks`, `generations`, `conversations`, `node_services`,
`custom_models`, `platform_settings`). Elke rij met een `user_id` verwijst naar `users.id`. De afbeelding van een
werk staat in `PORTFOLIO_DIR/<user_id>/images/<id>.<ext>`.

`DELETE /auth/me` verwijdert het account met al zijn rijen (`ON DELETE CASCADE`), zijn map in `PORTFOLIO_DIR`,
en LoRA-bestanden die geen ander account nog gebruikt.

### De GPU-wachtrij

Alles wat een GPU nodig heeft wordt een taak in de tabel `tasks`: een LoRA trainen (`train`), een vraag aan de
sparringpartner (`chat`) of een taalmodel toevoegen (`chat_model`). `app/util/scheduler.py` draait als
achtergrondtaak in de backend en geeft per GPU-node **één taak tegelijk**: op volgorde van aanvragen, over alle
gebruikers heen, naar de eerste vrije node die de benodigde services draait (elke 60 s gecheckt met
`nodes.services()`). Vóór elke taak gaat de GPU leeg voor de andere services. Een vraag die je tijdens een
training stelt, wacht dus tot de training klaar is.

De stand staat in Postgres. Na een herstart volgt de scheduler een lopende training gewoon verder; een chatvraag
die bezig was, gaat terug in de wachtrij.

### LoRA trainen

`app/util/trainer.py`: de gekozen werken gaan met een caption (triggerwoord, titel, beschrijving, tags) als
dataset naar ai-toolkit. De node blijft bezet tot de LoRA in `LORA_DIR` staat en in `loras`. Trainen gebeurt op
het beeldmodel van de student (Instellingen) of anders `IMAGE_MODEL`. Een LoRA maakt later altijd beelden op zijn
eigen basismodel, ook na een modelwissel.

### Sparringpartner

`app/util/sparring.py`: een `chat`-taak beantwoordt de laatste vraag in een gesprek. Een chattaak heeft een node
nodig met Ollama én de beeldserver; het model wisselt zelf af met de beeldserver op dezelfde GPU.

- **Portfolio-analyse**: de backend geeft het model vooraf een analyse van elk werk (kleurpalet met Pillow +
  beeldbeschrijving), alsof het model `analyseer_portfolio` aanriep. Die analyse wordt één keer bewaard in
  `works.analysis`.
- **Tools** van het model: `genereer_beelden` (zelfde prompt en seed, één beeld per LoRA-sterkte tussen 0 en 2;
  0 = zonder LoRA) en `toon_beelden` (werken uit het portfolio naast elkaar).
- **Berichten** in `conversations.messages`: Ollama-berichten (`role`, `content`, `tool_calls`, `tool_name`) plus
  `attachments` (`[{kind: "work"|"generation", id, image, label}]`) en `meta` (tool, prompt, seed, sterktes,
  basismodel) voor de uitleg in de frontend.
- **Beelden** komen als `<uuid>.png` in de map van de portfolio-afbeeldingen. Per beeld bewaart `generations` de
  prompt, de seed, het basismodel, de LoRA-versie (sha256), de sterkte en het gesprek.

### Modellen kiezen en toevoegen

Alles staat in Instellingen in de frontend.

- **Taalmodel kiezen** (kolom `users.chat_model`): uit de Ollama-modellen op de nodes die `tools` én `vision`
  kunnen. Leeg = `CHAT_MODEL`. Staat het gekozen model niet (meer) op de node, dan antwoordt `CHAT_MODEL`.
- **Beeldmodel kiezen** (kolom `users.image_model`): uit `trainer.image_models()` (vast + zelf toegevoegd). Een
  keuze die niet meer bestaat telt als `IMAGE_MODEL`. Geldt voor beelden zonder LoRA en voor nieuwe trainingen.
- **Taalmodel toevoegen** (`app/util/models.py`): elke student kan het, daarna staat het voor iedereen in de
  lijst. Een `chat_model`-taak doet `ollama pull` op de node en verwijdert het weer als het geen `tools` +
  `vision` kan. Namen worden gecheckt tegen ollama.com (lijst een dag gecachet) en Hugging Face.
- **Beeldmodel toevoegen** (tabel `custom_models`, voor iedereen te zien en te bewerken): een Hugging Face
  diffusers-repo, gecheckt via `huggingface.co/api/models/<id>`. Per model: beeldmaat, stappen, guidance en
  negatieve prompt om te genereren, en de ai-toolkit-instellingen om te trainen (arch, scheduler, resoluties,
  steps, lr, rank). De vaste modellen (SD 1.5, Qwen-Image 2.1, Z-Image Turbo) kun je aanpassen en terugzetten,
  niet verwijderen.
- `CHAT_MODEL` ligt vast: geen eigen opties, niet te verwijderen. Wie een verwijderd model gekozen had, krijgt
  weer de standaard.

### GPU-nodes

Een node is een index in `INFERENCE_HOSTS`. Een node hoeft niet alle drie de services te draaien: weigert een host
de verbinding op een poort, dan draait die service daar niet. `nodes.services()` geeft per host welke services
antwoorden. Komt Ollama op een node online en mist `CHAT_MODEL` daar, dan downloadt de backend het.

| Module in `app/util/inference/` | Service | Poort | Waarvoor |
|--------|---------|-------|----------|
| `imagegen.py` | eigen inference-server (API key) | 8000 (`INFERENCE_PORT`) | Beelden genereren met LoRA's |
| `ollama.py` | Ollama (geen auth) | 11434 | Sparringpartner (taalmodel met tools) |
| `toolkit.py` | ai-toolkit | 8675 | LoRA's trainen |

LoRA trainen: `toolkit.create_dataset` → `train` → `job` (pollen tot status `completed`/`error`) →
`download_lora`. De LoRA komt in `LORA_DIR` en wordt bij `imagegen.generate` automatisch naar een node geüpload
als die hem nog niet heeft. `imagegen.delete_lora(sha)` verwijdert hem van alle nodes (AVG).

Op het lokale netwerk praat de backend gewoon HTTP met de IP's. Zet dan op elke node `STACK_BIND=0.0.0.0` in de
`.env` van de inference-stack, anders luisteren de poorten alleen op `127.0.0.1`. Let op: de API-sleutel en de
LoRA's gaan dan leesbaar over het netwerk, en Ollama en ai-toolkit hebben (deels) geen auth. Zet de poorten dus
alleen open voor de backend. Buiten het lokale netwerk: zet `https://` voor het adres en een proxy op elke node.

## Accounts en 2FA

In de frontend: account maken en inloggen op het inlogscherm, 2FA en account verwijderen in Instellingen →
Account. Zonder frontend kan het in Swagger op http://127.0.0.1:8080/docs:

1. `POST /auth/register` met bijvoorbeeld `{"username": "student_demo", "password": "EenTestWachtwoord123!"}`.
2. `POST /auth/login` met dezelfde gegevens; kopieer `access_token`.
3. Klik bovenaan op **Authorize**, plak alleen het token en bevestig. Nu werken ook alle `/api`-routes.

Gebruikersnamen zijn uniek en hoofdlettergevoelig: 3–50 letters, cijfers, punten, underscores of streepjes.
Wachtwoorden zijn 8–128 tekens en worden met scrypt gehasht. Tokens en herstelcodes staan alleen als SHA-256-hash
in de database. Accounts met een ander hashformaat kunnen niet inloggen.

### Tweestapsverificatie (2FA)

Optioneel per account, met tijdgebonden codes (TOTP) uit bijvoorbeeld Google of Microsoft Authenticator.
Aan- en uitzetten vraagt opnieuw je wachtwoord.

1. `POST /auth/2fa/setup` met `{"password"}` geeft een QR-code (PNG). Scan die met de app.
   `?format=json` geeft de gegevens om met de hand in te voeren.
2. Binnen 10 minuten: `POST /auth/2fa/confirm` met je wachtwoord en `code` uit de app (een string van zes
   cijfers, zodat een beginnul blijft).
3. Bewaar de acht `recovery_codes`: ze worden maar één keer getoond. Elke herstelcode werkt één keer in plaats van
   een appcode.
4. Alle oude sessies zijn nu ongeldig. Log opnieuw in met `"code"` erbij.

Uitzetten: `POST /auth/2fa/disable` met wachtwoord plus een verse appcode of een ongebruikte herstelcode. Ook dat
maakt alle sessies ongeldig.

- Een gebruikte appcode werkt niet nog een keer. Er is een marge van één tijdvak (30 s) voor klokverschil; zet de
  klok van telefoon en computer op automatisch.
- Na vijf mislukte pogingen is inloggen voor dat account vijf minuten geblokkeerd (teller in Postgres).
- De TOTP-sleutels zijn versleuteld met `MFA_ENCRYPTION_KEY`. Vervang die niet: bestaande 2FA-sleutels zijn dan
  niet meer te ontsleutelen. Bewaar een back-up. Een nieuwe sleutel maak je met:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Voor toegang buiten localhost is HTTPS nodig. De implementatie volgt de
[PyOTP-richtlijnen](https://pyauth.github.io/pyotp/) voor geheime sleutels, eenmalig gebruik en het beperken van
inlogpogingen.

## Tests

```bash
python -m pip install -r requirements-dev.txt
docker compose up -d db
python -m unittest discover -s tests -v
```

Eén bestand draaien: `python -m unittest tests.test_queue`.

- Zonder GPU en zonder database (nep-clients): `test_queue.py`, `test_gpu.py`, `test_sparring.py`,
  `test_library.py`, `test_default_model.py`.
- Met de Postgres uit `.env` (maken fictieve accounts aan en ruimen die op): `test_auth.py`, `test_mfa.py`,
  `test_conversations.py`, `test_model_settings.py`.
- `test_app.py` checkt dat alle startcommando's dezelfde app gebruiken.
