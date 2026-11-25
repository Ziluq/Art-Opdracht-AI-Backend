"""Client voor Ollama (chat-assistent en sparringpartner), poort 11434 op elke node.

Een node is een index in imagegen.HOSTS. Ollama heeft geen wachtwoord: alleen de backend mag erbij
kunnen (firewall/VPN).
"""

import asyncio
import os

import httpx

from app.util.inference.imagegen import HOSTS, NODES

PORT = 11434

client = httpx.AsyncClient(timeout=300)  # eerste vraag laadt het model, dat duurt even


def _url(node, path):
    return f"{HOSTS[node]}:{PORT}{path}"


def _tag(model):
    return model if ":" in model else f"{model}:latest"


async def _get(node, path):
    r = await client.get(_url(node, path))
    r.raise_for_status()
    return r.json()


async def chat(node, model, messages, **extra):
    """messages: [{"role": "user", "content": "...", "images": [b64]?}]. extra gaat mee, bv. tools=[...],
    think=False of format="json". Geeft het antwoordbericht: {"role", "content", "tool_calls"?}."""
    r = await client.post(
        _url(node, "/api/chat"), json={"model": model, "messages": messages, "stream": False, **extra}
    )
    r.raise_for_status()
    return r.json()["message"]


async def models(node):
    return [m["name"] for m in (await _get(node, "/api/tags"))["models"]]


async def loaded(node):
    return [m["name"] for m in (await _get(node, "/api/ps"))["models"]]


async def available(node):
    try:
        return (await client.get(_url(node, "/api/version"), timeout=5)).status_code == 200
    except httpx.HTTPError:
        return False


async def unload(node):
    """Haalt alle Ollama-modellen van de GPU, bv. voor een training. Geen Ollama op de node: niets te doen."""
    try:
        models = await loaded(node)
    except httpx.ConnectError:
        return
    for m in models:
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
