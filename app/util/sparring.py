"""De sparringpartner: één taalmodel dat het portfolio van de student als spiegel gebruikt.

Een chattaak uit de wachtrij (app.util.scheduler) draait `run`: het model krijgt het gesprek en drie tools
(analyseren, beelden maken, beelden tonen), roept die zelf aan, en zijn antwoord komt met de bijlagen in
conversations.messages. De student ziet de bijlagen als beelden naast elkaar.

Eén GPU per node: vóór een beeld gaat het taalmodel van de GPU, vóór de volgende vraag het beeldmodel.
Opgeslagen bericht = Ollama-bericht (role, content, tool_calls, tool_name) plus `attachments` en `meta` voor de UI.
"""

import asyncio
import base64
import io
import json
import logging
import os
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from PIL import Image

from app.util import store, trainer
from app.util.inference import imagegen, ollama
from app.util.trainer import TaskFailed

log = logging.getLogger(__name__)

CHAT_MODEL = os.environ.get("CHAT_MODEL", "qwen3-vl:8b")  # moet tools kunnen aanroepen en beelden zien
OPTIONS = {"num_ctx": 16384}  # de analyse van 30 werken past niet in Ollama's standaard 4096 tokens
MAX_ROUNDS = 5  # zo vaak mag het model per vraag tools aanroepen
MAX_WORKS = 30
MAX_SHOWN = 6
MAX_SCALE = 2.0
RETRY_SECONDS = 10  # de beeldserver kan tot 4, maar daarboven 2 wordt het ruis

SYSTEM = """Je bent de sparringpartner van een kunststudent van Fontys Kunst & Design. Je bent een spiegel: je laat
zien wat er steeds terugkomt in het eigen werk van de student en je stelt daar vragen over. Je geeft geen oordeel
(niet mooi of lelijk, niet goed of fout) en je maakt geen kant-en-klaar eindresultaat.

Regels:
- Antwoord in het Nederlands, in hoogstens vier zinnen, en eindig met één open vraag. Spreek de student aan met
  "je", nooit met "u".
- Noem werken bij hun titel. Noem nooit id's, toolnamen of andere technische details aan de student.
- Roep elke tool hoogstens één keer per vraag aan met dezelfde argumenten.
- Vraagt de student om een beeld, een richting of een nieuw stuk, roep dan eerst genereer_beelden aan en antwoord
  pas daarna. Beschrijf nooit alleen in woorden wat je zou kunnen maken.
- Onderbouw elke observatie met bewijs: laat werk uit het portfolio zien (toon_beelden) of maak beelden
  (genereer_beelden). Zeg niets over het werk zonder dat bewijs.
- Na genereer_beelden en toon_beelden zie je de beelden zelf. Ga uit van wat je echt in die beelden ziet, niet van
  je prompt. Beelden van genereer_beelden heb jij gemaakt: noem ze nooit het werk van de student.
- Wees uitdagend maar veilig: breng wat je ziet als observatie ("ik zie vaak ..."), nooit als kritiek.
- Wijst de student een observatie af ("dat herken ik niet"), dan heeft de student daar recht op. Herhaal of
  verdedig je observatie niet en zeg niet dat het toch in het werk zit. Erken het kort en vraag wat de student
  zelf ziet, of wat hij met die keuze bedoelde.
- Brengt de student een idee of thema in, verken het samen: maak beelden in een paar richtingen en vraag welke
  context bij het idee hoort.

Werkvormen:
- Patronen benoemen: toon_beelden met de werken uit het portfolio waarin het patroon zit.
- Stijl uitvergroten: genereer_beelden met sterktes [1.5] of [2], zodat gewoontes overdreven zichtbaar worden.
- Met en zonder LoRA: genereer_beelden met sterktes [0, 1], dus dezelfde prompt en seed.
- Ruimte laten zien: genereer_beelden met een onderwerp, kleur of techniek die níet in het portfolio staat.
- Verder bouwen op eerder werk: genereer_beelden met onderwerpen en kleuren die wél in het portfolio staan.
- Idee onderzoeken: genereer_beelden voor een paar varianten van het idee.
Schrijf de prompt voor genereer_beelden in het Engels."""

# Het portfolio gaat als al gedane analyse vooraan in het gesprek (een nep tool-aanroep + resultaat). Gemeten met
# qwen3-vl:4b-instruct op "laat een richting zien" / "maak een nieuw stuk", 10x de eerste stap:
#   analyse als tool die het model zelf aanroept: 3/10 een beeld, en nooit analyse én beeld (verzon dan titels)
#   portfolio in de systeemprompt (voor of na de regels, kort of lang): 0/10, het ging erover praten
#   portfolio als al gedane analyse: 7/10, met echte titels. Een tool-aanroep in het gesprek zet het model aan tot meer.
PORTFOLIO_ASK = "Bekijk mijn portfolio."
PORTFOLIO_DONE = "Ik heb je portfolio bekeken."

# De knop "Dat herken ik niet" (SP-04). Een 8B-model verdedigt zich anders vaak; een instructie vlak voor het
# antwoord volgt het wel. Alleen voor deze beurt, niet opgeslagen. Achter het bericht van de student, niet als eigen
# system-bericht: Qwen3.8 weigert een system-bericht dat niet vooraan staat ("System message must be at the beginning").
REJECT = "Dat herken ik niet"
REJECT_HINT = (
    "De student herkent je laatste observatie niet. Dat mag. Herhaal of verdedig je observatie niet en roep geen "
    "tools aan. Erken het in één zin en stel één open vraag over wat de student zelf in het werk ziet of bedoelde."
)

# Zonder werk verzon het model observaties ("je werkt vaak met donkere kleuren") op een simpele "Hoi". Dit feit
# hoort in de systeemprompt, net als NO_LORA. Gemeten (qwen3-vl:4b-instruct, 10x "maak een kat"): hier 10/10 een
# beeld; als extra system-bericht achteraan 0/10, want dan beloofde het model het beeld alleen in tekst.
EMPTY_PORTFOLIO = (
    "\n\nHet portfolio van deze student is nog leeg: je hebt nog geen enkel werk van de student gezien. Zeg dus "
    "niets over het werk, de kleuren of de stijl van de student. Beelden maken met genereer_beelden kan wel."
)

# Een LoRA waarvan alle werken uit het portfolio verwijderd zijn: de student heeft wel werk, het model kent het niet.
LORA_WORKS_GONE = (
    "\n\nDe werken waarop deze LoRA getraind is, staan niet meer in het portfolio: je hebt geen enkel werk van de "
    "student gezien. Zeg dus niets over het werk, de kleuren of de stijl van de student. Beelden maken met "
    "genereer_beelden kan wel."
)

NO_LORA ="\n\nDeze student heeft voor dit gesprek geen LoRA gekozen: genereer_beelden kan alleen met sterkte 0."

DESCRIBE = (
    "Beschrijf dit kunstwerk feitelijk en zonder oordeel, in het Nederlands. Geef JSON met de sleutels kleur, "
    "textuur, onderwerp en compositie, elk één korte zin."
)

TOOLS = [
    {"type": "function", "function": {
        "name": "genereer_beelden",
        "description": "Maakt één beeld per LoRA-sterkte, met dezelfde prompt en seed, en zet ze naast elkaar in "
                       "het gesprek. Sterkte 0 = zonder LoRA, 1 = de stijl van de student, 1.5 tot 2 = uitvergroot.",
        "parameters": {"type": "object", "required": ["prompt", "sterktes"], "properties": {
            "prompt": {"type": "string", "description": "Engelse beschrijving van het beeld"},
            "sterktes": {"type": "array", "items": {"type": "number"},
                         "description": "1 tot 4 sterktes tussen 0 en 2, bijvoorbeeld [0, 1]"},
        }},
    }},
    {"type": "function", "function": {
        "name": "toon_beelden",
        "description": "Zet werken uit het portfolio naast elkaar in het gesprek, als bewijs bij een observatie.",
        "parameters": {"type": "object", "required": ["werk_ids"], "properties": {
            "werk_ids": {"type": "array", "items": {"type": "string"},
                         "description": f"1 tot {MAX_SHOWN} id's uit het portfolio in je instructies"},
        }},
    }},
]

# Het model schreef soms een tool-aanroep als tekst ("Genereer_beelden met prompt: ...") en deed alsof er een beeld
# was. Een toolnaam hoort nooit bij de student: zo'n antwoord wordt TOOL_FAILED. Geen tweede poging, want een extra
# instructie achteraan gaf 0/10 tool-aanroepen. Beloftes ("ik maak een beeld") herkennen gaf valse alarmen op
# aanbiedingen ("dan maak ik beelden voor je"), en met EMPTY_PORTFOLIO in de systeemprompt kwamen ze niet meer voor.
TOOL_AS_TEXT = re.compile(r"\b(" + "|".join([t["function"]["name"] for t in TOOLS] + ["analyseer_portfolio"]) + r")\b",
                          re.IGNORECASE)
TOOL_FAILED = "Dat lukte me nu niet. Wil je het nog een keer vragen?"


def _fake(content):
    return bool(TOOL_AS_TEXT.search(content))


class ToolError(Exception):
    """Verkeerde aanroep door het model. De melding gaat terug naar het model, zodat het zich kan verbeteren."""


def palette(path, colors=5):
    """De meest gebruikte kleuren als [{"kleur": "#rrggbb", "aandeel": 0.4}, ...], grootste eerst."""
    with Image.open(path) as img:
        small = img.convert("RGB")
    small.thumbnail((128, 128))
    q = small.quantize(colors)
    rgb, counts = q.getpalette(), sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    return [{"kleur": "#%02x%02x%02x" % tuple(rgb[i * 3:i * 3 + 3]), "aandeel": round(c / total, 2)} for c, i in counts]


def _jpeg_b64(path, size=512):
    with Image.open(path) as img:
        img = img.convert("RGB")
    img.thumbnail((size, size))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def _for_model(m):
    """Alleen wat Ollama kent: attachments en meta zijn voor de UI."""
    return {k: m[k] for k in ("role", "content", "tool_calls", "tool_name") if k in m}


class _Turn:
    """Eén vraag van de student: het gesprek, de LoRA en welk model er nu op de GPU staat."""

    def __init__(self, task, node, conv):
        self.user_id, self.node, self.conv = task["user_id"], node, conv
        self.image_dir = Path(task["payload"]["image_dir"])
        self.lora = store.get_lora(self.user_id, conv["lora_id"]) if conv["lora_id"] else None
        self.works = store.list_works(self.user_id)
        if self.lora:  # met een LoRA bestaan alleen de werken waarop hij getraind is (analyse, tonen, bewijs)
            ids = set((self.lora["dataset_id"] or "").split(","))
            self.works = [w for w in self.works if w["id"] in ids]
        self.model = store.chat_model(self.user_id) or CHAT_MODEL  # gekozen in Instellingen
        self.chat_options = {name: m["settings"] for name, m in store.custom_models("chat").items()}
        self.image_model = trainer.chosen_model(self.user_id)
        self.on_gpu = None
        self.done = set()  # tool-aanroepen in deze beurt: het model herhaalt zich soms

    async def gpu(self, want):
        if self.on_gpu != want:
            await (ollama.unload if want == "image" else imagegen.unload)(self.node)
            self.on_gpu = want

    async def ask(self, messages, **extra):
        await self.gpu("llm")
        for attempt in (1, 2):
            try:
                # Eigen Ollama-opties uit Instellingen gaan voor; het standaardmodel heeft er nooit.
                options = {**OPTIONS, **self.chat_options.get(self.model, {})}
                return await ollama.chat(self.node, self.model, messages, think=False, options=options, **extra)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404 and self.model != CHAT_MODEL:
                    # Het gekozen model staat (niet meer) op deze node: de standaard in plaats van geen antwoord.
                    log.warning("taalmodel %s niet op node %s, %s gebruikt", self.model, self.node, CHAT_MODEL)
                    self.model = CHAT_MODEL
                    return await self.ask(messages, **extra)
                # Vlak na een training is de GPU soms nog niet vrij en kan Ollama het model niet laden (500).
                if e.response.status_code < 500 or attempt == 2:
                    raise
                log.warning("Ollama %s: %s, nog een keer", e.response.status_code, e.response.text[:300])
                await asyncio.sleep(RETRY_SECONDS)

    async def portfolio(self):
        """De analyse van het werk als al gedane tool-aanroep (zie PORTFOLIO_ASK): de werken van de LoRA (zonder
        LoRA: het hele portfolio). Een werk wordt één keer geanalyseerd, daarna komt het uit works.analysis.
        Geeft berichten voor vooraan in het gesprek; niet opgeslagen."""
        if not self.works:
            return []
        lines = []
        for w in self.works[:MAX_WORKS]:
            analysis = w["analysis"]
            if analysis is None:
                analysis = await self._analyse(w)
                store.set_work_analysis(self.user_id, w["id"], analysis)
            # Zonder hex-palet (het model gebruikt de kleurwoorden) en zonder lege velden.
            work = {"id": w["id"], "titel": w["title"], "medium": w["medium"], "tags": w["tags"],
                    "beschrijving_student": w["description"], **analysis}
            lines.append(json.dumps({k: v for k, v in work.items() if v and k != "palet"}, ensure_ascii=False))
        call = {"function": {"name": "analyseer_portfolio", "arguments": {}}}
        return [{"role": "user", "content": PORTFOLIO_ASK},
                {"role": "assistant", "content": "", "tool_calls": [call]},
                {"role": "tool", "tool_name": "analyseer_portfolio", "content": "\n".join(lines)},
                {"role": "assistant", "content": PORTFOLIO_DONE}]

    async def evidence(self, answer):
        """Bewijs bij een antwoord zonder beelden: de werken die het noemt, of als het er geen noemt en er in dit
        gesprek nog geen werk getoond is, de werken van de LoRA. Gemeten (qwen3-vl:8b-instruct, "Wat komt er steeds
        terug in mijn werk?", 9x): maar 5/9 keer riep het model zelf toon_beelden aan, de rest was een observatie
        zonder bewijs. Geeft de berichten alsof het model toon_beelden had aangeroepen, of [] als er niets te tonen is.
        shortcut: titels herkennen met een woordgrens; een titel als "De" zou overal matchen."""
        named = [w["id"] for w in self.works if w["title"].strip() and re.search(r"(?<!\w)" + re.escape(w["title"]) + r"(?!\w)", answer, re.I)]
        shown = any(a["kind"] == "work" for m in self.conv["messages"] for a in m.get("attachments", []))
        ids = named or ([] if shown else [w["id"] for w in self.works])
        if not ids:
            return []
        call = {"function": {"name": "toon_beelden", "arguments": {"werk_ids": ids[:MAX_SHOWN]}}}
        return [{"role": "assistant", "content": "", "tool_calls": [call]}, await self.call(call)]

    def seen(self, result):
        """De beelden van een tool-resultaat voor het model, zodat het ziet wat de student ziet (gemeten: zonder
        beschreef het 9/10 keer zijn eigen prompt in plaats van het beeld).
        shortcut: alleen in de beurt zelf; in latere beurten staat er weer alleen tekst, anders groeit elke vraag."""
        images = []
        for a in result["attachments"]:
            try:
                images.append(_jpeg_b64(self.image_dir / a["image"].rsplit("/", 1)[1]))
            except (OSError, Image.DecompressionBombError):  # bomb: te veel pixels, geen OSError
                log.warning("beeld %s niet mee naar het model", a["image"])
        return {"images": images} if images else {}

    # --- de tools: geven (tekst voor het model, bijlagen, meta voor de UI)

    async def _analyse(self, work):
        path = self.image_dir / work["image"].rsplit("/", 1)[1]
        try:
            colors, image = palette(path), _jpeg_b64(path)
        except (OSError, Image.DecompressionBombError):  # weg, onleesbaar of te veel pixels
            log.warning("werk %s niet te analyseren", work["id"])
            return {"fout": "beeld niet te lezen"}
        msg = await self.ask([{"role": "user", "content": DESCRIBE, "images": [image]}], format="json")
        try:
            described = json.loads(msg["content"])
        except ValueError:
            described = {"beschrijving": msg["content"].strip()}
        return {"palet": colors, **(described if isinstance(described, dict) else {"beschrijving": described})}

    async def genereer_beelden(self, prompt, sterktes):
        prompt = str(prompt).strip()[:500]
        scales = list(dict.fromkeys(round(float(s), 2) for s in sterktes))
        if not prompt:
            raise ToolError("de prompt is leeg")
        if not 1 <= len(scales) <= 4 or not all(0 <= s <= MAX_SCALE for s in scales):
            raise ToolError(f"sterktes: 1 tot 4 verschillende getallen tussen 0 en {MAX_SCALE:g}")
        lora = self.lora
        if lora is None:
            scales = [0.0]  # zonder LoRA is elke sterkte hetzelfde beeld; een fout liet het model opgeven
        await self.gpu("image")
        seed = secrets.randbelow(2**31)
        model = lora["base_model"] if lora else self.image_model  # een LoRA werkt alleen op zijn eigen basismodel
        text = f"{lora['trigger_word']} {prompt}" if lora else prompt  # met en zonder LoRA: precies dezelfde prompt
        self.image_dir.mkdir(parents=True, exist_ok=True)
        attachments = []
        for s in scales:
            loras = [(lora["sha256"], s)] if s else []
            [png, *_] = await imagegen.generate(self.node, model, text, loras=loras, seed=seed, **trainer.generate_params(model))
            gen_id = uuid.uuid4().hex
            (self.image_dir / f"{gen_id}.png").write_bytes(png)
            image = f"/api/portfolio/images/{gen_id}.png"
            store.add_generation(self.user_id, {
                "id": gen_id, "prompt": prompt, "seed": seed, "base_model": model,
                "lora_id": lora and lora["id"], "lora_name": lora["name"] if lora else "",
                "lora_sha256": lora["sha256"] if lora else "", "lora_scale": s, "conversation_id": self.conv["id"],
                "image": image, "date": datetime.now(timezone.utc).isoformat(),
            })
            label = f"LoRA {s:g}".replace(".", ",") if s else "Zonder LoRA"
            attachments.append({"kind": "generation", "id": gen_id, "image": image, "label": label})
        content = (f"{len(scales)} beeld(en) gemaakt met seed {seed}, sterktes {scales}. De student ziet ze naast "
                   "elkaar en jij ziet ze hierbij. Jij hebt ze gemaakt; het is geen werk van de student.")
        meta = {"prompt": prompt, "seed": seed, "sterktes": scales, "basismodel": model,
                "lora": lora and lora["name"]}
        return content, attachments, meta

    async def toon_beelden(self, werk_ids):
        works = {w["id"]: w for w in self.works}
        chosen = [works[i] for i in dict.fromkeys(map(str, werk_ids)) if i in works][:MAX_SHOWN]
        if not chosen:
            raise ToolError("geen van deze id's staat in het portfolio, gebruik id's uit het portfolio in je instructies")
        attachments = [{"kind": "work", "id": w["id"], "image": w["image"], "label": w["title"]} for w in chosen]
        titles = [w["title"] for w in chosen]
        return "Getoond: " + ", ".join(titles), attachments, {"werken": titles}

    async def call(self, call):
        fn = call.get("function") or {}
        name, args = fn.get("name"), fn.get("arguments") or {}
        try:
            if isinstance(args, str):
                args = json.loads(args)
            if name not in {t["function"]["name"] for t in TOOLS}:
                raise ToolError(f"onbekende tool {name!r}")
            key = json.dumps([name, args], sort_keys=True)
            if key in self.done:
                raise ToolError("dit heb je al gedaan, de student ziet het al: geef nu je antwoord")
            self.done.add(key)
            content, attachments, meta = await getattr(self, name)(**args)
        except (ToolError, TypeError, ValueError) as e:  # verkeerde argumenten van het model
            log.info("tool %s: %s", name, e)
            content, attachments, meta = f"Fout: {e}", [], {}
        return {"role": "tool", "tool_name": name, "content": content, "attachments": attachments,
                "meta": {"tool": name, **meta}}


async def run(task, node):
    """Beantwoordt de laatste vraag in het gesprek. Bewaart alle nieuwe berichten in één keer aan het eind.

    ponytail: na een herstart midden in een beurt begint de beurt opnieuw; beelden die al gemaakt waren blijven
    los in generations staan (ze gaan wel mee als het gesprek verwijderd wordt).
    """
    conv = store.get_conversation(task["user_id"], task["payload"]["conversation_id"])
    if conv is None:
        raise TaskFailed("Dit gesprek bestaat niet meer.")
    turn = _Turn(task, node, conv)
    unknown = "" if turn.works else LORA_WORKS_GONE if turn.lora else EMPTY_PORTFOLIO
    system = (store.system_prompt() or SYSTEM) + ("" if turn.lora else NO_LORA) + unknown
    history = [{"role": "system", "content": system}, *await turn.portfolio(), *map(_for_model, conv["messages"])]
    rejected = bool(conv["messages"]) and conv["messages"][-1]["content"].startswith(REJECT)
    if rejected:
        history[-1] = {**history[-1], "content": f"{history[-1]['content']}\n\n[Instructie: {REJECT_HINT}]"}
    new = []
    for _ in range(MAX_ROUNDS):
        reply = await turn.ask(history, tools=TOOLS)
        msg = {"role": "assistant", "content": (reply.get("content") or "").strip()}
        if reply.get("tool_calls"):
            msg["tool_calls"] = reply["tool_calls"]
        elif _fake(msg["content"]):
            log.warning("toolnaam als tekst: %s", msg["content"][:150])
            msg["content"] = TOOL_FAILED
        history.append(msg)
        new.append(msg)
        if "tool_calls" not in msg:
            break
        for call in msg["tool_calls"]:
            result = await turn.call(call)
            history.append({**_for_model(result), **turn.seen(result)})
            new.append(result)
    else:  # nog steeds tools aan het aanroepen: nu een antwoord zonder tools
        reply = await turn.ask(history)
        content = (reply.get("content") or "").strip()
        new.append({"role": "assistant", "content": TOOL_FAILED if _fake(content) else content})
    answer = new[-1]["content"]
    if turn.works and not rejected and answer != TOOL_FAILED and not any(m.get("attachments") for m in new):
        new[-1:-1] = await turn.evidence(answer)  # vóór het antwoord, zoals bij een echte aanroep
    store.add_messages(task["user_id"], conv["id"], new)
    return {"conversation_id": conv["id"]}
