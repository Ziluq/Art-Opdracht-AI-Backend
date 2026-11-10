"""Eén wachtrij voor alle AI-taken: per GPU-node draait er precies één taak tegelijk.

Taken (litesqldb.tasks) gaan op volgorde van aanvragen, over alle gebruikers heen, naar de eerste vrije node
die de service draait die de taak nodig heeft. Een node is vrij als er in de database geen taak op draait.
Vóór elke taak gaat de GPU leeg voor de andere services, zodat er nooit twee modellen tegelijk op staan.

ponytail: één backendproces (Docker draait één uvicorn-worker). Met meerdere workers is claim_task in de
database niet genoeg om dubbel werk te voorkomen; dan een echte lock.
"""

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.util import litesqldb, trainer
from app.util.inference import imagegen, nodes, ollama
from app.util.trainer import TaskFailed

log = logging.getLogger(__name__)

SERVICE = {"generate": "imagegen", "chat": "ollama", "train": "toolkit"}
CHAT_MODEL = "qwen3:8b"  # op de node: ollama pull qwen3:8b
TICK_SECONDS = 2
SERVICES_SECONDS = 60  # zo vaak kijken welke services op welke node draaien

_running = set()  # asyncio-taken bewaren, anders kan de garbage collector ze opruimen


async def _generate(task, node):
    p = task["payload"]
    lora = litesqldb.get_lora(task["user_id"], p["lora_id"])
    if lora is None:
        raise TaskFailed("Deze LoRA bestaat niet meer.")
    await ollama.unload(node)
    model, sha = lora["base_model"], lora["sha256"]
    [png, *_] = await imagegen.generate(
        node, model, f"{lora['trigger_word']} {p['prompt']}", loras=[(sha, 1.0)], seed=p["seed"], **trainer.GENERATE
    )
    gen_id = uuid.uuid4().hex
    folder = Path(p["image_dir"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{gen_id}.png").write_bytes(png)
    gen = {
        "id": gen_id, "prompt": p["prompt"], "seed": p["seed"], "base_model": model, "lora_id": lora["id"],
        "lora_name": lora["name"], "lora_sha256": sha, "image": f"/api/portfolio/images/{gen_id}.png",
        "date": datetime.now(timezone.utc).isoformat(),
    }
    litesqldb.add_generation(task["user_id"], gen)
    return {"generation": gen}


async def _chat(task, node):
    await imagegen.unload(node)
    reply = await ollama.chat(node, CHAT_MODEL, task["payload"]["messages"], think=False)
    return {"reply": reply.strip()}


RUN = {"generate": _generate, "chat": _chat, "train": trainer.run_training}


def _message(task, e):
    """Een melding voor de gebruiker. De echte fout staat in de log."""
    if isinstance(e, TaskFailed):
        return str(e)
    if isinstance(e, imagegen.InferenceError) and e.code == "gpu_out_of_memory":
        return "Het beeld past niet in het geheugen van de GPU."
    if isinstance(e, httpx.HTTPStatusError) and task["kind"] == "chat" and e.response.status_code == 404:
        return "Het chatmodel staat nog niet op de GPU-server."
    if isinstance(e, httpx.HTTPError):
        return "De GPU-server is niet bereikbaar. Probeer het later opnieuw."
    return {"generate": "Het beeld kon niet worden gemaakt.", "chat": "Er kwam geen antwoord.",
            "train": "De training is mislukt."}[task["kind"]] + " Probeer het opnieuw."


async def _execute(task, node):
    try:
        result = await RUN[task["kind"]](task, node)
        litesqldb.update_task(task["id"], status="done", result=result, progress=1.0)
    except Exception as e:  # elke fout: de taak faalt, de node komt weer vrij
        log.exception("taak %s (%s) mislukt", task["id"], task["kind"])
        litesqldb.update_task(task["id"], status="error", error=_message(task, e))


def _spawn(task, node):
    t = asyncio.create_task(_execute(task, node))
    _running.add(t)
    t.add_done_callback(_running.discard)


def recover():
    """Na een herstart: trainingen verder volgen, beelden en chat opnieuw in de wachtrij."""
    for task in litesqldb.tasks("running"):
        if task["kind"] != "train":
            litesqldb.update_task(task["id"], status="queued", host=None)
        elif task["payload"].get("job_id") and task["host"] in imagegen.HOSTS:
            _spawn(task, imagegen.HOSTS.index(task["host"]))
        else:  # gecrasht tijdens het starten, of de node is uit INFERENCE_HOSTS gehaald
            litesqldb.update_task(task["id"], status="error", error="De training is onderbroken. Start hem opnieuw.")


def tick(services):
    """Geeft elke vrije node de oudste wachtende taak die hij kan uitvoeren."""
    busy = {t["host"] for t in litesqldb.tasks("running")}
    queued = litesqldb.tasks("queued")
    for host, up in services.items():
        if host in busy or host not in imagegen.HOSTS:
            continue
        task = next((t for t in queued if up[SERVICE[t["kind"]]]), None)
        if task and litesqldb.claim_task(task["id"], host):
            queued.remove(task)
            _spawn({**task, "host": host}, imagegen.HOSTS.index(host))


async def run():
    recover()
    services, checked = {}, 0.0
    while True:
        try:
            if time.monotonic() - checked > SERVICES_SECONDS:
                services, checked = await nodes.services(), time.monotonic()
                litesqldb.prune_tasks()
            tick(services)
        except Exception:  # de scheduler mag nooit stoppen
            log.exception("scheduler")
        await asyncio.sleep(TICK_SECONDS)
