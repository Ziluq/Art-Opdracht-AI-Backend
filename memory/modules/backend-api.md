# Backend API en GPU-wachtrij

## Where things live
- `app/routes/portfolio.py` — werken; `user_dir(user_id)` = `PORTFOLIO_DIR/<users.id>`; `image_extension()`.
- `app/routes/ai.py` — `/api/tasks`, `/api/trainings`, `/api/loras`, `/api/settings` (taalmodel), `/api/conversations*` (zie sparring.md);
  `drop_lora_file(sha)` haalt een LoRA-bestand weg uit `LORA_DIR` en van de nodes.
- `app/util/scheduler.py` — één taak per GPU-node; `SERVICE` (chat = ollama + imagegen, train = toolkit,
  chat_model = ollama, image_model = imagegen; die twee in `app/util/models.py`),
  `RUN` (chat -> `sparring.run`), `recover()`, `tick()`, `run()`.
- `app/util/trainer.py` — LoRA-training via ai-toolkit.
- `app/util/inference/` — clients: `imagegen.py`, `ollama.py`, `toolkit.py`, `nodes.py`.

## How it fits together
Routes zetten taken in `store.tasks`; de scheduler (achtergrondtaak uit de lifespan) claimt ze per node.
Afbeeldingen (uploads en gemaakte beelden) staan in `PORTFOLIO_DIR/<user_id>/images/`; de URL in de
database is `/api/portfolio/images/<naam>`.

_Last updated: 2026-11-25, beeld- en chatroutes vervangen door gesprekken._

- Env voor kleine GPU's: `INFERENCE_PORT` (imagegen.PORT), `IMAGE_MODEL`/`IMAGE_SIZE`/`IMAGE_STEPS` (trainer.BASE_MODEL,
  GENERATE). Trainen ook op `IMAGE_MODEL`: instellingen per model in `trainer.TRAIN` (V16), onbekend model = 503. Lokale Docker-test: `INFERENCE_HOSTS=host.docker.internal`.
