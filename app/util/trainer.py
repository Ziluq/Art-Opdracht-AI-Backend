"""LoRA-training van een portfolio, als taak in de wachtrij (app.util.scheduler roept run_training aan).

De node is bezet van het uploaden van de dataset tot de LoRA in de backend staat. De stand (job_id, voortgang)
staat in de taak in Postgres, dus na een herstart van de backend volgt de scheduler een lopende training gewoon verder.
"""

import asyncio
import logging
import os
import secrets
import shutil
import tempfile
from pathlib import Path

import httpx

from app.util import store
from app.util.inference import toolkit

log = logging.getLogger(__name__)

# De beeldmodellen die je in Instellingen kunt kiezen, met alles wat ze nodig hebben: beeldmaat en stappen om te
# genereren, en de ai-toolkit-instellingen om een LoRA te trainen: (model-blok, scheduler, resoluties, guidance).
# arch komt uit ai-toolkit (ModelArch). Een nieuw beeldmodel = hier een regel erbij.
SD15 = "stable-diffusion-v1-5/stable-diffusion-v1-5"
IMAGE_MODELS = {
    SD15: {
        "label": "Stable Diffusion 1.5", "size": "512x512", "steps": 20,
        "train": ({"name_or_path": SD15, "arch": "sd1", "quantize": False, "quantize_te": False}, "ddpm", [512], 7.0),
    },
    "Qwen/Qwen-Image-2.1": {  # 4090: 24 GB
        "label": "Qwen-Image 2.1", "size": "1024x1024", "steps": 30,
        "train": ({"name_or_path": "Qwen/Qwen-Image-2.1", "arch": "qwen_image_2", "quantize": True, "quantize_te": True},
                  "flowmatch", [512, 768], 3.0),
    },
    # Turbo is gedistilleerd: 9 stappen (= 8 echte), guidance 0 (diffusers' standaard 5.0 maakt het traag en lelijk).
    # Trainen via ai-toolkit's preset "zimage:turbo" met training-adapter, anders gaat de distillatie kapot.
    "Tongyi-MAI/Z-Image-Turbo": {  # past op 16 GB
        "label": "Z-Image Turbo", "size": "1024x1024", "steps": 9, "guidance_scale": 0.0,
        "train": ({"name_or_path": "Tongyi-MAI/Z-Image-Turbo", "arch": "zimage:turbo", "quantize": True,
                   "quantize_te": True, "qtype": "qfloat8", "low_vram": True,
                   "assistant_lora_path":
                       "ostris/zimage_turbo_training_adapter/zimage_turbo_training_adapter_v2.safetensors"},
                  "flowmatch", [512, 768], 1.0),  # ai-toolkit trekt 1 af: sample-guidance 1 = 0
    },
}
# Het standaard-beeldmodel. Een student kan in Instellingen een ander kiezen (store.image_model); dat geldt
# voor beelden zonder LoRA en nieuwe trainingen. Elke LoRA onthoudt zijn basismodel en genereert daarop.
BASE_MODEL = os.environ.get("IMAGE_MODEL", SD15)
if BASE_MODEL not in IMAGE_MODELS:
    raise RuntimeError(f"IMAGE_MODEL={BASE_MODEL} staat niet in trainer.IMAGE_MODELS: kies {', '.join(IMAGE_MODELS)}")
STEPS = 1000  # MVP: snel boven mooi
MIN_WORKS = 3
POLL_SECONDS = 15


def generate_params(model):
    """Beeldmaat, stappen en (als het model er een nodig heeft) guidance. Een oude LoRA op een model buiten de lijst
    krijgt die van de standaard."""
    m = IMAGE_MODELS.get(model, IMAGE_MODELS[BASE_MODEL])
    return {k: m[k] for k in ("size", "steps", "guidance_scale") if k in m}


def chosen_model(user_id):
    """Het beeldmodel uit Instellingen, of de standaard (ook als de keuze niet meer in de lijst staat)."""
    model = store.image_model(user_id)
    return model if model in IMAGE_MODELS else BASE_MODEL


class TaskFailed(Exception):
    """Fout met een melding die de gebruiker mag zien."""


async def _start(task, node):
    """Dataset uploaden en de training starten. Geeft de payload terug met job_id, dataset en trigger."""
    p = task["payload"]
    items = [(Path(image), caption) for image, caption in p["items"] if Path(image).is_file()]
    if len(items) < MIN_WORKS:  # werken zijn verwijderd terwijl de training in de wachtrij stond
        raise TaskFailed(f"Er zijn minder dan {MIN_WORKS} van de gekozen werken over. Kies opnieuw.")
    trigger = "artlab" + secrets.token_hex(3)
    unique = f"{task['user_id']}-{secrets.token_hex(4)}"  # moet uniek zijn op de node
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, (image, caption) in enumerate(items):
            dest = Path(tmp) / f"{i:03}{image.suffix}"
            shutil.copyfile(image, dest)
            dest.with_suffix(".txt").write_text(f"{trigger}, {caption}", encoding="utf-8")
            files += [dest, dest.with_suffix(".txt")]
        dataset = await toolkit.create_dataset(node, unique, files)
    # train() ontlaadt ook imagegen en Ollama, dus de GPU is helemaal vrij
    model = p.get("base_model", BASE_MODEL)  # oude taken van voor de modelkeuze hebben geen base_model
    if model not in IMAGE_MODELS:  # oude taak op een model dat niet meer in de lijst staat
        raise TaskFailed(f"Trainen op {model} kan nog niet.")
    job_id = await toolkit.train(node, unique, dataset, trigger, *IMAGE_MODELS[model]["train"], STEPS)
    return {**p, "job_id": job_id, "dataset": dataset}


async def _finish(task, node):
    """Training klaar: LoRA ophalen, opslaan, en de job en dataset op de node opruimen. Geeft de LoRA-id."""
    p = task["payload"]
    res = await toolkit.download_lora(node, p["job_id"])
    lora_id = store.add_lora(task["user_id"], p["name"], **res, dataset_id=",".join(p["work_ids"]))
    for cleanup in (toolkit.delete_job(node, p["job_id"]), toolkit.delete_dataset(node, p["dataset"])):
        try:
            await cleanup
        except httpx.HTTPError as e:  # niet erg: de LoRA staat al veilig in de backend
            log.warning("opruimen van %s mislukt: %s", p["job_id"], e)
    return lora_id


async def run_training(task, node):
    """Voert een train-taak uit tot de LoRA binnen is. Geeft het resultaat voor de taak."""
    if not task["payload"].get("job_id"):
        task["payload"] = await _start(task, node)
        store.update_task(task["id"], payload=task["payload"])
    job_id = task["payload"]["job_id"]
    while True:
        try:
            j = await toolkit.job(node, job_id)
        except LookupError:
            raise TaskFailed("De training bestaat niet meer op de GPU-server.")
        except httpx.HTTPError as e:  # node even weg: blijven volgen
            # ponytail: is de node voorgoed weg, dan blijft deze taak de node bezet houden. Time-out als dat gebeurt.
            log.warning("training %s niet bij te werken: %s", job_id, e)
        else:
            if j["status"] == "completed":
                return {"lora_id": await _finish(task, node)}
            if j["status"] in ("error", "stopped"):
                raise TaskFailed(j.get("info") or "De training is gestopt.")
            store.update_task(task["id"], progress=min(j["progress"], 1.0), info=j.get("info"))
        await asyncio.sleep(POLL_SECONDS)
