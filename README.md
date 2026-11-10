# Art-Opdracht-AI-Backend
Dit is de backend applicatie voor de Art opdracht van de Minor AI for society.

FastAPI-backend met clients voor de GPU-nodes (beeldgeneratie, chat en LoRA-training).

## Routes

| Route | Wat |
|-------|-----|
| `GET /api/portfolio` | Alle werken, nieuwste eerst |
| `POST /api/portfolio` | Werk uploaden (multipart: `title`, `medium`, `image`, optioneel `description`, `tags` herhaald) |
| `GET /api/portfolio/images/<bestand>` | De afbeelding van een werk |

Elke gebruiker krijgt een eigen map: `PORTFOLIO_DIR/<user_id>/<id>.json` +
`images/<id>.<ext>`. Er is nog geen login, dus alles komt in de map `test`.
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
| `INFERENCE_HOSTS` | Komma-gescheiden IP's van alle GPU-nodes |
| `INFERENCE_API_KEY` | `API_KEY` van de inference-server |
| `INFERENCE_CERT` | Alle node-certs in één bestand: `cat node1.pem node2.pem > certs/nodes.pem` |
| `TOOLKIT_AUTH` | `AI_TOOLKIT_AUTH` van ai-toolkit |
| `LORA_DIR` | Map waar LoRA's als `<sha256>.safetensors` staan (standaard `data/loras`) |
| `PORTFOLIO_DIR` | Map voor portfolio-uploads (standaard `data/portfolio`) |

## Folders

/app voor de applicatie (`app/__init__.py` maakt de FastAPI-app)
/app/util voor dingen zoals de database handler en de api handler
/app/util/inference voor de clients van de GPU-nodes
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

`certs/` en `data/` worden als volume gemount, niet in de image gebakken.

## GPU-nodes

Elke node in `INFERENCE_HOSTS` draait drie services. Elke client heeft een
`pick_node()` die een geschikte node kiest; nodes die trainen worden overgeslagen.

| Module | Service | Poort | Waarvoor |
|--------|---------|-------|----------|
| `imagegen.py` | eigen inference-server (https, API key) | 8000 | Beelden genereren met LoRA's |
| `ollama.py` | Ollama (http, geen auth) | 11434 | Chat-assistent en sparringpartner |
| `toolkit.py` | ai-toolkit (http) | 8675 | LoRA's trainen |

Ollama en ai-toolkit hebben geen TLS en (deels) geen auth: poort 11434 en 8675
mogen alleen open zijn voor de backend (firewall/VPN).

Voorbeeld:

```python
from app.util.inference import imagegen, ollama

host = await imagegen.pick_node(model)
pngs = await imagegen.generate(host, model, "a cat", loras=[(sha, 1.0)])

host = await ollama.pick_node("llama3")
answer = await ollama.chat(host, "llama3", [{"role": "user", "content": "Hoi"}])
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
