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
- Leeg portfolio: `EMPTY_PORTFOLIO` achter `SYSTEM` (V13), anders verzint het model kleuren/stijl. Een toolnaam
  in het antwoord wordt `TOOL_FAILED`. Zonder LoRA wordt elke sterkte 0 (geen fout meer).
- De knop "Dat herken ik niet" stuurt een vaste tekst; `run` herkent `REJECT` en voegt `REJECT_HINT` als laatste
  system-bericht toe. Alleen de SYSTEM-prompt was niet genoeg: het 8B-model verdedigde zich dan.
- qwen3-vl herhaalt soms dezelfde tool-aanroep en zet tekst naast tool_calls: `_Turn.done` weigert
  herhalingen, de UI toont tekst van berichten met `tool_calls` niet.
- `qwen3-vl:8b` op de node is de thinking-variant: ook met `think=False` denkt hij (5-8 s per stap, eerste
  vraag ~40 s door laden). `qwen3-vl:8b-instruct` is mogelijk sneller (MO-04), niet getest.
- De beeldserver accepteert LoRA-scale 0..4, niet negatief; wij begrenzen op 2.
- Ollama's standaardcontext is te klein voor 30 analyses, daarom `OPTIONS = {"num_ctx": 16384}`.
- Beeldmodel (V17): `store.image_model(user)` of `trainer.BASE_MODEL`, voor beelden zonder LoRA en nieuwe trainingen
  (in de trainingspayload als `base_model`). Met LoRA altijd `lora["base_model"]`.
- Modellen toevoegen (V17, `app/util/models.py`): taken `chat_model` (ollama pull, ongeschikt = weer weg) en `image_model`
  (één testbeeld 256x256 = downloaden + controleren). Lijsten = wat er op de nodes staat, geen tabel.
  Een pull houdt de node bezet: chats wachten zolang. Pull alleen op de node die de taak draait (shortcut).
- Modelkeuze: `_Turn.model` = `store.chat_model(user)` of `CHAT_MODEL`; 404 op het gekozen model -> nog een keer met
  `CHAT_MODEL`. Lijst in Instellingen = `ollama.chat_models()` (capabilities `tools` + `vision`).
- Getest 2026-11-30 op een RX 7800 XT: `qwen3-vl:2b` en `2b-instruct` roepen geen tools aan en verzinnen
  werktitels. `qwen3-vl:4b-instruct` is het kleinste dat de tools gebruikt (~20-30 s per vraag met beelden).
  Het praat soms over "de student" in de derde persoon en toont niet altijd uit zichzelf bewijs.

_Last updated: 2026-11-30, modellen toevoegen (V17)._
