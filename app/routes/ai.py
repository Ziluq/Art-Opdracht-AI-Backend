"""LoRA's trainen op je portfolio en er nieuwe beelden mee maken.

Trainen: POST /api/trainings start, app.util.trainer.run() houdt de stand bij en zet een klare LoRA in de tabel.
Genereren: POST /api/generations wacht op het beeld en bewaart het met de metadata (prompt, seed, basismodel en
LoRA-versie) in de images-map van de gebruiker, zodat GET /api/portfolio/images/<naam> het serveert.
"""

import logging
import secrets
import uuid
from datetime import datetime, timezone
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field

from app.routes.portfolio import user_dir
from app.util import litesqldb, trainer
from app.util.inference import imagegen
from app.util.users import current_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["ai"])
User = Annotated[str, Depends(current_user)]
TRAINABLE = ("jpg", "png", "webp")  # ai-toolkit leest geen gif of avif
MIN_WORKS, MAX_WORKS = 3, 30
NO_GPU = "Er is nu geen GPU vrij. Loopt er een training? Probeer het daarna opnieuw."


def _image_path(user_id, url):
    return user_dir(user_id) / "images" / url.rsplit("/", 1)[1]


# --- trainingen


class TrainingIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    work_ids: list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]]


@router.get("/trainings")
def list_trainings(user_id: User):
    return litesqldb.jobs(user_id)


@router.post("/trainings", status_code=201)
async def start_training(user_id: User, body: TrainingIn):
    ids = list(dict.fromkeys(body.work_ids))
    works = {w["id"]: w for w in litesqldb.list_works(user_id)}
    chosen = [works[i] for i in ids if i in works]
    if len(chosen) != len(ids):
        raise HTTPException(404, "Een van de gekozen werken bestaat niet meer.")
    if not MIN_WORKS <= len(chosen) <= MAX_WORKS:
        raise HTTPException(422, f"Kies {MIN_WORKS} tot {MAX_WORKS} werken.")
    if any(not w["image"].endswith(TRAINABLE) for w in chosen):
        raise HTTPException(422, "Alleen JPG, PNG en WebP kunnen mee in een training.")

    items = [
        (_image_path(user_id, w["image"]), ". ".join(p for p in (w["title"], w["description"], ", ".join(w["tags"])) if p))
        for w in chosen
    ]
    try:
        job = await trainer.start(user_id, body.name.strip(), items, ids)
    except RuntimeError:  # toolkit.pick_node: geen ai-toolkit-node
        raise HTTPException(503, "Er is nu geen trainingsserver bereikbaar. Probeer het later opnieuw.")
    except (httpx.HTTPError, imagegen.InferenceError) as e:
        log.exception("training starten")
        raise HTTPException(502, "De training kon niet worden gestart. Probeer het opnieuw.") from e
    return next(j for j in litesqldb.jobs(user_id) if j["id"] == job)


@router.delete("/trainings/{job_id}", status_code=204)
def remove_training(user_id: User, job_id: int):
    done = litesqldb.delete_job(user_id, job_id)
    if done is None:
        raise HTTPException(404, "Deze training bestaat niet meer.")
    if not done:
        raise HTTPException(409, "Deze training loopt nog.")


# --- LoRA's


class RenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@router.get("/loras")
def list_loras(user_id: User):
    return [
        {**r, "work_count": len(r["dataset_id"].split(",")) if r["dataset_id"] else 0}
        for r in litesqldb.loras(user_id)
    ]


@router.patch("/loras/{lora_id}")
def rename_lora(user_id: User, lora_id: int, body: RenameIn):
    if not litesqldb.rename_lora(user_id, lora_id, body.name.strip()):
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    return litesqldb.get_lora(user_id, lora_id)


@router.delete("/loras/{lora_id}", status_code=204)
async def remove_lora(user_id: User, lora_id: int):
    lora = litesqldb.get_lora(user_id, lora_id)
    if lora is None:
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    if litesqldb.delete_lora(user_id, lora_id):  # niemand gebruikt het bestand nog
        (imagegen.LORA_DIR / f"{lora['sha256']}.safetensors").unlink(missing_ok=True)
        try:
            await imagegen.delete_lora(lora["sha256"])
        except (httpx.HTTPError, imagegen.InferenceError):
            # ponytail: node onbereikbaar = LoRA blijft daar tot de node herstart (tmpfs). Retry-lijst als dat telt.
            log.warning("LoRA %s niet van alle nodes verwijderd", lora["sha256"])


# --- gegenereerde beelden


class GenerateIn(BaseModel):
    lora_id: int
    prompt: str = Field(min_length=1, max_length=500)
    seed: int | None = Field(default=None, ge=0, lt=2**31)


@router.get("/generations")
def list_generations(user_id: User):
    return litesqldb.list_generations(user_id)


@router.post("/generations", status_code=201)
async def generate(user_id: User, body: GenerateIn):
    lora = litesqldb.get_lora(user_id, body.lora_id)
    if lora is None:
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    prompt = body.prompt.strip()
    seed = secrets.randbelow(2**31) if body.seed is None else body.seed
    model, sha = lora["base_model"], lora["sha256"]
    try:
        node = await imagegen.pick_node(model, [sha])
        [png, *_] = await imagegen.generate(
            node, model, f"{lora['trigger_word']} {prompt}", loras=[(sha, 1.0)], seed=seed, **trainer.GENERATE
        )
    except imagegen.InferenceError as e:
        if e.code == "no_node":
            raise HTTPException(503, NO_GPU)
        log.warning("genereren mislukt: %s", e)
        raise HTTPException(502, "Het beeld kon niet worden gemaakt. Probeer het opnieuw.") from e
    except httpx.HTTPError as e:
        log.warning("genereren mislukt: %s", e)
        raise HTTPException(502, "De GPU-server is niet bereikbaar. Probeer het later opnieuw.") from e

    gen_id = uuid.uuid4().hex
    folder = user_dir(user_id) / "images"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{gen_id}.png").write_bytes(png)
    gen = {
        "id": gen_id,
        "prompt": prompt,
        "seed": seed,
        "base_model": model,
        "lora_id": lora["id"],
        "lora_name": lora["name"],
        "lora_sha256": sha,
        "image": f"/api/portfolio/images/{gen_id}.png",
        "date": datetime.now(timezone.utc).isoformat(),
    }
    litesqldb.add_generation(user_id, gen)
    return gen


@router.delete("/generations/{gen_id}", status_code=204)
def remove_generation(user_id: User, gen_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]):
    image = litesqldb.delete_generation(user_id, gen_id)
    if image is None:
        raise HTTPException(404, "Dit beeld bestaat niet meer.")
    _image_path(user_id, image).unlink(missing_ok=True)
