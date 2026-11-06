"""Client voor onze eigen inference-server (beeldgeneratie met LoRA), poort 8000 op elke node.

Elke functie krijgt een `host` uit HOSTS mee. Kies er een met `pick_node(model)`.
LoRA's staan in de backend als LORA_DIR/<sha256>.safetensors; de sha is ook het id op de node.
"""

import asyncio
import base64
import os
import ssl
from pathlib import Path

import httpx

HOSTS = [h.strip() for h in os.environ.get("INFERENCE_HOSTS", "").split(",") if h.strip()]
PORT = 8000
LORA_DIR = Path(os.environ.get("LORA_DIR", "data/loras"))

_cert = os.environ.get("INFERENCE_CERT")  # bundel van alle node-certs (cat node*.pem)
client = httpx.AsyncClient(
    headers={"Authorization": f"Bearer {os.environ.get('INFERENCE_API_KEY', '')}"},
    verify=ssl.create_default_context(cafile=_cert) if _cert else True,
    timeout=60,  # de server antwoordt altijd binnen 30 s, daarna 202
)


class InferenceError(Exception):
    """Fout van de server. Kijk naar `code` (bv. queue_full, lora_incompatible), niet naar `message`."""

    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


def _url(host, path):
    return f"https://{host}:{PORT}{path}"


def _check(r):
    if r.status_code >= 400:
        try:
            err = r.json()["error"]
        except (ValueError, KeyError, TypeError):
            err = {"code": "unknown", "message": r.text}
        raise InferenceError(r.status_code, err.get("code"), err.get("message"))
    return r


async def _wait(host, r):
    """Volgt een 202 tot de taak klaar is. Blijf vragen: zonder vraag vervalt een taak na 5 minuten."""
    while _check(r).status_code == 202:
        await asyncio.sleep(float(r.headers.get("Retry-After", 2)))
        r = await client.get(_url(host, f"/v1/images/generations/{r.json()['id']}"))
    return r.json()


async def generate(host, model, prompt, loras=(), **params):
    """Maakt beelden en geeft PNG-bytes terug.

    loras: [(sha, scale), ...], maximaal 3. Ontbreekt een LoRA op de node, dan uploaden we en proberen
    we het nog één keer. params gaan ongewijzigd mee: n, size, seed, steps, guidance_scale, negative_prompt.
    """
    body = {"model": model, "prompt": prompt, **params}
    if loras:
        body["image_loras"] = [{"path": sha, "scale": scale} for sha, scale in loras]
    url = _url(host, "/v1/images/generations")
    try:
        result = await _wait(host, await client.post(url, json=body))
    except InferenceError as e:
        if e.code != "lora_not_found":
            raise
        for sha, _ in loras:  # upload is idempotent, dus gewoon alles opnieuw
            await upload_lora(host, sha)
        result = await _wait(host, await client.post(url, json=body))
    return [base64.b64decode(d["b64_json"]) for d in result["data"]]


async def upload_lora(host, sha):
    data = await asyncio.to_thread((LORA_DIR / f"{sha}.safetensors").read_bytes)
    return _check(await client.post(_url(host, "/v1/loras"), content=data)).json()["id"]


async def delete_lora(sha):
    """Verwijdert de LoRA van alle nodes (AVG). Probeert ze allemaal en gooit daarna de eerste fout."""

    async def one(h):
        return _check(await client.delete(_url(h, f"/v1/loras/{sha}"))).json()["deleted"]

    for res in await asyncio.gather(*(one(h) for h in HOSTS), return_exceptions=True):
        if isinstance(res, BaseException):
            raise res


async def status(host):
    return _check(await client.get(_url(host, "/v1/status"))).json()


async def models(host):
    return [m["id"] for m in _check(await client.get(_url(host, "/v1/models"))).json()["data"]]


async def unload(host):
    """Haalt het model van de GPU. Sluit achteraan in de wachtrij aan, dus wacht ook op de taken ervoor."""
    return await _wait(host, await client.post(_url(host, "/v1/unload")))


async def health(host):
    try:
        return (await client.get(_url(host, "/health"), timeout=5)).status_code == 200
    except httpx.HTTPError:
        return False


async def pick_node(model):
    """Node-keuze uit de README: model (straks) geladen > model gedownload > rest, daarna kortste wachtrij.

    Nodes die trainen of niet antwoorden slaan we over.
    """
    from app.util.inference import toolkit  # hier, want toolkit importeert deze module

    async def score(h):
        if await toolkit.busy(h):
            raise RuntimeError("traint")
        s = await status(h)
        warm = (s["queue"][-1] if s["queue"] else s["loaded_model"]) == model
        downloaded = warm or model in await models(h)
        return (not warm, not downloaded, len(s["queue"]) + (s["state"] != "idle"))

    scores = await asyncio.gather(*(score(h) for h in HOSTS), return_exceptions=True)
    alive = [(sc, h) for sc, h in zip(scores, HOSTS) if not isinstance(sc, BaseException)]
    if not alive:
        raise InferenceError(503, "no_node", "geen inference-node beschikbaar")
    return min(alive)[1]
