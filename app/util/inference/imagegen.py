"""Client voor onze eigen inference-server (beeldgeneratie met LoRA).

Een node is een index in HOSTS. Een node draait een of meer van: deze server (poort 8000), Ollama (11434)
en ai-toolkit (8675). Elke client checkt zelf of zijn service er is: weigert de host de verbinding, dan
draait die service daar niet. `nodes.services()` geeft het overzicht. Kies een node met `pick_node(model)`.
LoRA's staan in de backend als LORA_DIR/<sha256>.safetensors; de sha is ook het id op de node.
"""

import asyncio
import base64
import os
from pathlib import Path

import httpx

# Per node een IP (lokaal netwerk, http) of een adres met scheme, bv. https://node1.example.nl
HOSTS = [
    h if "://" in h else f"http://{h}"
    for h in (h.strip().rstrip("/") for h in os.environ.get("INFERENCE_HOSTS", "").split(","))
    if h
]
NODES = range(len(HOSTS))
PORT = int(os.environ.get("INFERENCE_PORT", 8000))  # anders als de backend op dezelfde machine al 8000 heeft
LORA_DIR = Path(os.environ.get("LORA_DIR", "data/loras"))

client = httpx.AsyncClient(
    headers={"Authorization": f"Bearer {os.environ.get('INFERENCE_API_KEY', '')}"},
    timeout=60,  # de server antwoordt altijd binnen 30 s, daarna 202
)


class InferenceError(Exception):
    """Fout van de server. Kijk naar `code` (bv. queue_full, lora_incompatible), niet naar `message`."""

    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


def _url(node, path):
    return f"{HOSTS[node]}:{PORT}{path}"


def _check(r):
    if r.status_code >= 400:
        try:
            err = r.json()["error"]
        except (ValueError, KeyError, TypeError):
            err = {"code": "unknown", "message": r.text}
        raise InferenceError(r.status_code, err.get("code"), err.get("message"))
    return r


async def _wait(node, r):
    """Volgt een 202 tot de taak klaar is. Blijf vragen: zonder vraag vervalt een taak na 5 minuten."""
    while _check(r).status_code == 202:
        await asyncio.sleep(float(r.headers.get("Retry-After", 2)))
        r = await client.get(_url(node, f"/v1/images/generations/{r.json()['id']}"))
    return r.json()


async def _submit(node, path, body=None):
    """POST en volg de 202's. Bij job_not_found (verlopen of node herstart, bv. na te weinig RAM)
    sturen we de aanvraag nog één keer."""
    for attempt in (1, 2):
        try:
            return await _wait(node, await client.post(_url(node, path), json=body))
        except InferenceError as e:
            if e.code != "job_not_found" or attempt == 2:
                raise


async def generate(node, model, prompt, loras=(), **params):
    """Maakt beelden en geeft PNG-bytes terug.

    loras: [(sha, scale), ...], maximaal 3. Ontbreekt een LoRA op de node, dan uploaden we en proberen
    we het nog één keer. params gaan ongewijzigd mee: n, size, width, height, seed, steps,
    guidance_scale, negative_prompt. Onbekende velden geven 400 invalid_request.
    """
    body = {"model": model, "prompt": prompt, **params}
    if loras:
        body["image_loras"] = [{"path": sha, "scale": scale} for sha, scale in loras]
    try:
        result = await _submit(node, "/v1/images/generations", body)
    except InferenceError as e:
        if e.code != "lora_not_found":
            raise
        for sha, _ in loras:  # upload is idempotent, dus gewoon alles opnieuw
            await upload_lora(node, sha)
        result = await _submit(node, "/v1/images/generations", body)
    return [base64.b64decode(d["b64_json"]) for d in result["data"]]


async def upload_lora(node, sha):
    """Het bestand zelf als body (geen multipart); httpx zet de verplichte Content-Length."""
    data = await asyncio.to_thread((LORA_DIR / f"{sha}.safetensors").read_bytes)
    return _check(await client.post(_url(node, "/v1/loras"), content=data)).json()["id"]


async def delete_lora(sha):
    """Verwijdert de LoRA van alle nodes (AVG). Probeert ze allemaal en gooit daarna de eerste fout."""

    async def one(n):
        try:
            return _check(await client.delete(_url(n, f"/v1/loras/{sha}"))).json()["deleted"]
        except httpx.ConnectError:  # geen server = geen container = LoRA-geheugen (tmpfs) is al leeg
            return False

    for res in await asyncio.gather(*(one(n) for n in NODES), return_exceptions=True):
        if isinstance(res, BaseException):
            raise res


async def status(node):
    return _check(await client.get(_url(node, "/v1/status"))).json()


async def models(node):
    return [m["id"] for m in _check(await client.get(_url(node, "/v1/models"))).json()["data"]]


async def unload(node):
    """Haalt het model van de GPU. Sluit achteraan in de wachtrij aan, dus wacht ook op de taken ervoor.
    Geen inference-server op de node: niets te doen."""
    try:
        return await _submit(node, "/v1/unload")
    except httpx.ConnectError:
        return None


async def health(node):
    try:
        return (await client.get(_url(node, "/health"), timeout=5)).status_code == 200
    except httpx.HTTPError:
        return False


async def pick_node(model, loras=()):
    """Node-keuze uit de docs: model (straks) geladen > model gedownload > rest, daarna kortste wachtrij,
    daarna een node die de LoRA's (shas) al heeft. Nodes die trainen of niet antwoorden slaan we over.
    """
    from app.util.inference import toolkit  # hier, want toolkit importeert deze module

    async def score(n):
        if await toolkit.busy(n):
            raise RuntimeError("traint")
        s = await status(n)
        warm = (s["queue"][-1] if s["queue"] else s["loaded_model"]) == model  # None in queue = unload
        downloaded = warm or model in await models(n)
        missing = sum(sha not in s["loras"] for sha in loras)
        return (not warm, not downloaded, len(s["queue"]) + (s["state"] != "idle"), missing)

    scores = await asyncio.gather(*(score(n) for n in NODES), return_exceptions=True)
    alive = [(sc, n) for sc, n in zip(scores, NODES) if not isinstance(sc, BaseException)]
    if not alive:
        raise InferenceError(503, "no_node", "geen inference-node beschikbaar")
    return min(alive)[1]
