# Sparringpartner (app/util/sparring.py)

## Where things live
- `app/util/sparring.py` - `SYSTEM`-prompt, `TOOLS` (Ollama tool-schema), `_Turn` (een vraag: gesprek, LoRA,
  wat er op de GPU staat, de drie tools), `run(task, node)` (de lus), `palette()` (Pillow).
- `app/routes/ai.py` - `/api/conversations*`. POST messages zet het user-bericht er meteen in en een
  `chat`-taak `{conversation_id, image_dir}` in de wachtrij. POST retry = zelfde taak zonder nieuw bericht.
- Frontend leidt "mislukt" af uit de staat (laatste bericht = user en geen actieve taak), niet uit een ref:
  dan klopt het ook na herladen.
- `FrontEnd/src/pages/Sparring.jsx` - UI; `ToolResult` toont bijlagen naast elkaar + `meta`-uitleg.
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
- De knop "Dat herken ik niet" stuurt een vaste tekst; `run` herkent `REJECT` en voegt `REJECT_HINT` als laatste
  system-bericht toe. Alleen de SYSTEM-prompt was niet genoeg: het 8B-model verdedigde zich dan.
- qwen3-vl herhaalt soms dezelfde tool-aanroep en zet tekst naast tool_calls: `_Turn.done` weigert
  herhalingen, de UI toont tekst van berichten met `tool_calls` niet.
- `qwen3-vl:8b` op de node is de thinking-variant: ook met `think=False` denkt hij (5-8 s per stap, eerste
  vraag ~40 s door laden). `qwen3-vl:8b-instruct` is mogelijk sneller (MO-04), niet getest.
- De beeldserver accepteert LoRA-scale 0..4, niet negatief; wij begrenzen op 2.
- Ollama's standaardcontext is te klein voor 30 analyses, daarom `OPTIONS = {"num_ctx": 16384}`.

_Last updated: 2026-11-25, eerste versie._
