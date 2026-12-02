"""Client voor Ollama (chat-assistent en sparringpartner), poort 11434 op elke node.

Een node is een index in imagegen.HOSTS. Ollama heeft geen wachtwoord: alleen de backend mag erbij
kunnen (firewall/VPN).
"""

import asyncio
import difflib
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


MANIFEST = {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}
# [hf.co/gebruiker/repo | [namespace/]naam][:tag]; dezelfde vorm als ChatModelIn in app/routes/ai.py
MODEL_NAME = re.compile(r"(hf\.co/[\w.-]+/[\w.-]+|[\w.-]+(?:/[\w.-]+)?)(?::([\w.-]+))?")


async def _manifest(url):
    """De manifest uit een register (Ollama of Hugging Face): (statuscode, totale grootte in bytes of de fouttekst)."""
    r = await client.get(url, headers=MANIFEST, follow_redirects=True, timeout=10)
    if r.status_code != 200:
        return r.status_code, r.text
    return 200, sum(layer["size"] for layer in r.json()["layers"])


async def lookup(name):
    """Bestaat dit taalmodel op ollama.com of Hugging Face? Leest alleen de manifest, downloadt niets.
    Geeft {source, name (zo toevoegen), found, url?, size?, vision?, tools?, versions?, reason?, suggestion?}.
    vision/tools None = onbekend: Hugging Face zegt het niet, dat blijkt pas na het downloaden (models.add_chat_model).
    Netwerkfout: httpx.HTTPError."""
    name = re.sub(r"^(https?://)?(www\.)?(huggingface\.co|hf\.co)/", "hf.co/", name.strip())
    match = MODEL_NAME.fullmatch(name)
    repo, tag = match.groups() if match else ("", None)
    if not match or ".." in name or (repo.startswith("hf.co/") and repo.count("/") != 2):
        return {"found": False, "reason": "Dit is geen geldige modelnaam."}

    if repo.startswith("hf.co/"):
        path = repo.removeprefix("hf.co/")
        found = {"source": "huggingface", "name": f"{repo}:{tag or 'latest'}", "url": f"https://huggingface.co/{path}"}
        status, size = await _manifest(f"https://hf.co/v2/{path}/manifests/{tag or 'latest'}")
        if status == 400 and "quantization" in size:  # "The specified tag is not a valid quantization scheme"
            return found | {"found": False, "reason": f"Versie {tag} bestaat niet in deze repo. Laat de versie weg voor "
                                                      "de standaard, of kies er een op Hugging Face."}
        if status == 400:  # "Repository is not GGUF or is not compatible with llama.cpp"
            return found | {"found": False, "reason": "Dit model is geen GGUF-bestand, dus Ollama kan het niet draaien."}
        if status in (401, 404):  # een repo die niet bestaat geeft 401
            return found | {"found": False, "reason": "Niet gevonden op Hugging Face."}
        if status != 200:
            raise httpx.HTTPError(f"Hugging Face gaf {status}")
        return found | {"found": True, "size": size, "vision": None, "tools": None}

    catalog = await library()
    versions = [n for n in catalog if n.startswith(repo + ":")]
    path = repo if "/" in repo else f"library/{repo}"
    registry = f"https://registry.ollama.ai/v2/{path}/manifests/"
    if not tag and versions:  # "qwen3-vl" zonder maat: laat kiezen in plaats van stilletjes :latest te pakken
        sizes = await asyncio.gather(*(_manifest(registry + v.split(":", 1)[1]) for v in versions))
        return {"source": "ollama", "name": repo, "found": True, "url": f"https://ollama.com/{path}",
                "versions": [{"name": v, "size": size if status == 200 else None} for v, (status, size) in zip(versions, sizes)]}

    found = {"source": "ollama", "name": f"{repo}:{tag or 'latest'}", "url": f"https://ollama.com/{path}"}
    status, size = await _manifest(registry + (tag or "latest"))
    if status == 404:
        close = difflib.get_close_matches(found["name"], catalog, n=1)
        return found | {"found": False, "reason": "Niet gevonden op Ollama.", "suggestion": close[0] if close else None}
    if status != 200:
        raise httpx.HTTPError(f"Ollama gaf {status}")
    # De manifest zegt het niet betrouwbaar (qwen2.5vl ziet beelden zonder projector-laag): de labels op ollama.com wel.
    page = await client.get(found["url"], timeout=10)
    labels = set(re.findall(r"bg-indigo-50[^>]*>\s*(\w+)\s*<", page.text)) if page.status_code == 200 else None
    return found | {"found": True, "size": size,
                    "vision": None if labels is None else "vision" in labels,
                    "tools": None if labels is None else "tools" in labels}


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
