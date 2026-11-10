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
huidige gebruiker uit `app/util/users.py` (`current_user`). Er is nog geen login, dus
die geeft nu altijd de placeholder `testuser`; met login verandert alleen die functie.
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
