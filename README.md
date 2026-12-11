# Art-Opdracht-AI-Backend
Dit is de backend applicatie voor de Art opdracht van de Minor AI for society.

FastAPI-backend met clients voor de GPU-nodes (beeldgeneratie, chat en LoRA-training).

## Routes

| Route | Wat |
|-------|-----|
| `GET /api/portfolio` | Alle werken, nieuwste eerst |
| `POST /api/portfolio` | Werk uploaden (multipart: `image`, optioneel `title` (standaard de bestandsnaam), `medium`, `description`, `tags` herhaald). Eén bestand per aanvraag; de frontend stuurt er veel na elkaar |
| `GET /api/portfolio/images/<bestand>` | De afbeelding van een werk |
| `DELETE /api/portfolio/<id>` | Werk en afbeelding verwijderen (`204`, of `404` als het werk niet bestaat) |
| `GET /api/tasks` | Jouw taken in de GPU-wachtrij: `kind` (`train`, `chat`), `status` (`queued`, `running`, `done`, `error`), `queue_position` (0 = volgende), `progress`, `info`, `error`, `result` |
| `DELETE /api/tasks/<id>` | Wachtende taak annuleren, of een klare of mislukte uit de lijst halen (`409` als hij loopt) |
| `POST /api/trainings` | LoRA trainen: `{"name", "work_ids"}`, 3 tot 30 werken (JPG, PNG of WebP). Geeft een taak |
| `GET /api/loras` | Getrainde LoRA's |
| `PATCH /api/loras/<id>` | LoRA hernoemen: `{"name"}` |
| `DELETE /api/loras/<id>` | LoRA verwijderen (ook van de GPU-nodes). Gesprekken met deze LoRA gaan door zonder LoRA |
| `GET /api/conversations` | Jouw gesprekken met de sparringpartner (`id`, `title`, `lora_id`, `updated_at`), nieuwste eerst |
| `POST /api/conversations` | Nieuw gesprek: `{"lora_id"?}` (`null` = zonder LoRA). `201` |
| `GET /api/conversations/<id>` | Gesprek met `messages` (zie hieronder). Andermans gesprek geeft `404` |
| `POST /api/conversations/<id>/messages` | Vraag stellen: `{"content"}`. Zet het bericht in het gesprek en geeft een `chat`-taak (`202`); `409` als er al een antwoord loopt |
| `POST /api/conversations/<id>/retry` | Opnieuw antwoorden op de laatste vraag (na een fout), zonder hem dubbel op te slaan. `202`, of `409` |
| `DELETE /api/conversations/<id>` | Gesprek verwijderen, met de beelden die erin gemaakt zijn (`204`) |

Alle `/api`-routes vragen een sessietoken: `Authorization: Bearer <token>` uit `POST /auth/login`
(geldig tot 1 uur na het laatste gebruik). Zonder geldig token geeft de route `401`. Alleen `GET /api/portfolio/images/<bestand>`
accepteert het token ook als `?token=`, omdat een `<img>` geen header kan sturen.

Alles staat in één PostgreSQL-database: accounts (`users`, `auth_sessions`) en de tabellen uit
`app/util/store.py` (`works`, `loras`, `tasks`, `generations`, `conversations`, `node_services`). Elke rij met een
`user_id` verwijst naar `users.id`. De afbeelding van een werk staat in
`PORTFOLIO_DIR/<user_id>/images/<id>.<ext>`. Elke route ziet alleen de gegevens van de ingelogde
gebruiker (`current_user` in `app/util/users.py`).

`DELETE /auth/me` verwijdert het account met al zijn rijen (`ON DELETE CASCADE`), zijn map in
`PORTFOLIO_DIR`, en LoRA-bestanden die geen ander account nog gebruikt.
### De GPU-wachtrij

Alles wat een GPU nodig heeft (een LoRA trainen, een vraag aan de sparringpartner) wordt een taak in de tabel
`tasks`. `app/util/scheduler.py` draait als achtergrondtaak in de backend en geeft per GPU-node **één taak
tegelijk**: op volgorde van aanvragen, over alle gebruikers heen, naar de eerste vrije node die de benodigde
service draait (`nodes.services()`, elke 60 s). Vóór elke taak gaat de GPU leeg voor de andere services. Een beeld
of vraag die je tijdens een training stelt, wacht dus tot de training klaar is.

De stand staat in Postgres. Na een herstart volgt de scheduler een lopende training gewoon verder; een
chatvraag die bezig was, gaat terug in de wachtrij. Draai de backend met één worker (Docker doet dat al).

- **Trainen** (`app/util/trainer.py`): de gekozen werken gaan met een caption (triggerwoord, titel, beschrijving,
  tags) als dataset naar ai-toolkit. De node blijft bezet tot de LoRA in `LORA_DIR` staat en in `loras`.
  Trainen gebeurt op het beeldmodel van de student (Instellingen) of anders `IMAGE_MODEL`. Vaste beeldmodellen staan
  in `trainer.IMAGE_MODELS` (SD 1.5, Qwen-Image-2.1 en Z-Image Turbo; aan te passen en terug te zetten naar de standaard, niet te
  verwijderen); studenten voegen er zelf
  bij (tabel `custom_models`, zie Modelinstellingen). Per model: beeldmaat, stappen, guidance en negatieve prompt om
  te genereren, en de ai-toolkit-instellingen om te trainen (arch, scheduler, resoluties, steps, lr, rank).
- **Sparringpartner** (`app/util/sparring.py`): een `chat`-taak beantwoordt de laatste vraag in een gesprek.
  Het taalmodel (`CHAT_MODEL`, standaard `qwen3-vl:8b`: ziet beelden en roept tools aan) krijgt drie tools:
  `analyseer_portfolio` (kleurpalet met Pillow + beeldbeschrijving per werk, één keer bewaard in `works.analysis`),
  `genereer_beelden` (zelfde prompt en seed, één beeld per LoRA-sterkte 0..2; 0 = zonder LoRA) en `toon_beelden`
  (werken uit het portfolio naast elkaar). Het model wisselt zelf af met de beeldserver op dezelfde GPU.
  Pull het model eerst op de node: `ollama pull qwen3-vl:8b`. Een chattaak heeft een node nodig met Ollama én de
  beeldserver.
- **Modelkeuze** (`GET/PUT /api/settings`, kolom `users.chat_model`): de student kiest in Instellingen uit de
  Ollama-modellen op de nodes die `tools` én `vision` kunnen. Leeg = `CHAT_MODEL`. Staat het gekozen model niet
  (meer) op de node, dan antwoordt `CHAT_MODEL`.
  Beeldmodel (kolom `users.image_model`): kiezen uit `trainer.image_models()` (vast + zelf toegevoegd); een keuze
  die niet meer bestaat telt als `IMAGE_MODEL`. Geldt voor beelden zonder LoRA en nieuwe trainingen; een LoRA maakt beelden op zijn eigen
  basismodel.
- **Modelinstellingen** (Instellingen, pop-up "Taalmodel/Beeldmodel kiezen"; tabel `custom_models`, voor iedereen
  te zien en te bewerken): `POST /api/settings/image-models` voegt een Hugging Face diffusers-repo toe (gecheckt via
  `huggingface.co/api/models/<id>`), `PUT`/`DELETE /api/settings/image-models/<id>` bewerken of verwijderen (niet
  de vaste, niet als er LoRA's op staan). `PUT /api/settings/chat-models/<naam>/options` zet Ollama-opties
  (temperature, top_p, top_k, repeat_penalty, num_ctx), `DELETE /api/settings/chat-models/<naam>` haalt het model
  van de nodes. `CHAT_MODEL` ligt vast. Wie een verwijderd model gekozen had, krijgt weer de standaard.
- **Taalmodel toevoegen** (`POST /api/settings/chat-models`, `app/util/models.py`): elke student kan het, daarna
  staat het voor iedereen in de lijst. Een taak `chat_model` in de wachtrij doet `ollama pull` op de node (en
  verwijdert het weer als het geen `tools` + `vision` kan). Zoeken kan in `GET /api/settings/chat-catalog`: de
  modellen met `vision` + `tools` van ollama.com/search, een dag gecachet in het geheugen (`ollama.library()`).
- **GPU-servers** (`GET /api/servers`): per host de laatste servicecheck van de scheduler, de taak die er loopt en de
  gedownloade taal- en beeldmodellen. Staat in Instellingen, voor iedereen.
- **Berichten** in `conversations.messages`: Ollama-berichten (`role`, `content`, `tool_calls`, `tool_name`) plus
  `attachments` (`[{kind: "work"|"generation", id, image, label}]`) en `meta` (tool, prompt, seed, sterktes,
  basismodel) voor de uitleg in de frontend.
- **Beelden**: komen als `<uuid>.png` in de map van de portfolio-afbeeldingen. Per beeld bewaart `generations` de
  prompt, de seed, het basismodel, de LoRA-versie (sha256), de sterkte en het gesprek.

## Setup

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows, activate the environment with `.venv\Scripts\activate`.

Vul daarna `.env` in:

| Variabele | Betekenis |
|-----------|-----------|
| `INFERENCE_HOSTS` | Komma-gescheiden, per GPU-node een IP (http) of adres met scheme (`https://node1.example.nl`) |
| `INFERENCE_API_KEY` | `API_KEY` van de inference-server |
| `TOOLKIT_AUTH` | `AI_TOOLKIT_AUTH` van ai-toolkit |
| `LORA_DIR` | Map waar LoRA's als `<sha256>.safetensors` staan (standaard `data/loras`) |
| `PORTFOLIO_DIR` | Map voor de afbeeldingen van portfolio-uploads (standaard `data/portfolio`) |
| `POSTGRES_PASSWORD` | Wachtwoord van de Postgres-container (geen `@ : /`, het staat ook in een URL) |
| `DATABASE_URL` | Postgres voor een backend buiten Docker, bv. `postgresql://art_ai:<wachtwoord>@127.0.0.1:5432/art_ai` |
| `MFA_ENCRYPTION_KEY` | Fernet-sleutel voor 2FA-geheimen; eenmalig maken, daarna niet meer wijzigen |
| `CHAT_MODEL` | Standaard Ollama-model van de sparringpartner (standaard `qwen3-vl:8b`). Moet tools en beelden ondersteunen. Een student kan in Instellingen een ander geschikt model kiezen |
| `INFERENCE_PORT` | Poort van de beeldserver op de nodes (standaard 8000). De backend zelf draait op 8080, dus op één machine botst niets |
| `IMAGE_MODEL` | Het standaard-beeldmodel (een student kan in Instellingen een ander kiezen): `stable-diffusion-v1-5/stable-diffusion-v1-5` (standaard, 512x512), `Qwen/Qwen-Image-2.1` (1024x1024, 24 GB GPU) of `Tongyi-MAI/Z-Image-Turbo` (1024x1024, 9 stappen, guidance 0, past op 16 GB). Moet in `trainer.IMAGE_MODELS` staan, anders start de backend niet. Een LoRA van vóór een modelwissel blijft op zijn eigen basismodel genereren |

**Alles op één machine (getest met een RX 7800 XT, 16 GB):** de GPU-stack uit de inference-repo met
`docker compose -f compose.amd.yaml --profile wsl up -d`, dan hier `docker compose up -d --build` met
`INFERENCE_HOSTS=host.docker.internal` (op Linux ook `extra_hosts: ["host.docker.internal:host-gateway"]` bij `backend`). Kleinste chatmodel dat de tools echt aanroept:
`qwen3-vl:4b-instruct` (de 2b-modellen antwoorden zonder tools en verzinnen werktitels).

## Folders

/app voor de applicatie (`app/__init__.py` maakt de FastAPI-app)
/app/util voor dingen zoals de database handler en de api handler
/app/util/inference voor de clients van de GPU-nodes
/app/util/Database.py: accounts, sessies en 2FA in Postgres.
/app/util/store.py: portfolio-werken, LoRA's, de takenwachtrij, gemaakte beelden en services per host,
in dezelfde Postgres-database. Alles wat van iemand is heeft een `user_id`; functies die één rij lezen
of verwijderen vragen die mee, zodat niemand bij andermans gegevens kan.
/app/util/users.py: `current_user` haalt de gebruiker uit het Bearer-token.
/app/routes voor alle routes met de front end.
/FrontEnd voor de ArtLab-frontend (React + Vite, eigen Dockerfile, zie `FrontEnd/README.md`).

## Docker

Postgres, backend en frontend draaien elk in een eigen container:

```bash
cp .env.example .env   # invullen
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend: http://localhost:8080/docs

`data/` wordt als volume gemount, niet in de image gebakken. De database staat in het Docker-volume
`pgdata` en is vanaf deze machine bereikbaar op `127.0.0.1:5432` (voor een backend of tests buiten
Docker). Compose zet zelf `DATABASE_URL` naar de `db`-container; die uit `.env` geldt alleen buiten Docker.

Alleen Postgres starten, backend lokaal draaien: `docker compose up -d db`.

**Op een andere machine, zonder broncode:** bouw en push de images hier met `docker login` en `push.bat`
(`jsimons/art-ai-backend` en `jsimons/art-ai-frontend`). Zet op de andere machine alleen
`docker-compose.yml` en een ingevulde `.env` in een map, dan:

```bash
docker compose pull
docker compose up -d
```

Na een wijziging: hier opnieuw `push.bat`, daar weer `pull` en `up -d`. Let op: images op Docker Hub zijn
standaard openbaar, met de broncode van de backend erin (geen `.env`, die staat in `.dockerignore`).

De frontend toont eerst een inlogscherm (inloggen of account maken). Tweestapsverificatie aanzetten
kan nu via http://localhost:8080/docs (`/auth/2fa/setup` en `/auth/2fa/confirm`).

## GPU-nodes

Een node is een index in `INFERENCE_HOSTS`. Een node hoeft niet alle drie de services
te draaien: weigert een host de verbinding op een poort, dan draait die service daar
niet. `nodes.services()` geeft per host welke services antwoorden. De scheduler
(`app/util/scheduler.py`) geeft elke vrije node met de juiste services de oudste
wachtende taak; per node draait er één taak tegelijk.

| Module | Service | Poort | Waarvoor |
|--------|---------|-------|----------|
| `imagegen.py` | eigen inference-server (API key) | 8000 | Beelden genereren met LoRA's |
| `ollama.py` | Ollama (geen auth) | 11434 | Sparringpartner (taalmodel met tools) |
| `toolkit.py` | ai-toolkit | 8675 | LoRA's trainen |

Op het lokale netwerk praat de backend gewoon HTTP met de IP's. Zet dan op elke
node `STACK_BIND=0.0.0.0` in de `.env` van de inference-stack, anders luisteren de
poorten alleen op `127.0.0.1`. Let op: de API-sleutel en de LoRA's gaan dan leesbaar
over het netwerk, en Ollama en ai-toolkit hebben (deels) geen auth. Zet de poorten
dus alleen open voor de backend. Buiten het lokale netwerk: zet `https://` voor het
adres en een proxy op elke node.

LoRA trainen: `create_dataset` -> `train` -> `job` (pollen tot status
`completed`/`error`) -> `download_lora`. De LoRA komt in `LORA_DIR` en wordt bij
`generate` automatisch naar een node geüpload als die hem nog niet heeft.
`imagegen.delete_lora(sha)` verwijdert hem van alle nodes (AVG).

## Run locally

```bash
uvicorn app:app --reload --port 8080 --env-file .env
```

The server runs at http://127.0.0.1:8080. Interactive API documentation is
available at http://127.0.0.1:8080/docs and http://127.0.0.1:8080/redoc.
The root URL returns 404; the routes live under `/api`.

Backend en frontend samen starten (zonder Docker): `python run.py`.


## Accounts en tweestapsverificatie

De authenticatieroutes draaien in dezelfde app als de portfolio- en AI-routes.
Start met `uvicorn app:app --reload --port 8080` of via `python run.py`.
`main:app` blijft als compatibele verwijzing beschikbaar.
Accounts, sessies, portfolio en wachtrij staan samen in PostgreSQL.
De invoermodellen staan in `app/schemas/auth.py`.

## Accounts testen in Swagger

Start PostgreSQL met `docker compose up -d db` en zet `DATABASE_URL` in `.env` in deze backendmap.
De bestaande URL met `postgresql+psycopg://` wordt ondersteund. Bij het starten
worden ontbrekende tabellen aangemaakt (`users` en `auth_sessions`, daarna die uit `app/util/store.py`);
bestaande gegevens blijven behouden. De databaselogica staat in `app/util/Database.py`.

1. Start via **Schoolproject: FastAPI** in VS Code (F5), of met het commando hierboven.
2. Open http://127.0.0.1:8080/docs.
3. Gebruik `POST /auth/register` met bijvoorbeeld
   `{"username": "student_demo", "password": "EenTestWachtwoord123!"}`.
4. Gebruik `POST /auth/login` met dezelfde gegevens en kopieer `access_token`.
5. Klik bovenaan op **Authorize**, plak alleen het token en bevestig.
6. `GET /auth/me` toont je eigen account. `DELETE /auth/me` verwijdert je eigen
   account met alle sessies, werken, LoRA's, taken en beelden. Deze verwijdering is definitief.
7. Met hetzelfde token werken nu ook alle `/api`-routes.

Gebruikersnamen zijn uniek en hoofdlettergevoelig, bevatten 3–50 letters,
cijfers, punten, underscores of streepjes. Wachtwoorden bevatten 8–128 tekens
en worden met scrypt gehasht. Tokens zijn geldig tot een uur na het laatste gebruik en worden alleen
als SHA-256-hash opgeslagen. Bestaande accounts met een ander hashformaat
kunnen met deze implementatie niet inloggen; bestaande hashes worden niet aangepast.

## Integratietest

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

De test gebruikt de database uit `.env`, maakt twee fictieve accounts aan en
ruimt die op. Hij controleert registreren, dubbele namen, verkeerd wachtwoord,
tokenverval en dat een account alleen zichzelf kan verwijderen. `tests/test_store.py` controleert
dat werken, taken en LoRA's bij het ingelogde account horen, dat `/api` zonder token `401` geeft,
en dat een verwijderd account al zijn rijen meeneemt.

Let op: `.gitignore` negeert `tests/`; voeg een nieuw testbestand toe met `git add -f`.

## Tweestapsverificatie met je telefoon

2FA is optioneel per account; bestaande accounts blijven werken. De backend
gebruikt tijdgebonden codes (TOTP), bijvoorbeeld met Google Authenticator of
Microsoft Authenticator. Instellen en uitschakelen vereist opnieuw je wachtwoord.

1. Log in via `/auth/login` en plak het token bij **Authorize** in Swagger.
2. Roep `POST /auth/2fa/setup` aan met `{"password": "jouw wachtwoord"}`.
   Laat de parameter `format` op `qr` staan. De response is een PNG-afbeelding
   die Swagger onder **Response body** toont of als download aanbiedt.
3. Open Microsoft Authenticator op je telefoon, kies **+ → Ander account**
   en scan de QR-code op je computerscherm. Als Swagger een download aanbiedt,
   open de PNG op je computer en scan die. De afbeelding wordt lokaal gegenereerd.
   De optie `format=json` blijft beschikbaar voor handmatige invoer.
4. Roep binnen 10 minuten `POST /auth/2fa/confirm` aan met je wachtwoord en
   `code` uit de app (een string met zes cijfers, zodat een beginnul behouden blijft).
5. Bewaar de acht ontvangen `recovery_codes` veilig; ze worden maar één keer
   getoond. Elke herstelcode kan één keer worden gebruikt in plaats van een appcode.
6. Alle oude sessies zijn nu ongeldig. Wacht op de volgende code in de app en
   log opnieuw in via `/auth/login`:

```json
{
  "username": "student_demo",
  "password": "EenTestWachtwoord123!",
  "code": "123456"
}
```

`123456` is slechts een voorbeeld; gebruik de actuele code op je telefoon.
Een gebruikte appcode kan niet opnieuw worden gebruikt. Er is een marge van
één tijdvak (30 seconden) voor klokverschillen. Zet de klok van je telefoon
en computer op automatisch. `/auth/me` toont de status in `mfa_enabled`.

Uitschakelen kan via `POST /auth/2fa/disable` met wachtwoord plus een verse
appcode of een ongebruikte herstelcode. Dit maakt ook alle sessies ongeldig.
Na vijf mislukte pogingen wordt authenticatie voor dat account vijf minuten
geblokkeerd; deze teller wordt in PostgreSQL bewaard.

De TOTP-sleutels zijn versleuteld met `MFA_ENCRYPTION_KEY` uit `.env`.
Deze sleutel is lokaal aangemaakt. Bewaar een veilige back-up en vervang hem
niet zomaar: bestaande 2FA-sleutels kunnen dan niet meer worden ontsleuteld.
Op een nieuwe installatie genereer je één sleutel met:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Voeg de uitvoer toe als `MFA_ENCRYPTION_KEY=...` in je lokale `.env`.
Voor toegang buiten localhost is HTTPS nodig. De implementatie volgt de
[PyOTP-richtlijnen](https://pyauth.github.io/pyotp/) voor geheime sleutels,
eenmalig gebruik en het beperken van inlogpogingen.

