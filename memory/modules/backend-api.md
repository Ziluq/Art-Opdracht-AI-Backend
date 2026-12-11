# Backend API en GPU-wachtrij

## Where things live
- `app/routes/portfolio.py` — werken; `user_dir(user_id)` = `PORTFOLIO_DIR/<users.id>`; `image_extension()`.
- `app/routes/ai.py` — `/api/tasks`, `/api/trainings`, `/api/loras`, `/api/settings` (taalmodel), `/api/conversations*` (zie sparring.md);
  `drop_lora_file(sha)` haalt een LoRA-bestand weg uit `LORA_DIR` en van de nodes.
- `app/util/scheduler.py` — één taak per GPU-node; `SERVICE` (chat = ollama + imagegen, train = toolkit,
  chat_model = ollama, in `app/util/models.py`),
  `RUN` (chat -> `sparring.run`), `recover()`, `tick()`, `run()`.
- `app/util/trainer.py` — LoRA-training via ai-toolkit.
- `app/util/inference/` — clients: `imagegen.py`, `ollama.py`, `toolkit.py`, `nodes.py`.

## How it fits together
Routes zetten taken in `store.tasks`; de scheduler (achtergrondtaak uit de lifespan) claimt ze per node.
Afbeeldingen (uploads en gemaakte beelden) staan in `PORTFOLIO_DIR/<user_id>/images/`; de URL in de
database is `/api/portfolio/images/<naam>`.

_Last updated: 2026-11-25, beeld- en chatroutes vervangen door gesprekken._

- Env voor kleine GPU's: `INFERENCE_PORT` (imagegen.PORT), `IMAGE_MODEL` (trainer.BASE_MODEL, moet in
  `trainer.IMAGE_MODELS` staan; maat/stappen/train-instellingen per model staan daar, V20).
- `GET /api/servers` (V20): per host `store.services()` + lopende taak + `ollama.models`/`imagegen.models` (alleen als
  die service aan stond, `wait_for` 10 s; de httpx-clients hebben time-outs tot 300 s). Lokale Docker-test: `INFERENCE_HOSTS=host.docker.internal`.

- V34: `tests/test_queue.py` test `tick`/`recover` met een nep-store; `tests/test_gpu.py` de node-time-out van
  `_gather` en het streamen van `toolkit.create_dataset`. Er is geen `pick_node` meer: de scheduler kiest de node.
  `prune_tasks` haalt ook `error`-taken weg na een dag. `tests/` staat niet meer in `.gitignore`.

- V35: backend luistert op **8080** (Dockerfile, compose, nginx, vite, run.py); 8000 blijft voor de inference-server.
  Op één machine: `INFERENCE_HOSTS=host.docker.internal`, op Linux plus `extra_hosts: host-gateway`.
  `INFERENCE_PORT` geldt voor alle nodes; een host met eigen poort (`ip:9000`) kan niet, de clients plakken de poort erachter.
- Routes opsommen (bv. README-check): `app.routes` toont alleen `_IncludedRouter`-objecten (nieuwe FastAPI);
  gebruik `app.openapi()["paths"]`. De README heeft een routetabel per onderwerp; houd die gelijk aan de code.
