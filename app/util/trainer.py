"""LoRA-training van een portfolio: starten, en een poller die trainingen bijhoudt en afrondt.

De stand staat in SQLite (litesqldb.training_jobs), dus na een herstart van de backend pakt run() de
lopende trainingen gewoon weer op.
"""

import asyncio
import logging
import secrets
import shutil
import tempfile
from pathlib import Path

import httpx

from app.util import litesqldb
from app.util.inference import imagegen, toolkit

log = logging.getLogger(__name__)

# Eén basismodel voor alles (zie README inference-server: elke LoRA hoort bij zijn basismodel).
BASE_MODEL = "Qwen/Qwen-Image-2.1"
TOOLKIT_MODEL = {"name_or_path": BASE_MODEL, "arch": "qwen_image_2", "quantize": True, "quantize_te": True}  # 4090: 24 GB
SCHEDULER, RESOLUTION, GUIDANCE, STEPS = "flowmatch", [512, 768], 3.0, 1000  # MVP: snel boven mooi
GENERATE = {"size": "1024x1024", "steps": 30}
POLL_SECONDS = 15


async def start(user_id, name, items, work_ids):
    """Start een training. items: [(pad naar beeld, caption zonder triggerwoord), ...]. Geeft de job-rij-id."""
    trigger = "artlab" + secrets.token_hex(3)
    node = await toolkit.pick_node()
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, (image, caption) in enumerate(items):
            dest = Path(tmp) / f"{i:03}{Path(image).suffix}"
            shutil.copyfile(image, dest)
            dest.with_suffix(".txt").write_text(f"{trigger}, {caption}", encoding="utf-8")
            files += [dest, dest.with_suffix(".txt")]
        unique = f"{user_id}-{secrets.token_hex(4)}"  # moet uniek zijn op de node
        dataset = await toolkit.create_dataset(node, unique, files)
    job_id = await toolkit.train(node, unique, dataset, trigger, TOOLKIT_MODEL, SCHEDULER, RESOLUTION, GUIDANCE, STEPS)
    return litesqldb.add_job(imagegen.HOSTS[node], job_id, user_id, name, dataset, work_ids)


async def _finish(node, job):
    """Training klaar: LoRA ophalen, opslaan, en de job en dataset op de node opruimen."""
    res = await toolkit.download_lora(node, job["job_id"])
    lora_id = litesqldb.add_lora(job["user_id"], job["name"], **res, dataset_id=",".join(job["work_ids"]))
    litesqldb.update_job(job["id"], "completed", progress=1.0, lora_sha256=res["sha256"], lora_id=lora_id)
    for cleanup in (toolkit.delete_job(node, job["job_id"]), toolkit.delete_dataset(node, job["dataset"])):
        try:
            await cleanup
        except httpx.HTTPError as e:  # niet erg: de LoRA staat al veilig in de backend
            log.warning("opruimen van %s mislukt: %s", job["job_id"], e)


async def poll_once():
    for job in litesqldb.active_jobs():
        if job["host"] not in imagegen.HOSTS:
            litesqldb.update_job(job["id"], "error", error="De GPU-node staat niet meer in INFERENCE_HOSTS.")
            continue
        node = imagegen.HOSTS.index(job["host"])
        try:
            j = await toolkit.job(node, job["job_id"])
            if j["status"] == "completed":
                await _finish(node, job)
            elif j["status"] in ("error", "stopped"):
                litesqldb.update_job(job["id"], j["status"], error=j.get("info") or "De training is gestopt.")
            else:
                litesqldb.update_job(job["id"], j["status"], progress=min(j["progress"], 1.0))
        except LookupError:
            litesqldb.update_job(job["id"], "error", error="De training bestaat niet meer op de GPU-node.")
        except (httpx.HTTPError, FileNotFoundError) as e:  # node even weg: volgende ronde opnieuw
            log.warning("training %s niet bij te werken: %s", job["job_id"], e)


async def run():
    while True:
        try:
            await poll_once()
        except Exception:  # de poller mag nooit stoppen
            log.exception("trainingspoller")
        await asyncio.sleep(POLL_SECONDS)
