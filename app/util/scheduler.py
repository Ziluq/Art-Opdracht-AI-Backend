"""Eén wachtrij voor alle AI-taken: per GPU-node draait er precies één taak tegelijk.

Taken (store.tasks) gaan op volgorde van aanvragen, over alle gebruikers heen, naar de eerste vrije node
die de service draait die de taak nodig heeft. Een node is vrij als er in de database geen taak op draait.
Vóór elke taak gaat de GPU leeg voor de andere services, zodat er nooit twee modellen tegelijk op staan.

ponytail: één backendproces (Docker draait één uvicorn-worker). Met meerdere workers is claim_task in de
database niet genoeg om dubbel werk te voorkomen; dan een echte lock.
"""

import asyncio
import logging
import time

import httpx

from app.util import models, sparring, store, trainer
from app.util.inference import imagegen, nodes, ollama
from app.util.trainer import TaskFailed

log = logging.getLogger(__name__)

# Welke services een taak op de node nodig heeft. Chat: het taalmodel én de beeldserver (de tools maken beelden).
# Een taalmodel downloaden heeft de GPU niet nodig, maar houdt de node wel bezet tot hij klaar is.
SERVICE = {"chat": ("ollama", "imagegen"), "train": ("toolkit",), "chat_model": ("ollama",)}
RUN = {"chat": sparring.run, "train": trainer.run_training, "chat_model": models.add_chat_model}
TICK_SECONDS = 2
SERVICES_SECONDS = 60  # zo vaak kijken welke services op welke node draaien

_running = set()  # asyncio-taken bewaren, anders kan de garbage collector ze opruimen
_preparing = set()  # hosts waar het standaardtaalmodel nu binnenkomt: daar nog geen taken heen


def _message(task, e):
    """Een melding voor de gebruiker. De echte fout staat in de log."""
    if isinstance(e, TaskFailed):
        return str(e)
    if isinstance(e, imagegen.InferenceError) and e.code == "gpu_out_of_memory":
        return "Het beeld past niet in het geheugen van de GPU. Probeer het opnieuw."
    if isinstance(e, httpx.HTTPStatusError) and task["kind"] == "chat" and e.response.status_code == 404:
        return "Het taalmodel staat nog niet op de GPU-server."
    if isinstance(e, httpx.HTTPStatusError):
        return "De GPU-server gaf een fout. Probeer het opnieuw."
    if isinstance(e, httpx.HTTPError):
        return "De GPU-server is niet bereikbaar. Probeer het later opnieuw."
    return {"chat": "Er kwam geen antwoord.", "train": "De training is mislukt."}.get(
        task["kind"], "Het model kon niet worden toegevoegd.") + " Probeer het opnieuw."


async def _execute(task, node):
    try:
        result = await RUN[task["kind"]](task, node)
        store.update_task(task["id"], status="done", result=result, progress=1.0)
    except Exception as e:  # elke fout: de taak faalt, de node komt weer vrij
        log.exception("taak %s (%s) mislukt", task["id"], task["kind"])
        store.update_task(task["id"], status="error", error=_message(task, e))


def _spawn(task, node):
    t = asyncio.create_task(_execute(task, node))
    _running.add(t)
    t.add_done_callback(_running.discard)


async def _ensure_chat_model(host):
    """Zet CHAT_MODEL op de node als het er nog niet staat, bv. op een nieuwe GPU-pc."""
    node, name = imagegen.HOSTS.index(host), sparring.CHAT_MODEL
    try:
        if ollama._tag(name) not in map(ollama._tag, await ollama.models(node)):
            log.info("standaardtaalmodel %s downloaden op %s", name, host)
            if error := await ollama.pull(node, name, lambda p: None):
                log.error("downloaden van %s op %s mislukt: %s", name, host, error)
    except Exception:
        log.exception("standaardtaalmodel op %s", host)
    finally:
        _preparing.discard(host)


def prepare(old, new):
    """Ollama net bereikbaar op een node (eerste verbinding of weer terug): standaardtaalmodel erop zetten.
    Zolang dat loopt, wachten de taken voor die node in de wachtrij in plaats van te mislukken."""
    for host, up in new.items():
        if up["ollama"] and not old.get(host, {}).get("ollama") and host in imagegen.HOSTS and host not in _preparing:
            _preparing.add(host)
            t = asyncio.create_task(_ensure_chat_model(host))
            _running.add(t)
            t.add_done_callback(_running.discard)


def recover():
    """Na een herstart: trainingen verder volgen, chatvragen opnieuw in de wachtrij."""
    for task in store.tasks("queued") + store.tasks("running"):
        if task["kind"] not in RUN:  # bv. een oude beeldtaak uit AI Atelier
            store.update_task(task["id"], status="error", error="Deze taak bestaat niet meer. Vraag het in de chat.")
    for task in store.tasks("running"):
        if task["kind"] != "train":
            store.update_task(task["id"], status="queued", host=None)
        elif task["payload"].get("job_id") and task["host"] in imagegen.HOSTS:
            _spawn(task, imagegen.HOSTS.index(task["host"]))
        else:  # gecrasht tijdens het starten, of de node is uit INFERENCE_HOSTS gehaald
            store.update_task(task["id"], status="error", error="De training is onderbroken. Start hem opnieuw.")


def tick(services):
    """Geeft elke vrije node de oudste wachtende taak die hij kan uitvoeren."""
    busy = {t["host"] for t in store.tasks("running")}
    queued = store.tasks("queued")
    for host, up in services.items():
        if host in busy or host in _preparing or host not in imagegen.HOSTS:
            continue
        task = next((t for t in queued if t["kind"] in SERVICE and all(up[s] for s in SERVICE[t["kind"]])), None)
        if task and store.claim_task(task["id"], host):
            queued.remove(task)
            _spawn({**task, "host": host}, imagegen.HOSTS.index(host))


async def run():
    recover()
    services, checked = {}, 0.0
    while True:
        try:
            if time.monotonic() - checked > SERVICES_SECONDS:
                new, checked = await nodes.services(), time.monotonic()
                prepare(services, new)
                services = new
                store.prune_tasks()
            tick(services)
        except Exception:  # de scheduler mag nooit stoppen
            log.exception("scheduler")
        await asyncio.sleep(TICK_SECONDS)
