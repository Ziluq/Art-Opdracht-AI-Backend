"""Client voor ai-toolkit (LoRA trainen), de UI/API op poort 8675 op elke node.

Gebaseerd op ui/src/app/api/ van ostris/ai-toolkit (main, commit beb9482).
Let op: ai-toolkit draait over http en serveert /api/files/* zonder auth. Poort 8675 mag alleen
open zijn voor de backend (firewall/VPN).

Flow: create_dataset -> train -> job (pollen tot status completed/error) -> download_lora.
"""

import asyncio
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import quote

import httpx

from app.util.inference import imagegen, ollama

HOSTS = [h.strip() for h in os.environ.get("INFERENCE_HOSTS", "").split(",") if h.strip()]
PORT = 8675
ROOT = "/app/ai-toolkit"  # in de container
GPU = "0"  # één GPU per node

client = httpx.AsyncClient(
    headers={"Authorization": f"Bearer {os.environ.get('TOOLKIT_AUTH', '')}"}, timeout=120
)

def _url(host, path):
    return f"http://{host}:{PORT}{path}"


async def _get(host, path, **kw):
    r = await client.get(_url(host, path), **kw)
    r.raise_for_status()
    return r.json()


async def _post(host, path, **kw):
    r = await client.post(_url(host, path), **kw)
    r.raise_for_status()
    return r.json()


async def create_dataset(host, name, files):
    """Maakt een dataset en uploadt beelden plus hun .txt-captions (zelfde naam). Geeft de opgeschoonde naam."""
    name = (await _post(host, "/api/datasets/create", json={"name": name}))["name"]
    parts = [("files", (Path(p).name, Path(p).read_bytes())) for p in files]
    await _post(host, "/api/datasets/upload", data={"datasetName": name}, files=parts)
    return name


def _job_config(name, dataset, trigger_word, model, scheduler, resolution, guidance_scale, steps):
    return {
        "job": "extension",
        "config": {
            "name": name,  # moet gelijk zijn aan de jobnaam, anders vindt /files de output niet
            "process": [
                {
                    "type": "diffusion_trainer",
                    "training_folder": f"{ROOT}/output",
                    "sqlite_db_path": "./aitk_db.db",
                    "device": "cuda",
                    "trigger_word": trigger_word,
                    "network": {"type": "lora", "linear": 32, "linear_alpha": 32},
                    "save": {
                        "dtype": "bf16",
                        "save_every": 250,
                        "max_step_saves_to_keep": 4,
                        "save_format": "diffusers",
                        "push_to_hub": False,
                    },
                    "datasets": [
                        {
                            "folder_path": f"{ROOT}/datasets/{dataset}",
                            "caption_ext": "txt",
                            "caption_dropout_rate": 0.05,
                            "resolution": resolution,
                            "default_caption": "",
                        }
                    ],
                    "train": {
                        "batch_size": 1,
                        "steps": steps,
                        "gradient_accumulation": 1,
                        "train_unet": True,
                        "train_text_encoder": False,
                        "gradient_checkpointing": True,
                        "noise_scheduler": scheduler,
                        "optimizer": "adamw8bit",
                        "lr": 1e-4,
                        "dtype": "bf16",
                    },
                    "logging": {"log_every": 1, "use_ui_logger": True},
                    "model": model,
                    "sample": {
                        "sampler": scheduler,
                        "sample_every": 250,
                        "width": resolution[0],
                        "height": resolution[0],
                        "samples": [{"prompt": trigger_word}],
                        "seed": 42,
                        "guidance_scale": guidance_scale,
                        "sample_steps": 20,
                    },
                }
            ],
        },
        "meta": {"name": "[name]", "version": "1.0"},
    }


async def train(host, name, dataset, trigger_word, model, scheduler, resolution, guidance_scale, steps=2000):
    """Start een LoRA-training en geeft het job-id. `name` moet uniek zijn op de node (anders 409).

    Het basismodel kiest de applicatie:
      model: het model-blok van ai-toolkit, bv. {"name_or_path": "<hf-repo>", "arch": "<arch>",
             "quantize": False, "quantize_te": False}
      scheduler: noise scheduler en sampler, bv. "ddpm" of "flowmatch"
      resolution: trainingsresoluties, bv. [512] of [512, 768, 1024]; de eerste is ook de samplegrootte
      guidance_scale: voor de tussentijdse samples
    """
    config = _job_config(name, dataset, trigger_word, model, scheduler, resolution, guidance_scale, steps)
    job = await _post(host, "/api/jobs", json={"name": name, "gpu_ids": GPU, "job_config": config})
    # Eerst in de wachtrij zetten: dan telt de node als busy() en sturen pick_node's er niets meer heen.
    await _get(host, f"/api/jobs/{job['id']}/start")
    await imagegen.unload(host)  # wacht ook op beeldtaken die al in de wachtrij stonden
    await ollama.unload(host)
    await _get(host, f"/api/queue/{GPU}/start")  # zonder dit traint er niets
    return job["id"]


async def job(host, job_id):
    """Stand van een job. status: queued, running, stopping, completed, error of stopped. progress: 0 tot 1."""
    j = await _get(host, "/api/jobs", params={"id": job_id})
    if j is None:
        raise LookupError(f"job {job_id} bestaat niet op {host}")
    j["job_config"] = json.loads(j["job_config"])
    steps = j["job_config"]["config"]["process"][0]["train"]["steps"]
    j["progress"] = (j["step"] or 0) / steps
    return j


async def download_lora(host, job_id):
    """Haalt de eind-LoRA op naar LORA_DIR/<sha256>.safetensors.

    Geeft sha256, base_model en trigger_word terug, rechtstreeks uit de trainingsconfig (niet overtypen).
    """
    j = await job(host, job_id)
    files = (await _get(host, f"/api/jobs/{job_id}/files"))["files"]
    path = next((f["path"] for f in files if f["path"].endswith(f"/{j['name']}.safetensors")), None)
    if path is None:
        raise FileNotFoundError(f"geen eindversie van {j['name']} op {host} (status {j['status']})")

    imagegen.LORA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = imagegen.LORA_DIR / f".{job_id}.part"
    sha = hashlib.sha256()
    async with client.stream("GET", _url(host, "/api/files/" + quote(path, safe=""))) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            async for chunk in r.aiter_bytes():
                sha.update(chunk)
                f.write(chunk)
    digest = sha.hexdigest()
    tmp.replace(imagegen.LORA_DIR / f"{digest}.safetensors")

    process = j["job_config"]["config"]["process"][0]
    return {
        "sha256": digest,
        "base_model": process["model"]["name_or_path"],
        "trigger_word": process["trigger_word"],
    }


async def delete_job(host, job_id):
    """Verwijdert de job en de hele outputmap op de node."""
    await _get(host, f"/api/jobs/{job_id}/delete")


async def delete_dataset(host, name):
    await _post(host, "/api/datasets/delete", json={"name": name})


async def busy(host):
    """True als er een training loopt of klaarstaat. Dan geen beeld- of chattaken naar deze node."""
    return bool((await _get(host, "/api/jobs", params={"only_active": "true"}))["jobs"])


async def pick_node():
    """Node met de minste actieve trainingen, daarna de kortste beeldwachtrij."""

    async def score(h):
        active = len((await _get(h, "/api/jobs", params={"only_active": "true"}))["jobs"])
        s = await imagegen.status(h)
        return (active, len(s["queue"]) + (s["state"] != "idle"))

    scores = await asyncio.gather(*(score(h) for h in HOSTS), return_exceptions=True)
    alive = [(sc, h) for sc, h in zip(scores, HOSTS) if not isinstance(sc, BaseException)]
    if not alive:
        raise RuntimeError("geen ai-toolkit-node beschikbaar")
    return min(alive)[1]
