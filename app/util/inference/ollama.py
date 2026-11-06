"""Client voor Ollama (chat-assistent en sparringpartner), poort 11434 op elke node.

Ollama heeft geen auth en geen TLS: poort 11434 mag alleen open zijn voor de backend (firewall/VPN).
"""

import asyncio
import os

import httpx

HOSTS = [h.strip() for h in os.environ.get("INFERENCE_HOSTS", "").split(",") if h.strip()]
PORT = 11434

client = httpx.AsyncClient(timeout=300)  # eerste vraag laadt het model, dat duurt even


def _url(host, path):
    return f"http://{host}:{PORT}{path}"


def _tag(model):
    return model if ":" in model else f"{model}:latest"


async def _get(host, path):
    r = await client.get(_url(host, path))
    r.raise_for_status()
    return r.json()


async def chat(host, model, messages, **extra):
    """messages: [{"role": "user", "content": "..."}]. extra gaat mee, bv. options={...} of format="json"."""
    r = await client.post(
        _url(host, "/api/chat"), json={"model": model, "messages": messages, "stream": False, **extra}
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


async def models(host):
    return [m["name"] for m in (await _get(host, "/api/tags"))["models"]]


async def loaded(host):
    return [m["name"] for m in (await _get(host, "/api/ps"))["models"]]


async def unload(host):
    """Haalt alle Ollama-modellen van de GPU, bv. voor een training."""
    for m in await loaded(host):
        r = await client.post(_url(host, "/api/generate"), json={"model": m, "keep_alive": 0})
        r.raise_for_status()


async def pick_node(model):
    """Eerst een node waar het model al geladen is, dan waar het gedownload is. Nodes die trainen slaan we over."""
    from app.util.inference import toolkit  # hier, want toolkit importeert deze module

    model = _tag(model)

    async def score(h):
        if await toolkit.busy(h):
            raise RuntimeError("traint")
        if model in map(_tag, await loaded(h)):
            return 0
        return 1 if model in map(_tag, await models(h)) else 2

    scores = await asyncio.gather(*(score(h) for h in HOSTS), return_exceptions=True)
    alive = [(sc, h) for sc, h in zip(scores, HOSTS) if not isinstance(sc, BaseException)]
    if not alive:
        raise RuntimeError("geen Ollama-node beschikbaar")
    return min(alive)[1]
