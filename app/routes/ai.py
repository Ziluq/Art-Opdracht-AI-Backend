"""LoRA's trainen op je portfolio en erover sparren met de sparringpartner (app.util.sparring).

Alles wat een GPU nodig heeft gaat als taak in één wachtrij (app.util.scheduler): POST /api/trainings en
POST /api/conversations/<id>/messages geven meteen een taak terug, GET /api/tasks toont de stand.
Het antwoord van de sparringpartner, met de beelden die hij liet zien of maakte, staat daarna in het gesprek.
"""

import logging
import uuid
from typing import Annotated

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
PUBLIC = ("name", "work_ids", "conversation_id")  # de rest van de payload is intern (paden, berichten)
WorkId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
HexId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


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


# --- gesprekken met de sparringpartner (alleen voor de student zelf)


class ConversationIn(BaseModel):
    lora_id: int | None = None


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


def _conversation(user_id, conv_id):
    conv = store.get_conversation(user_id, conv_id)
    if conv is None:
        raise HTTPException(404, "Dit gesprek bestaat niet meer.")
    return conv


@router.get("/conversations")
def list_conversations(user_id: User):
    return store.list_conversations(user_id)


@router.post("/conversations", status_code=201)
def create_conversation(user_id: User, body: ConversationIn):
    if body.lora_id is not None and store.get_lora(user_id, body.lora_id) is None:
        raise HTTPException(404, "Deze LoRA bestaat niet meer.")
    conv_id = uuid.uuid4().hex
    store.add_conversation(user_id, conv_id, body.lora_id)
    return store.get_conversation(user_id, conv_id)


@router.get("/conversations/{conv_id}")
def get_conversation(user_id: User, conv_id: HexId):
    return _conversation(user_id, conv_id)


@router.post("/conversations/{conv_id}/messages", status_code=202)
def send_message(user_id: User, conv_id: HexId, body: MessageIn):
    _conversation(user_id, conv_id)
    # shortcut: check en insert zijn twee stappen; twee klikken tegelijk kunnen allebei door. De frontend blokkeert.
    if store.chat_busy(conv_id):
        raise HTTPException(409, "Wacht even: je sparringpartner is nog met je vorige vraag bezig.")
    content = body.content.strip()
    if not content:
        raise HTTPException(422, "Typ eerst een vraag.")
    store.add_messages(user_id, conv_id, [{"role": "user", "content": content}], title=content[:60])
    return _enqueue(user_id, "chat", {"conversation_id": conv_id, "image_dir": str(user_dir(user_id) / "images")})


@router.post("/conversations/{conv_id}/retry", status_code=202)
def retry_message(user_id: User, conv_id: HexId):
    """Opnieuw antwoorden op de laatste vraag, bv. na een fout. Zonder de vraag dubbel in het gesprek te zetten."""
    conv = _conversation(user_id, conv_id)
    if store.chat_busy(conv_id):
        raise HTTPException(409, "Wacht even: je sparringpartner is nog met je vorige vraag bezig.")
    if not conv["messages"] or conv["messages"][-1]["role"] != "user":
        raise HTTPException(409, "Er is geen vraag zonder antwoord.")
    return _enqueue(user_id, "chat", {"conversation_id": conv_id, "image_dir": str(user_dir(user_id) / "images")})


@router.delete("/conversations/{conv_id}", status_code=204)
def remove_conversation(user_id: User, conv_id: HexId):
    images = store.delete_conversation(user_id, conv_id)
    if images is None:
        raise HTTPException(404, "Dit gesprek bestaat niet meer.")
    for image in images:  # rijen zijn al weg (cascade), nu de bestanden
        _image_path(user_id, image).unlink(missing_ok=True)
