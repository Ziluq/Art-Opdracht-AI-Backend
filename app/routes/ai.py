"""LoRA's trainen op je portfolio, er nieuwe beelden mee maken, en chatten over je werk.

Alles wat een GPU nodig heeft gaat als taak in één wachtrij (app.util.scheduler): POST /api/trainings,
POST /api/generations en POST /api/chat geven meteen een taak terug, GET /api/tasks toont de stand.
Een klaar beeld staat met de metadata (prompt, seed, basismodel, LoRA-versie) in GET /api/generations.
"""

import logging
import secrets
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field

from app.routes.portfolio import user_dir
from app.util import store, trainer
from app.util.inference import imagegen
from app.util.users import current_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["ai"])
User = Annotated[int, Depends(current_user)]
TRAINABLE = ("jpg", "png", "webp")  # ai-toolkit leest geen gif of avif
MIN_WORKS, MAX_WORKS = trainer.MIN_WORKS, 30
PUBLIC = ("name", "work_ids", "lora_id", "prompt", "seed")  # de rest van de payload is intern (paden, berichten)
WorkId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


def _image_path(user_id, url):
    return user_dir(user_id) / "images" / url.rsplit("/", 1)[1]


def _public(task):
    task["payload"] = {k: v for k, v in task["payload"].items() if k in PUBLIC}
    return task


def _enqueue(user_id, kind, payload):
    task_id = store.add_task(user_id, kind, payload)
    return next(_public(t) for t in store.user_tasks(user_id) if t["id"] == task_id)


def _works(user_id, ids):
    works = {w["id"]: w for w in store.list_works(user_id)}
    if any(i not in works for i in ids):
        raise HTTPException(404, "Een van de gekozen werken bestaat niet meer.")
    return [works[i] for i in ids]


# --- de wachtrij


@router.get("/tasks")
def list_tasks(user_id: User):
    return [_public(t) for t in store.user_tasks(user_id)]


@router.delete("/tasks/{task_id}", status_code=204)
def remove_task(user_id: User, task_id: int):
    done = store.delete_task(user_id, task_id)
    if done is None:
        raise HTTPException(404, "Deze taak bestaat niet meer.")
    if not done:
        raise HTTPException(409, "Deze taak is al bezig.")


# --- trainingen


class TrainingIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    work_ids: list[WorkId]


@router.post("/trainings", status_code=201)
def start_training(user_id: User, body: TrainingIn):
    ids = list(dict.fromkeys(body.work_ids))
    chosen = _works(user_id, ids)
    if not MIN_WORKS <= len(chosen) <= MAX_WORKS:
        raise HTTPException(422, f"Kies {MIN_WORKS} tot {MAX_WORKS} werken.")
    if any(not w["image"].endswith(TRAINABLE) for w in chosen):
        raise HTTPException(422, "Alleen JPG, PNG en WebP kunnen mee in een training.")
    items = [
        (str(_image_path(user_id, w["image"])), ". ".join(p for p in (w["title"], w["description"], ", ".join(w["tags"])) if p))
        for w in chosen
    ]
    return _enqueue(user_id, "train", {"name": body.name.strip(), "work_ids": ids, "items": items})


# --- LoRA's


class RenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@router.get("/loras")
def list_loras(user_id: User):
    return [
        {**r, "work_count": len(r["dataset_id"].split(",")) if r["dataset_id"] else 0}
        for r in store.loras(user_id)
    ]


@router.patch("/loras/{lora_id}")
def rename_lora(user_id: User, lora_id: int, body: RenameIn):
    if not store.rename_lora(user_id, lora_id, body.name.strip()):
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    return store.get_lora(user_id, lora_id)


@router.delete("/loras/{lora_id}", status_code=204)
async def remove_lora(user_id: User, lora_id: int):
    lora = store.get_lora(user_id, lora_id)
    if lora is None:
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    if store.delete_lora(user_id, lora_id):  # niemand gebruikt het bestand nog
        await drop_lora_file(lora["sha256"])


async def drop_lora_file(sha):
    """Het LoRA-bestand weg uit de backend en van de GPU-nodes. Alleen als geen LoRA-rij het nog gebruikt."""
    (imagegen.LORA_DIR / f"{sha}.safetensors").unlink(missing_ok=True)
    try:
        await imagegen.delete_lora(sha)
    except (httpx.HTTPError, imagegen.InferenceError):
        # ponytail: node onbereikbaar = LoRA blijft daar tot de node herstart (tmpfs). Retry-lijst als dat telt.
        log.warning("LoRA %s niet van alle nodes verwijderd", sha)


# --- gegenereerde beelden


class GenerateIn(BaseModel):
    lora_id: int
    prompt: str = Field(min_length=1, max_length=500)
    seed: int | None = Field(default=None, ge=0, lt=2**31)


@router.get("/generations")
def list_generations(user_id: User):
    return store.list_generations(user_id)


@router.post("/generations", status_code=202)
def generate(user_id: User, body: GenerateIn):
    if store.get_lora(user_id, body.lora_id) is None:
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    seed = secrets.randbelow(2**31) if body.seed is None else body.seed  # nu kiezen: hoort bij de metadata
    return _enqueue(user_id, "generate", {
        "lora_id": body.lora_id, "prompt": body.prompt.strip(), "seed": seed,
        "image_dir": str(user_dir(user_id) / "images"),
    })


@router.delete("/generations/{gen_id}", status_code=204)
def remove_generation(user_id: User, gen_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]):
    image = store.delete_generation(user_id, gen_id)
    if image is None:
        raise HTTPException(404, "Dit beeld bestaat niet meer.")
    _image_path(user_id, image).unlink(missing_ok=True)


# --- chat (creatieve sparringpartner)

SYSTEM = (
    "Je bent een creatieve sparringpartner voor een kunststudent van Fontys Kunst & Design. Antwoord in het "
    "Nederlands, in hoogstens vier zinnen. Wees concreet: noem een keuze in kleur, vorm, materiaal of compositie die "
    "de student kan uitproberen. Stel als het past één vervolgvraag. Geen opsommingen en geen complimenten vooraf."
)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatIn(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=20)
    work_ids: list[WorkId] = Field(default=[], max_length=2)


@router.post("/chat", status_code=202)
def chat(user_id: User, body: ChatIn):
    system = SYSTEM
    for w in _works(user_id, body.work_ids):
        details = ". ".join(p for p in (w["medium"], w["description"], "Thema's: " + ", ".join(w["tags"]) if w["tags"] else "") if p)
        system += f"\nWerk uit het portfolio: \"{w['title']}\"" + (f". {details}" if details else "")
    messages = [{"role": "system", "content": system}, *(m.model_dump() for m in body.messages)]
    return _enqueue(user_id, "chat", {"messages": messages})
