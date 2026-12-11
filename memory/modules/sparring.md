# Sparringpartner (app/util/sparring.py)

## Where things live
- `app/util/sparring.py` - `SYSTEM`-prompt, `TOOLS` (Ollama tool-schema), `_Turn` (een vraag: gesprek, LoRA,
  wat er op de GPU staat, de drie tools), `run(task, node)` (de lus), `palette()` (Pillow).
- `app/routes/ai.py` - `/api/conversations*`. POST messages zet het user-bericht er meteen in en een
  `chat`-taak `{conversation_id, image_dir}` in de wachtrij. POST retry = zelfde taak zonder nieuw bericht.
- Frontend leidt "mislukt" af uit de staat (laatste bericht = user en geen actieve taak), niet uit een ref:
  dan klopt het ook na herladen.
- `FrontEnd/src/pages/Sparring.jsx` - chat-UI (zie modules/frontend.md); `ToolResult` toont bijlagen + `meta`-uitleg.
- `tests/test_sparring.py` - nep-Ollama/imagegen/store, geen GPU of database nodig.

## How it fits together
- Opgeslagen bericht = Ollama-velden (`role`, `content`, `tool_calls`, `tool_name`) + `attachments` + `meta`.
  `_for_model()` stript die twee voordat het naar Ollama gaat. `thinking` slaan we niet op.
- Tools geven `(tekst voor model, attachments, meta)`. `ToolError`/verkeerde args geven "Fout: ..." aan het
  model (de frontend verbergt tool-berichten zonder bijlagen).
- GPU: `_Turn.gpu("llm"|"image")` ontlaadt de andere service alleen bij een wissel.
- Met en zonder LoRA: zelfde prompt inclusief triggerwoord, zelfde seed; sterkte 0 = geen `image_loras`.
- Analyse per werk een keer (vision-call met `format="json"`), daarna uit `works.analysis`.

## Notes / gotchas
- Standaardmodel (V18): `scheduler.prepare` pullt `CHAT_MODEL` als Ollama op een node net bereikbaar wordt; de node
  krijgt dan geen taken (`_preparing`). Niet zichtbaar in de UI: de chat staat gewoon op "plek 1". Test:
  `tests/test_default_model.py` (git add -f).
- Leeg portfolio: `EMPTY_PORTFOLIO` achter `SYSTEM` (V13), anders verzint het model kleuren/stijl. Een toolnaam
  in het antwoord wordt `TOOL_FAILED`. Zonder LoRA wordt elke sterkte 0 (geen fout meer).
- De knop "Dat herken ik niet" stuurt een vaste tekst; `run` herkent `REJECT` en plakt `REJECT_HINT` achter dat user-bericht
  (V28; als eigen system-bericht weigerde Qwen3.8 het). Alleen de SYSTEM-prompt was niet genoeg: het 8B-model verdedigde zich dan.
- qwen3-vl herhaalt soms dezelfde tool-aanroep en zet tekst naast tool_calls: `_Turn.done` weigert
  herhalingen, de UI toont tekst van berichten met `tool_calls` niet.
- `qwen3-vl:8b` op de node is de thinking-variant: ook met `think=False` denkt hij (5-8 s per stap, eerste
  vraag ~40 s door laden). `qwen3-vl:8b-instruct` is mogelijk sneller (MO-04), niet getest.
- De beeldserver accepteert LoRA-scale 0..4, niet negatief; wij begrenzen op 2.
- Ollama's standaardcontext is te klein voor 30 analyses, daarom `OPTIONS = {"num_ctx": 16384}`.
- Beeldmodel (V20): vaste lijst `trainer.IMAGE_MODELS` (label, size, steps, train). `trainer.chosen_model(user)` =
  keuze of `BASE_MODEL` (ook als de keuze niet in de lijst staat), voor beelden zonder LoRA en nieuwe trainingen
  (payload `base_model`). Met LoRA altijd `lora["base_model"]`; maat/stappen via `trainer.generate_params(model)`.
- Taalmodel toevoegen (V17, `app/util/models.py`): taak `chat_model` (ollama pull, ongeschikt = weer weg). Lijst =
  wat er op de nodes staat, geen tabel. Een pull houdt de node bezet. Pull alleen op de node die de taak draait.
  Catalogus (V20): `ollama.library()` = ollama.com/search (vision+tools) uitgelezen, 24 u in het geheugen, sinds V26 alleen voor de modelcheck (versies, "Bedoel je"); zonder
  header `HX-Request: true` geeft `page=2` een 303 naar pagina 1. Beeldmodel toevoegen bestaat niet meer.
- V25 naam controleren (`ollama.lookup`, route `/api/settings/chat-models/check`): manifest-GET op
  `registry.ollama.ai/v2/library/<naam>/manifests/<tag>` of `hf.co/v2/<user>/<repo>/manifests/<tag>` (header Accept
  `application/vnd.docker.distribution.manifest.v2+json`) = bestaat het + grootte, zonder download. HF geeft 401 (niet
  404) voor een onbekende repo, 400 voor geen-GGUF en voor een onbekende quant-tag (verschil zit in de fouttekst).
  Beelden/tools bij Ollama: labels `bg-indigo-50` op ollama.com/library/<naam>; bij HF onbekend tot na de pull.
  `ChatModelIn` staat alleen `hf.co/` als host toe. Test: `tests/test_library.py` `LookupTest`.
- Modelkeuze: `_Turn.model` = `store.chat_model(user)` of `CHAT_MODEL`; 404 op het gekozen model -> nog een keer met
  `CHAT_MODEL`. Lijst in Instellingen = `ollama.chat_models()` (capabilities `tools` + `vision`).
- V21: beelden van tools gaan als `images` op het tool-bericht mee naar het model (`_Turn.seen`, alleen in de beurt
  zelf). Zonder beschreef het 9/10 keer zijn eigen prompt. Ollama accepteert `images` op role `tool`.
- V21: het portfolio staat als nep tool-aanroep `analyseer_portfolio` + resultaat vooraan (`_Turn.portfolio`), niet
  in de systeemprompt: daar praatte het model erover en maakte het 0/10 beelden; zo 7/10. Het is geen tool meer.
- Meetscripts (scratchpad, niet in git): eerste stap per promptvariant 10x is snel (~5 s per keer); de hele lus met
  nep-store en nep-beeld laat de tool-volgorde zien. Een nepbeeld dat niet bij de prompt past test "ziet het beeld"
  alleen zonder portfolio-context, met context vertrouwt het model zijn prompt meer.
- De beeldserver gaf 1 van 11 SD 1.5-beelden helemaal zwart terug (LoRA-sterkte 1), vermoedelijk NSFW-filter of
  fp16. Zit in de inference-repo, niet hier.
- Getest 2026-11-30 op een RX 7800 XT: `qwen3-vl:2b` en `2b-instruct` roepen geen tools aan en verzinnen
  werktitels. `qwen3-vl:4b-instruct` is het kleinste dat de tools gebruikt (~20-30 s per vraag met beelden).
  Het praat soms over "de student" in de derde persoon en toont niet altijd uit zichzelf bewijs.

- V24: Z-Image Turbo in `IMAGE_MODELS`. Een model mag `guidance_scale` hebben; `generate_params` stuurt het dan mee
  (ZImagePipeline-standaard is 5.0, Turbo wil 0). ai-toolkit-presets per model staan in
  `extensions_built_in/diffusion_models/ui.tsx` van ostris/ai-toolkit (`name: "zimage:turbo"` + `defaults`): daar de
  model-blok-velden voor een nieuw model vandaan halen. De node draait ai-toolkit commit beb9482 (kent zimage:turbo).

_Last updated: 2026-12-11, vaste beeldmodellen aanpasbaar (V37)._

- Vergelijking 2026-12-01 (V21-code, LoRA "Van Gogh", 2 vragen x 5, echte beelden): `qwen3-vl:8b-instruct` 10/10 een
  beeld, ~14 s per vraag, 1/10 antwoord met een taalfout, antwoorden gaan over wat in het beeld staat.
  `qwen3-vl:4b-instruct` 8/10, ~9 s, ~4/10 kromme zinnen ("ondervoelde binnenruimte", "de kleurkern omvat").
  8b-instruct staat op de node; `CHAT_MODEL` in .env is nog 4b (wisselen alleen met akkoord van de gebruiker).
- V23: bewijs bij elk antwoord zonder beelden via `_Turn.evidence` (code, geen prompt): qwen3-vl:8b-instruct riep op
  "wat komt terug" maar 5/9 keer zelf `toon_beelden` aan. Nep-aanroep wordt WEL opgeslagen (zichtbaar in de UI).
- Live testen zonder training: maak een testaccount, upload de werken van gebruiker 13 en zet een `loras`-rij met de
  echte sha van LoRA 2 ("Van Gogh lora"). Account verwijderen laat het bestand staan (`store.unused_shas`), maar
  haal de rij voor de zekerheid eerst weg. Script-patroon: vraag sturen, `/api/tasks` pollen tot niets meer
  queued/running, dan de berichten lezen. Een chat met beelden duurt ~17 s, zonder ~4 s.
- Zwarte beelden: 5 van 52 SD 1.5-beelden uit de beeldserver waren helemaal zwart (inference-repo).
- 2026-12-02 gecheckt: `prism-ml/Ternary-Bonsai-2-27B-gguf` (Qwen3.8-27B, ternair) werkt niet via onze Ollama (0.40.16).
  PTQ1_0/PQ2_0 = eigen types, alleen de PrismML llama.cpp-fork. Let op: HF-tag `:Q2_0` geeft het PQ2_0-bestand (7,21 GB),
  niet het echte Q2_0 (7,63 GB); dat is via Ollama niet te kiezen. F16 = 53,8 GB. Geen template-laag in de manifest.
  HF-tags checken: `curl -sL -H "Accept: application/vnd.docker.distribution.manifest.v2+json" https://hf.co/v2/<repo>/manifests/<tag>`.
- Getest 2026-12-02: `hf.co/prism-ml/Ternary-Bonsai-2-27B-gguf:Q2_0` laadt NIET op Ollama 0.40.16 (node
  100.86.16.94): `unsupported tensor "output.weight" size overflows`. PQ2_0/PTQ1_0 vragen de PrismML-llama.cpp-fork,
  Q2_0 stock llama.cpp >= b11556. `suitable()` filtert zo'n kapot model vanzelf weg (show geeft geen 200).
- Wel getest 2026-12-02: `hf.co/unsloth/Qwen3.8-27B-GGUF:UD-IQ2_XXS` (8,1 GB incl. mmproj) draait op Ollama 0.40.16:
  capabilities tools+vision, rekenen/tool-call/kleuren goed, ~80 tok/s, eerste laad ~65 s. Ollama's eigen
  `qwen3.8:27b` is 17,7 GB (past niet op 16 GB). Testscript: scratchpad `test_model.py <model>` (niet in git).
- Ook getest 2026-12-02: `...:UD-Q2_K_XL` (10,9 GB) draait ook: zelfde 3 tests goed, ~70 tok/s, 10,4 GB in VRAM.
- V27: `CHAT_MODEL` in `.env`/`.env.example` = `hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q2_K_XL`. Met app-`OPTIONS`
  (num_ctx 16384) 11,0 GB, helemaal op de GPU. Code-default in `sparring.py` is nog `qwen3-vl:8b`.
- V29: de systeemprompt staat aanpasbaar in de database (`platform_settings`, key `system_prompt`, voor iedereen).
  `run` gebruikt `store.system_prompt() or SYSTEM`. `SYSTEM` in de code blijft de standaard (resetknop). Uitleg.jsx
  beschrijft de standaard; een aangepaste prompt kan daarvan afwijken.
- V30 Selectie portfolio: met een LoRA is `_Turn.works` alleen de werken uit `lora["dataset_id"]` (analyse, toon_beelden,
  evidence). Geen werken over: `LORA_WORKS_GONE` (V31), niet `EMPTY_PORTFOLIO` ("portfolio is leeg" klopte dan niet). Geen terugval op het hele portfolio als ze allemaal weg zijn. `_Turn.dataset()` bestaat niet meer.
- V30 frontend: klik op een beeld in een `ToolResult` opent `ImageViewer` uit components.jsx (V31; alle beelden van dat bericht groot naast elkaar).
- Stijlconversie (foto in jouw stijl) kan nog niet: de beeldserver (Art-Opdracht-AI-Inference) heeft bewust geen
  image-to-image (zie diens memory/decisions.md). Gebruiker koos 2026-12-08: overslaan.
- V36 eigen modellen: `trainer.image_models()` = `store.custom_models("image")` + `IMAGE_MODELS` (vast wint), elk met
  `builtin`. `train` is overal een dict (`model`, `scheduler`, `resolution`, `guidance_scale`, optioneel
  `steps`/`lr`/`rank`, anders `TRAIN_DEFAULTS`) en gaat als `**kwargs` naar `toolkit.train`. `model.name_or_path` is
  altijd de repo-id (route zet hem). `ARCHS` = beeld-archs uit ai-toolkit `extensions_built_in/diffusion_models/ui.tsx`
  (group "image") + `sd1`; bij een nieuwe ai-toolkit-versie bijwerken. Toevoegen checkt `huggingface.co/api/models/<id>`
  (401 = bestaat niet, `library_name`/tags `diffusers`). `_Turn.ask` mergt `store.custom_models("chat")[model]` over
  `OPTIONS`; na de 404-terugval naar `CHAT_MODEL` gelden die opties niet meer. Test: `tests/test_model_settings.py`.
- V37 vaste beeldmodellen aanpassen: een `custom_models`-rij met de naam van een vast model vervangt diens instellingen
  helemaal (`image_models()` geeft `changed=True`). `POST /api/settings/image-models/<id>/reset` haalt de rij weg met
  `delete_custom_model(..., unchoose=False)`: wie het model gekozen had, houdt het. DELETE op een vast model blijft 403.
  `tests/test_model_settings.py` past SD 1.5 in de echte database aan en zet een eerdere aanpassing daarna terug.
- Route-paden met een modelnaam gebruiken `{x:path}` (namen bevatten `/` en `:`); de frontend codeert elk deel apart.
- `GET /api/settings` duurt tot ~10 s als een node niet antwoordt (`_chat_models`), ook na elke PUT/DELETE die de
  instellingen teruggeeft.
