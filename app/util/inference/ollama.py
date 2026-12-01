"""Client voor Ollama (chat-assistent en sparringpartner), poort 11434 op elke node.

Een node is een index in imagegen.HOSTS. Ollama heeft geen wachtwoord: alleen de backend mag erbij
kunnen (firewall/VPN).
"""

import asyncio
import json
import logging
import re
import time

import httpx

from app.util.inference.imagegen import HOSTS, NODES

log = logging.getLogger(__name__)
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


async def suitable(node, model):
    """Kan de sparringpartner dit model gebruiken? Het moet tools aanroepen en beelden zien."""
    r = await client.post(_url(node, "/api/show"), json={"model": model})
    return r.status_code == 200 and {"tools", "vision"} <= set(r.json().get("capabilities", []))


async def chat_models(node):
    names = await models(node)
    ok = await asyncio.gather(*(suitable(node, m) for m in names))
    return [m for m, good in zip(names, ok) if good]


LIBRARY_URL = "https://ollama.com/search?c=vision&c=tools&page={}"  # alleen modellen met beelden én tools
LIBRARY_SECONDS = 24 * 3600
LIBRARY_PAGES = 30  # noodrem als ollama.com nooit een lege pagina geeft
_library = (0.0, [])  # (wanneer opgehaald, namen)


def _parse_library(html):
    """Namen met maat uit een zoekpagina van ollama.com, bv. ["qwen3-vl:4b", "qwen3-vl:8b"]. Geen maat-tag = kale
    naam; modellen met tag "cloud" draaien niet op onze GPU en slaan we over."""
    names = []
    for block in html.split('href="/library/')[1:]:
        name, block = block.split('"', 1)[0], block.split("</a>", 1)[0]
        if ">cloud<" in block:
            continue
        sizes = re.findall(r"bg-\[#ddf4ff\][^>]*>\s*([\w.-]+)\s*<", block)
        names += [f"{name}:{s}" for s in sizes] or [name]
    return names


async def library():
    """Taalmodellen uit de Ollama-bibliotheek die de sparringpartner kan gebruiken, een dag gecachet.
    shortcut: HTML van ollama.com uitlezen (er is geen API); verandert de opmaak, dan wordt de lijst leeg en blijft
    toevoegen met de hand werken. Mislukt ophalen: de vorige lijst."""
    global _library
    fetched, names = _library
    if time.monotonic() - fetched < LIBRARY_SECONDS and names:
        return names
    found = []
    try:
        for page in range(1, LIBRARY_PAGES + 1):
            # Zonder HX-Request stuurt ollama.com elke pagina na de eerste terug naar pagina 1.
            r = await client.get(LIBRARY_URL.format(page), headers={"HX-Request": "true"}, timeout=20)
            r.raise_for_status()
            new = _parse_library(r.text)
            if not new:
                break
            found += new
    except httpx.HTTPError as e:
        log.warning("Ollama-bibliotheek niet opgehaald: %s", e)
        return names
    _library = (time.monotonic(), list(dict.fromkeys(found)))
    return _library[1]


async def pull(node, model, progress):
    """Downloadt het model naar de node. progress(0..1) na elke stap. Geeft Ollama's fouttekst of None."""
    async with client.stream("POST", _url(node, "/api/pull"), json={"model": model}, timeout=None) as r:
        if r.status_code >= 400:
            await r.aread()
            return r.json().get("error", r.text) if r.headers.get("content-type", "").startswith("application/json") else r.text
        async for line in r.aiter_lines():
            step = json.loads(line) if line.strip() else {}
            if "error" in step:
                return step["error"]
            if step.get("total"):
                progress(step.get("completed", 0) / step["total"])
    return None


async def delete(node, model):
    (await client.request("DELETE", _url(node, "/api/delete"), json={"model": model})).raise_for_status()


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
