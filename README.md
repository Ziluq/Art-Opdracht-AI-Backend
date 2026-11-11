# Art-Opdracht-AI-Backend
Dit is de backend applicatie voor de Art opdracht van de Minor AI for society.

FastAPI-backend met clients voor de GPU-nodes (beeldgeneratie, chat en LoRA-training).

## Routes

| Route | Wat |
|-------|-----|
| `GET /api/portfolio` | Alle werken, nieuwste eerst |
| `POST /api/portfolio` | Werk uploaden (multipart: `title`, `image`, optioneel `medium`, `description`, `tags` herhaald) |
| `GET /api/portfolio/images/<bestand>` | De afbeelding van een werk |
| `DELETE /api/portfolio/<id>` | Werk en afbeelding verwijderen (`204`, of `404` als het werk niet bestaat) |
| `GET /api/tasks` | Jouw taken in de GPU-wachtrij: `kind` (`train`, `generate`, `chat`), `status` (`queued`, `running`, `done`, `error`), `queue_position` (0 = volgende), `progress`, `info`, `error`, `result` |
| `DELETE /api/tasks/<id>` | Wachtende taak annuleren, of een klare of mislukte uit de lijst halen (`409` als hij loopt) |
| `POST /api/trainings` | LoRA trainen: `{"name", "work_ids"}`, 3 tot 30 werken (JPG, PNG of WebP). Geeft een taak |
| `GET /api/loras` | Getrainde LoRA's |
| `PATCH /api/loras/<id>` | LoRA hernoemen: `{"name"}` |
| `DELETE /api/loras/<id>` | LoRA verwijderen (ook van de GPU-nodes) |
| `GET /api/generations` | Gemaakte beelden met `prompt`, `seed`, `base_model`, `lora_name` en `lora_sha256` |
| `POST /api/generations` | Beeld maken: `{"lora_id", "prompt", "seed"?}`. Geeft een taak; het klare beeld staat in `result.generation` |
| `DELETE /api/generations/<id>` | Gemaakt beeld verwijderen |
| `POST /api/chat` | Vraag aan de sparringpartner: `{"messages", "work_ids"?}` (max. 2 referentiewerken). Geeft een taak; het antwoord staat in `result.reply` |

De gegevens van een werk staan in SQLite (tabel `works`), de afbeelding in
`PORTFOLIO_DIR/<user_id>/images/<id>.<ext>`. Elke route ziet alleen de werken van de
huidige gebruiker uit `app/util/users.py` (`current_user`). De bestaande portfolio- en AI-routes gebruiken nog de placeholder `testuser`.
De account- en 2FA-routes zijn toegevoegd, maar de frontend en `current_user` zijn
nog niet aan de accountsessies gekoppeld.
### De GPU-wachtrij

Alles wat een GPU nodig heeft (een LoRA trainen, een beeld maken, een chatvraag) wordt een taak in de tabel
`tasks`. `app/util/scheduler.py` draait als achtergrondtaak in de backend en geeft per GPU-node **één taak
tegelijk**: op volgorde van aanvragen, over alle gebruikers heen, naar de eerste vrije node die de benodigde
service draait (`nodes.services()`, elke 60 s). Vóór elke taak gaat de GPU leeg voor de andere services. Een beeld
dat je tijdens een training aanvraagt, wacht dus tot de training klaar is.

De stand staat in SQLite. Na een herstart volgt de scheduler een lopende training gewoon verder; een beeld of
chatvraag die bezig was, gaat terug in de wachtrij. Draai de backend met één worker (Docker doet dat al).

- **Trainen** (`app/util/trainer.py`): de gekozen werken gaan met een caption (triggerwoord, titel, beschrijving,
  tags) als dataset naar ai-toolkit. De node blijft bezet tot de LoRA in `LORA_DIR` staat en in `loras`.
  Basismodel en instellingen staan bovenin `trainer.py` (nu `Qwen/Qwen-Image-2.1`, 1000 stappen, quantized voor 24 GB).
- **Beelden**: komen als `<uuid>.png` in de map van de portfolio-afbeeldingen. Per beeld bewaart `generations` de
  prompt, de seed, het basismodel en de LoRA-versie (sha256).
- **Chat**: Ollama met `CHAT_MODEL` uit `scheduler.py` (nu `qwen3:8b`). Pull het model eerst op de node:
  `ollama pull qwen3:8b`.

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
| `DB_PATH` | SQLite-database (standaard `data/app.db`) |

## Folders

/app voor de applicatie (`app/__init__.py` maakt de FastAPI-app)
/app/util voor dingen zoals de database handler en de api handler
/app/util/inference voor de clients van de GPU-nodes
/app/util/litesqldb.py: lichte SQLite-opslag voor portfolio-werken, LoRA's (tabel uit de
inference-docs), services per host (`nodes.services()` schrijft die weg) en trainingsjobs.
Alles wat van iemand is heeft een `user_id`; `get_lora` en `delete_lora` vragen die mee,
zodat niemand andermans LoRA kan gebruiken.
Staat los van de permanente `db.py` uit een andere branch; later samenvoegen.
/app/routes voor alle routes met de front end.
/FrontEnd voor de ArtLab-frontend (React + Vite, eigen Dockerfile, zie `FrontEnd/README.md`).

## Docker

Backend en frontend draaien elk in een eigen container:

```bash
cp .env.example .env   # invullen
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend: http://localhost:8000/docs

`data/` wordt als volume gemount, niet in de image gebakken.

## GPU-nodes

Een node is een index in `INFERENCE_HOSTS`. Een node hoeft niet alle drie de services
te draaien: weigert een host de verbinding op een poort, dan draait die service daar
niet en slaan de clients hem over. Elke client heeft een `pick_node()` die een
geschikte node met zijn service kiest; nodes die trainen worden overgeslagen.
`nodes.services()` geeft per host welke services antwoorden.

| Module | Service | Poort | Waarvoor |
|--------|---------|-------|----------|
| `imagegen.py` | eigen inference-server (API key) | 8000 | Beelden genereren met LoRA's |
| `ollama.py` | Ollama (geen auth) | 11434 | Chat-assistent en sparringpartner |
| `toolkit.py` | ai-toolkit | 8675 | LoRA's trainen |

Op het lokale netwerk praat de backend gewoon HTTP met de IP's. Zet dan op elke
node `STACK_BIND=0.0.0.0` in de `.env` van de inference-stack, anders luisteren de
poorten alleen op `127.0.0.1`. Let op: de API-sleutel en de LoRA's gaan dan leesbaar
over het netwerk, en Ollama en ai-toolkit hebben (deels) geen auth. Zet de poorten
dus alleen open voor de backend. Buiten het lokale netwerk: zet `https://` voor het
adres en een proxy op elke node.

Voorbeeld:

```python
from app.util.inference import imagegen, ollama

node = await imagegen.pick_node(model, loras=[sha])
pngs = await imagegen.generate(node, model, "a cat", loras=[(sha, 1.0)])

node = await ollama.pick_node("llama3")
answer = await ollama.chat(node, "llama3", [{"role": "user", "content": "Hoi"}])
```

LoRA trainen: `create_dataset` -> `train` -> `job` (pollen tot status
`completed`/`error`) -> `download_lora`. De LoRA komt in `LORA_DIR` en wordt bij
`generate` automatisch naar een node geüpload als die hem nog niet heeft.
`imagegen.delete_lora(sha)` verwijdert hem van alle nodes (AVG).

## Run locally

```bash
uvicorn app:app --reload --env-file .env
```

The server runs at http://127.0.0.1:8000. Interactive API documentation is
available at http://127.0.0.1:8000/docs and http://127.0.0.1:8000/redoc.
The root URL returns 404; the routes live under `/api`.

Backend en frontend samen starten (zonder Docker): `python run.py`.


## Accounts en tweestapsverificatie

De authenticatieroutes draaien in dezelfde app als de portfolio- en AI-routes.
Start met `uvicorn app:app --reload` of via `python run.py`.
`main:app` blijft als compatibele verwijzing beschikbaar.
Accounts en sessies staan in PostgreSQL; portfolio en wachtrij blijven in SQLite.
De invoermodellen staan in `app/schemas/auth.py`.

## Accounts testen in Swagger

Start PostgreSQL in Docker en zet `DATABASE_URL` in `.env` in deze backendmap.
De bestaande URL met `postgresql+psycopg://` wordt ondersteund. Bij het starten
worden ontbrekende tabellen `users` en `auth_sessions` aangemaakt; bestaande
gebruikers blijven behouden. De databaselogica staat in `app/util/Database.py`.

1. Start via **Schoolproject: FastAPI** in VS Code (F5), of met het commando hierboven.
2. Open http://127.0.0.1:8000/docs.
3. Gebruik `POST /auth/register` met bijvoorbeeld
   `{"username": "student_demo", "password": "EenTestWachtwoord123!"}`.
4. Gebruik `POST /auth/login` met dezelfde gegevens en kopieer `access_token`.
5. Klik bovenaan op **Authorize**, plak alleen het token en bevestig.
6. `GET /auth/me` toont je eigen account. `DELETE /auth/me` verwijdert je eigen
   account en alle bijbehorende sessies. Deze verwijdering is definitief.

Gebruikersnamen zijn uniek en hoofdlettergevoelig, bevatten 3–50 letters,
cijfers, punten, underscores of streepjes. Wachtwoorden bevatten 8–128 tekens
en worden met scrypt gehasht. Tokens zijn één uur geldig en worden alleen
als SHA-256-hash opgeslagen. Bestaande accounts met een ander hashformaat
kunnen met deze implementatie niet inloggen; bestaande hashes worden niet aangepast.

## Integratietest

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

De test gebruikt de database uit `.env`, maakt twee fictieve accounts aan en
ruimt die op. Hij controleert registreren, dubbele namen, verkeerd wachtwoord,
tokenverval en dat een account alleen zichzelf kan verwijderen.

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

## Code opmaken en controleren

Installeer eerst `requirements-dev.txt`. De formatter en linter gebruiken
`pyproject.toml` voor consistente opmaak en Python 3.10-compatibiliteit.

```bash
python -m ruff format app main.py tests
python -m ruff check app main.py tests
```
