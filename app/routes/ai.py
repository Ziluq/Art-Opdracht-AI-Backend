"""LoRA's trainen op je portfolio en erover sparren met de sparringpartner (app.util.sparring).

Alles wat een GPU nodig heeft gaat als taak in één wachtrij (app.util.scheduler): POST /api/trainings en
POST /api/conversations/<id>/messages geven meteen een taak terug, GET /api/tasks toont de stand.
Het antwoord van de sparringpartner, met de beelden die hij liet zien of maakte, staat daarna in het gesprek.
"""

import asyncio
import logging
import uuid
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.routes.portfolio import user_dir
from app.util import sparring, store, trainer
from app.util.inference import imagegen, ollama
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
    model = trainer.chosen_model(user_id)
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
    # base_model nu vastleggen: wie daarna een ander beeldmodel kiest, verandert deze training niet meer.
    return _enqueue(user_id, "train", {"name": body.name.strip(), "work_ids": ids, "items": items, "base_model": model})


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


# --- instellingen: welk taal- en beeldmodel de sparringpartner gebruikt
# shortcut: elke student kiest en voegt toe uit alles; later bepalen admins welke modellen mogen.


class SettingsIn(BaseModel):
    # None of "" = de standaard. Een veld dat niet meekomt, blijft zoals het was.
    chat_model: str | None = Field(None, max_length=200)
    image_model: str | None = Field(None, max_length=200)
    # Voor het hele platform, niet per student. None, "" of gelijk aan de standaard = de standaard.
    # shortcut: iedereen mag hem aanpassen (er zijn geen admins); een admin-rol erbij als dat misgaat.
    system_prompt: str | None = Field(None, max_length=20000)


class ChatModelIn(BaseModel):
    # Ollama: [namespace/]naam[:tag], of hf.co/gebruiker/repo[:tag]. Geen andere host: dan haalt de node niets van
    # een willekeurige registry.
    name: str = Field(max_length=200, pattern=r"^(hf\.co/[\w.-]+/[\w.-]+|[\w.-]+(/[\w.-]+)?)(:[\w.-]+)?$")


# Grenzen = die van de beeldserver (GenerateRequest in Art-Opdracht-AI-Inference) en wat ai-toolkit aankan.
class ToolkitModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name_or_path: str | None = None  # wordt altijd de id van het model
    arch: Literal[*trainer.ARCHS]
    quantize: bool = False
    quantize_te: bool = False
    qtype: str | None = Field(None, pattern=r"^[a-z0-9_]{1,20}$")
    low_vram: bool = False
    # Bv. een training-adapter voor een gedistilleerd model: <hf-gebruiker>/<repo>/<bestand>.safetensors
    assistant_lora_path: str | None = Field(None, max_length=300, pattern=r"^[\w.-]+/[\w.-]+/[\w./-]+\.safetensors$")


class TrainIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: ToolkitModelIn
    scheduler: Literal["ddpm", "flowmatch"]
    resolution: list[Annotated[int, Field(ge=256, le=2048, multiple_of=64)]] = Field(min_length=1, max_length=4)
    guidance_scale: float = Field(ge=0, le=50)  # voor de tussentijdse samples
    steps: int = Field(trainer.STEPS, ge=100, le=10000)
    lr: float = Field(1e-4, gt=0, le=0.01)
    rank: int = Field(32, ge=1, le=256)


class ImageModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=60)
    size: str = Field(pattern=r"^\d{2,4}x\d{2,4}$")
    steps: int = Field(ge=1, le=100)
    guidance_scale: float | None = Field(None, ge=0, le=50)
    negative_prompt: str | None = Field(None, max_length=4000)
    train: TrainIn

    @model_validator(mode="after")
    def _size(self):
        if not all(64 <= int(v) <= 2048 and int(v) % 8 == 0 for v in self.size.split("x")):
            raise ValueError("Breedte en hoogte moeten tussen 64 en 2048 liggen en deelbaar zijn door 8.")
        return self

    def settings(self, model_id):
        """Zoals een model in trainer.IMAGE_MODELS (zonder label); model.name_or_path is altijd de id."""
        s = self.model_dump(exclude={"label"}, exclude_none=True)
        s["train"]["model"] = {**s["train"]["model"], "name_or_path": model_id}
        return s


class NewImageModelIn(ImageModelIn):
    id: str = Field(max_length=200, pattern=r"^[\w.-]+/[\w.-]+$")  # Hugging Face-repo, bv. stabilityai/sdxl-turbo


class ChatOptionsIn(BaseModel):
    # Ollama-opties; None = de standaard van het model. num_ctx: zonder eigen waarde sparring.OPTIONS.
    model_config = ConfigDict(extra="forbid")
    temperature: float | None = Field(None, ge=0, le=2)
    top_p: float | None = Field(None, ge=0, le=1)
    top_k: int | None = Field(None, ge=1, le=500)
    repeat_penalty: float | None = Field(None, ge=0.5, le=2)
    num_ctx: int | None = Field(None, ge=2048, le=131072)


hf = httpx.AsyncClient(timeout=10)


async def _diffusers_model(model_id):
    """Bestaat dit Hugging Face-repo en is het een diffusers-model? (zonder te downloaden)"""
    r = await hf.get(f"https://huggingface.co/api/models/{model_id}")
    if r.status_code in (401, 404):  # HF geeft 401 voor een repo die niet bestaat
        return False
    r.raise_for_status()
    info = r.json()
    return info.get("library_name") == "diffusers" or "diffusers" in info.get("tags", [])


NODE_SECONDS = 10  # een node achter een firewall laat de client tot 300 s wachten; de pagina niet


async def _gather(fn):
    """fn(node) op alle nodes samen, zonder dubbelen. Een node die niet (op tijd) antwoordt telt niet mee."""
    found = await asyncio.gather(*(asyncio.wait_for(fn(n), NODE_SECONDS) for n in imagegen.NODES),
                                 return_exceptions=True)
    return sorted({m for models in found if not isinstance(models, BaseException) for m in models})


async def _chat_models():
    return await _gather(ollama.chat_models)  # alleen modellen die tools aanroepen en beelden zien


def _adding(kind, name):
    return any(t["kind"] == kind and t["payload"].get("name") == name for t in store.tasks("queued") + store.tasks("running"))


def _image_model_out(model_id, m):
    settings = {k: v for k, v in m.items() if k not in ("label", "builtin", "changed")}
    settings["train"] = {**trainer.TRAIN_DEFAULTS, **settings["train"]}  # vaste modellen hebben die niet
    return {"id": model_id, "label": m["label"], "builtin": m["builtin"], "changed": m["changed"], "settings": settings}


@router.get("/settings")
async def get_settings(user_id: User):
    return {"chat_model": store.chat_model(user_id), "default_chat_model": sparring.CHAT_MODEL,
            "chat_models": await _chat_models(), "image_model": store.image_model(user_id),
            "chat_options": {k: m["settings"] for k, m in store.custom_models("chat").items()},
            "default_chat_options": sparring.OPTIONS,
            "default_image_model": trainer.BASE_MODEL,
            "image_models": [_image_model_out(k, m) for k, m in trainer.image_models().items()],
            "image_archs": trainer.ARCHS,
            "system_prompt": store.system_prompt(), "default_system_prompt": sparring.SYSTEM}


@router.put("/settings")
async def save_settings(user_id: User, body: SettingsIn):
    sent = body.model_fields_set
    chat, image = body.chat_model or None, body.image_model or None
    if "chat_model" in sent and chat and chat not in await _chat_models():
        raise HTTPException(422, "Dit taalmodel staat niet op de GPU-server, of het kan geen beelden zien en tools aanroepen.")
    if "image_model" in sent and image and image not in trainer.image_models():
        raise HTTPException(422, "Dit beeldmodel staat niet in de lijst.")
    if "chat_model" in sent:
        store.set_chat_model(user_id, chat)
    if "image_model" in sent:
        store.set_image_model(user_id, image)
    if "system_prompt" in sent:
        prompt = (body.system_prompt or "").strip()
        store.set_system_prompt(prompt if prompt and prompt != sparring.SYSTEM else None)
    return await get_settings(user_id)


@router.post("/settings/chat-models", status_code=202)
async def add_chat_model(user_id: User, body: ChatModelIn):
    name = ollama._tag(body.name)
    if name in map(ollama._tag, await _chat_models()):
        raise HTTPException(409, f"{body.name} staat al in de lijst.")
    if _adding("chat_model", name):
        raise HTTPException(409, f"{body.name} wordt al toegevoegd.")
    return _enqueue(user_id, "chat_model", {"name": name})


@router.put("/settings/chat-models/{name:path}/options")
async def save_chat_options(user_id: User, name: str, body: ChatOptionsIn):
    if name == sparring.CHAT_MODEL:
        raise HTTPException(403, "Het standaardmodel heeft vaste instellingen.")
    if name not in await _chat_models():
        raise HTTPException(404, "Dit taalmodel staat niet op de GPU-server.")
    store.save_custom_model("chat", name, name, body.model_dump(exclude_none=True))
    return await get_settings(user_id)


@router.delete("/settings/chat-models/{name:path}")
async def delete_chat_model(user_id: User, name: str):
    """Haalt het model van alle GPU-servers. Wie het gekozen had, krijgt weer de standaard."""
    if name == sparring.CHAT_MODEL:
        raise HTTPException(403, "Het standaardmodel kun je niet verwijderen.")
    if name not in await _chat_models():
        raise HTTPException(404, "Dit taalmodel staat niet op de GPU-server.")

    async def remove(node):
        if name in await ollama.models(node):
            await ollama.delete(node, name)

    found = await asyncio.gather(*(asyncio.wait_for(remove(n), NODE_SECONDS) for n in imagegen.NODES),
                                 return_exceptions=True)
    for problem in (f for f in found if isinstance(f, BaseException)):
        log.warning("Taalmodel %s niet van een node verwijderd: %s", name, problem)
    store.delete_custom_model("chat", name)
    if name in await _chat_models():
        raise HTTPException(502, "Een GPU-server reageert niet, dus het model staat er nog. Probeer het later opnieuw.")
    return await get_settings(user_id)


@router.post("/settings/image-models", status_code=201)
async def add_image_model(user_id: User, body: NewImageModelIn):
    if body.id in trainer.image_models():
        raise HTTPException(409, f"{body.id} staat al in de lijst.")
    try:
        ok = await _diffusers_model(body.id)
    except httpx.HTTPError as e:
        log.warning("Beeldmodel %s niet gecontroleerd: %s", body.id, e)
        raise HTTPException(502, "Hugging Face is nu niet bereikbaar. Probeer het later opnieuw.")
    if not ok:
        raise HTTPException(422, f"Hugging Face kent geen diffusers-model {body.id}. Kijk of de naam klopt.")
    store.save_custom_model("image", body.id, body.label, body.settings(body.id))
    return await get_settings(user_id)


def _known_image_model(model_id):
    if model_id not in trainer.image_models():
        raise HTTPException(404, "Dit beeldmodel bestaat niet.")


@router.put("/settings/image-models/{model_id:path}")
async def save_image_model(user_id: User, model_id: str, body: ImageModelIn):
    """Ook voor een vast model: dat krijgt een eigen rij, die /reset weer weghaalt."""
    _known_image_model(model_id)
    store.save_custom_model("image", model_id, body.label, body.settings(model_id))
    return await get_settings(user_id)


@router.post("/settings/image-models/{model_id:path}/reset")
async def reset_image_model(user_id: User, model_id: str):
    """Een vast model terug naar zijn standaardinstellingen. Wie het gekozen had, houdt het."""
    if model_id not in trainer.IMAGE_MODELS:
        raise HTTPException(404, "Alleen een vast beeldmodel heeft standaardinstellingen.")
    store.delete_custom_model("image", model_id, unchoose=False)
    return await get_settings(user_id)


@router.delete("/settings/image-models/{model_id:path}")
async def delete_image_model(user_id: User, model_id: str):
    """Alleen zonder LoRA's erop: een LoRA maakt altijd beelden met zijn eigen basismodel."""
    if model_id in trainer.IMAGE_MODELS:
        raise HTTPException(403, "Een vast beeldmodel kun je niet verwijderen, wel terugzetten naar de standaard.")
    _known_image_model(model_id)
    if n := store.loras_on(model_id):
        loras = "is 1 LoRA" if n == 1 else f"zijn {n} LoRA's"
        raise HTTPException(409, f"Er {loras} op dit model getraind. Verwijder die eerst.")
    store.delete_custom_model("image", model_id)
    return await get_settings(user_id)


@router.get("/settings/chat-models/check")
async def check_chat_model(user_id: User, name: Annotated[str, Query(max_length=200)]):
    """Bestaat dit model op Ollama of Hugging Face, en kan de sparringpartner ermee werken? Voor het veld terwijl je typt."""
    try:
        return await ollama.lookup(name)
    except httpx.HTTPError as e:
        log.warning("Model %s niet gecontroleerd: %s", name, e)
        raise HTTPException(502, "Controleren lukt nu niet. Toevoegen kan wel.")


# --- GPU-servers: status en wat erop staat
# shortcut: iedereen ziet dit overzicht (er zijn geen admins).


@router.get("/servers")
async def servers(user_id: User):
    """Per host de laatste check van de scheduler, de taak die er loopt en de gedownloade modellen."""
    checked = {s["host"]: s for s in store.services()}
    running = {t["host"]: t["kind"] for t in store.tasks("running")}
    ups = [checked.get(h, {}) for h in imagegen.HOSTS]

    async def nothing():
        return []

    # Alleen vragen wat bij de laatste check aan stond, anders wacht de pagina op een time-out.
    calls = [ollama.models(n) if up.get("ollama") else nothing() for n, up in zip(imagegen.NODES, ups)]
    calls += [imagegen.models(n) if up.get("imagegen") else nothing() for n, up in zip(imagegen.NODES, ups)]
    try:
        found = await asyncio.wait_for(asyncio.gather(*calls, return_exceptions=True), 10)
    except TimeoutError:
        found = [[]] * len(calls)
    found = [[] if isinstance(f, BaseException) else sorted(f) for f in found]
    n = len(imagegen.HOSTS)
    return [{"host": h, "checked_at": up.get("checked_at"), **{s: bool(up.get(s)) for s in ("imagegen", "ollama", "toolkit")},
             "task": running.get(h), "chat_models": found[i], "image_models": found[n + i]}
            for i, (h, up) in enumerate(zip(imagegen.HOSTS, ups))]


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
