# Backend API en GPU-wachtrij

## Where things live
- `app/routes/portfolio.py` — werken; `user_dir(user_id)` = `PORTFOLIO_DIR/<users.id>`; `image_extension()`.
- `app/routes/ai.py` — `/api/tasks`, `/api/trainings`, `/api/loras`, `/api/generations`, `/api/chat`;
  `drop_lora_file(sha)` haalt een LoRA-bestand weg uit `LORA_DIR` en van de nodes.
- `app/util/scheduler.py` — één taak per GPU-node; `recover()`, `tick()`, `run()`.
- `app/util/trainer.py` — LoRA-training via ai-toolkit.
- `app/util/inference/` — clients: `imagegen.py`, `ollama.py`, `toolkit.py`, `nodes.py`.

## How it fits together
Routes zetten taken in `store.tasks`; de scheduler (achtergrondtaak uit de lifespan) claimt ze per node.
Afbeeldingen (uploads en gemaakte beelden) staan in `PORTFOLIO_DIR/<user_id>/images/`; de URL in de
database is `/api/portfolio/images/<naam>`.

_Last updated: 2026-11-17._
