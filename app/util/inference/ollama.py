"""Client voor Ollama (chat-assistent en sparringpartner).

Een node is een index, net als in imagegen. OLLAMA_URLS volgt de volgorde van INFERENCE_URLS; laat een
plek leeg voor een node zonder Ollama (AMD op Windows). Ollama heeft geen wachtwoord: alleen de backend
mag erbij kunnen (lokaal netwerk of proxy).
"""

import asyncio
import os

import httpx

from app.util.inference.imagegen import node_urls

URLS = node_urls("OLLAMA_URLS", "INFERENCE_URLS", port=11434)  # leeg = zelfde IP's als de inference-server
NODES = [n for n, u in enumerate(URLS) if u]

client = httpx.AsyncClient(timeout=300)  # eerste vraag laadt het model, dat duurt even


def _url(node, path):
    return URLS[node] + path


def _tag(model):
    return model if ":" in model else f"{model}:latest"


async def _get(node, path):
    r = await client.get(_url(node, path))
    r.raise_for_status()
    return r.json()


async def chat(node, model, messages, **extra):
    """messages: [{"role": "user", "content": "..."}]. extra gaat mee, bv. options={...} of format="json"."""
    r = await client.post(
        _url(node, "/api/chat"), json={"model": model, "messages": messages, "stream": False, **extra}
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


async def models(node):
    return [m["name"] for m in (await _get(node, "/api/tags"))["models"]]


async def loaded(node):
    return [m["name"] for m in (await _get(node, "/api/ps"))["models"]]


async def unload(node):
    """Haalt alle Ollama-modellen van de GPU, bv. voor een training."""
    if node not in NODES:
        return
    for m in await loaded(node):
        r = await client.post(_url(node, "/api/generate"), json={"model": m, "keep_alive": 0})
        r.raise_for_status()


async def pick_node(model):
    """Eerst een node waar het model al geladen is, dan waar het gedownload is. Nodes die trainen slaan we over."""
    from app.util.inference import toolkit  # hier, want toolkit importeert deze module

    model = _tag(model)

    async def score(n):
        if await toolkit.busy(n):
            raise RuntimeError("traint")
        if model in map(_tag, await loaded(n)):
            return 0
        return 1 if model in map(_tag, await models(n)) else 2

    scores = await asyncio.gather(*(score(n) for n in NODES), return_exceptions=True)
    alive = [(sc, n) for sc, n in zip(scores, NODES) if not isinstance(sc, BaseException)]
    if not alive:
        raise RuntimeError("geen Ollama-node beschikbaar")
    return min(alive)[1]
