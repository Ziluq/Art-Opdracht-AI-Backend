# Known Pitfalls

- **2026-11-17** — `.gitignore` bevatte `tests/` (tot V34): nieuwe testbestanden werden niet getrackt.
- **2026-11-17** — Een `<img src>` naar `/api/...` stuurt geen Bearer-header; daarom `imageUrl()` in de frontend
  en `image_user` in de backend.
- **2026-11-17** — Een Bash-heredoc met een groot bestand liep stuk in Git Bash ("unexpected EOF"); schrijf grote
  bestanden met de Write-tool.
- **2026-11-25** — De meeste bestanden in `tests/` (test_ai, test_scheduler, test_portfolio, test_imagegen,
  test_litesqldb) importeren nog `litesqldb`, dat sinds V1 niet meer bestaat: ze draaien niet. Alle tests zijn getrackt.
  Werkend: test_queue/gpu/sparring/library/default_model (geen db), test_auth/mfa/conversations/model_settings, test_app.
- **2026-11-25** — `route.split('/')` op `/sparring/x` geeft `['', 'sparring', 'x']`: de lege string telt mee.
- **2026-11-25** — `python run.py` (uvicorn --reload) op Windows herlaadt niet: na "Reloading..." komt geen
  "Shutting down", het werkproces krijgt het stopsignaal niet en de oude code blijft draaien.
  `--timeout-graceful-shutdown` helpt niet. Na een backend-wijziging: run.py herstarten (taskkill /T /F op de
  oudste run.py-PID) en in `/openapi.json` checken dat de nieuwe code draait.
- **2026-11-25** — Een `<dialog>` met `onClose` en `close()` in de effect-cleanup ging in dev meteen weer dicht:
  React StrictMode draait de cleanup één keer extra, `close()` vuurt `onClose`. Doe `if (!open) showModal()`
  en geen `close()` in de cleanup (zie `Viewer` in Portfolio.jsx).
- **2026-11-25** — Een module-level teller (`let nextKey`) begint na een HMR-reload opnieuw terwijl React-state blijft:
  dubbele keys. Zet zo'n teller in een `useRef` in de component.
- **2026-11-30** — `tests/test_sparring.py` was nooit gecommit (tests/ staat in .gitignore) en was weg. Opnieuw
  geschreven; nieuwe testbestanden altijd met `git add -f`.
- **2026-11-30** — De frontend verwijdert een klare chattaak meteen (`cancelTask`). Wacht in een testscript dus op
  "geen queued/running taak meer", niet op `status='done'` van de laatste taak.
- **2026-11-30** — Een 2B-taalmodel lijkt te werken (antwoordt netjes) maar roept geen tools aan en verzint
  werktitels. Check bij een kleiner model altijd of er `tool_calls` in het gesprek staan.
- **2026-11-30** — `tests/test_conversations.py` gebruikt dezelfde Postgres als een draaiende backend: diens
  scheduler kan de chattaken van de test oppakken. Draai de integratietests als de backend-container uit staat,
  of kijk niet raar op van een echte chattaak voor een testaccount.
- **2026-11-30** — `python run.py` faalde met `No module named 'psycopg'`: de lokale Python miste de backend-pakketten.
  Eerst `python -m pip install -r requirements.txt`; Postgres moet als container draaien (`db` op 127.0.0.1:5432).
- **2026-11-30** — Chrome-venster van claude-in-chrome laat zich niet smaller maken (bleef 2560 breed). Test
  telefoonbreedtes met een same-origin `<iframe>` van 360/430/760px op localhost:5173 en meet daarin.
- **2026-11-30** — Twee keer `run.py` tegelijk (een van Claude, een van de gebruiker) luisteren allebei op
  127.0.0.1:8000 (Windows staat dat toe); verzoeken gaan willekeurig naar een van de twee en de ene herlaadde niet.
  Check vóór een browsertest `netstat -ano | grep ":8080 .*LISTEN"` (backend op 8080 sinds V35) en start geen tweede backend.
- **2026-11-30** — Een extra system-bericht achteraan (na de vraag van de student) laat qwen3-vl:4b-instruct
  geen tools meer aanroepen: 0/10 beelden, het schreef "Genereer_beelden met prompt: ..." als tekst. Feiten over de
  student horen in de systeemprompt (`NO_LORA`, `EMPTY_PORTFOLIO`). `REJECT_HINT` werkt alleen omdat daar geen tool
  nodig is. Meet promptwijzigingen met een los script (10x per variant) tegen het echte model, niet met 3 chats.
- **2026-11-30** — Browsertests delen `localStorage` (`artlab-token`) met de gebruiker: logt die in een ander
  tabblad in, dan draait de test ineens op zijn echte account. Ruim een testaccount daarom op met een eigen
  login (`/auth/login` + DELETE met dat token, na een `/auth/me`-check op de naam), nooit met het token uit
  `localStorage`.
- 2026-11-30: ai-toolkit kent geen arch `sd15`; SD 1.5 is `arch: "sd1"` (ModelArch in toolkit/config_modules.py).
  `qwen_image_2` staat niet in die Literal op main: bij een fout op NVIDIA eerst de arch controleren.
- **2026-12-01** — Chat blijft op "plek 1" in de wachtrij: de scheduler geeft een chattaak alleen aan een node waar
  `ollama` én `imagegen` up zijn. Check `select * from node_services` (docker exec ...-db-1 psql -U art_ai -d art_ai).
  Alles `f` terwijl ping naar het Tailscale-IP werkt en curl op 8000/11434/8675 een timeout geeft = Windows-firewall
  op de GPU-pc (of services draaien niet / Ollama luistert alleen op 127.0.0.1). De UI toont dit nergens.
- **2026-12-01** — Verse GPU-pc: Ollama heeft geen modellen (`/api/tags` leeg) -> chat faalt met "Het taalmodel staat
  nog niet op de GPU-server". Eerst `CHAT_MODEL` pullen (`POST :11434/api/pull`). De beeldserver haalt SD 1.5 zelf
  binnen bij het eerste beeld (eerste chat ~110 s).
- **2026-12-01** — LoRA-training faalt met "text input must be of type `str`": ai-toolkit's `sample.neg` is standaard
  `False` en gaat bij sd1 als negatieve prompt naar de tokenizer. Daarom `"neg": ""` in `_job_config`. De echte
  fout staat in de joblog: `GET :8675/api/jobs/<job_id>/log` (Bearer TOOLKIT_AUTH); job_id staat in `tasks.payload`.
- **2026-12-01** — ollama.com/search pagineert met `page=N` maar alleen met header `HX-Request: true`; zonder geeft
  elke pagina >1 een 303 naar pagina 1 (en `p=N` doet niets). Zie `ollama.library()`.
- **2026-12-01** — Lokale Python heeft geen backend-pakketten en geen pytest: draai tests met
  `.venv/Scripts/python.exe -m unittest tests.<naam>`.
- **2026-12-01** — Browsertest zonder de login van de gebruiker te raken: open de app op `http://[::1]:5173` (ander
  origin dan localhost = eigen localStorage) en zet daar het token van een testaccount.
- **2026-12-01** — Feiten (het hele portfolio) in de systeemprompt laten qwen3-vl:4b-instruct geen tools meer
  aanroepen (0/10), ook vóór de regels of ingekort. Als al gedane tool-aanroep in het gesprek: 7/10. Een klein model
  roept vaker tools aan als het er al een in het gesprek ziet.
- **2026-12-01** — `load_dotenv()` in een script buiten de repo zoekt vanaf de map van het script: gebruik
  `load_dotenv(".env")` en draai vanuit de repo.
- **2026-12-02** — Een nieuw beeldmodel past alleen als de HF-repo een `model_index.json` heeft (de beeldserver doet
  `DiffusionPipeline.from_pretrained`, diffusers 0.42.1). ComfyUI-repo's (`*-comfy`, losse safetensors) en
  modular-repo's (`modular_model_index.json`, zoals FLUX.3 Klein) laden niet. Check ook `gated` en VRAM vóór je begint.
- **2026-12-02** — Qwen3.8-27B (V27-standaard) weigert een system-bericht dat niet vooraan staat (Jinja-fout "System
  message must be at the beginning"). `sparring.run` zet `REJECT_HINT` als tweede system-bericht achteraan, dus de knop
  "Dat herken ik niet" gaf dan een fout (V28: hint nu achter het user-bericht). Bij een modelwissel: test die knop.
  Vergelijking 5x per situatie: scratchpad `compare.py` (niet in git).
- **2026-12-02** — Tests draaien met `.venv/Scripts/python`, niet met de globale `python` (mist fastapi).
  `test_conversations` raakt de echte `platform_settings`: de test bewaart en herstelt de systeemprompt zelf.
- **2026-12-08** — Instellingen toont de secties Systeemprompt en Taalmodel toevoegen pas na ~10 s: `GET /api/settings`
  wacht op de GPU-server (modellenlijst). Niet meteen concluderen dat een sectie ontbreekt; wacht tot "Instellingen laden…" weg is.
- **2026-12-08** — De gebruiker start `run.py` soms zelf (IDE, absoluut pad) vlak voordat Claude dat doet: dan twee backends op
  :8000. Check `netstat` en de parent-`CommandLine` van de processen; stop alleen je eigen kopie.
- **2026-12-08** — Pillow's `Image.DecompressionBombError` is GEEN `OSError`: `except OSError` in `sparring._analyse`/`seen`
  vangt hem niet. Een PNG van 21 KB met 182M pixels komt door de upload (alleen magic bytes) en laat daarna elke chat
  falen. Opgelost in V34: vang `(OSError, Image.DecompressionBombError)` bij elke `Image.open` op werk van studenten.
- **2026-12-08** — `ollama.client` heeft `timeout=300`, ook voor verbinden. Een GPU-node die pakketten laat vallen
  (firewall) laat elke aanroep tot 300 s wachten. Opgelost in V34 voor `_gather` (`NODE_SECONDS`); nieuwe routes die
  nodes vragen: ook een `wait_for`.
- **2026-12-08** — `httpx.MockTransport` leest het hele verzoek in (`await request.aread()`): geheugen of streaming
  testen kan er niet mee. Gebruik een eigen `httpx.AsyncBaseTransport` (zie `tests/test_gpu.py`).
- **2026-12-08** — Een backend-container zonder volume `./data` verliest de geüploade beelden bij `docker rm`; de
  database-rij blijft en de kaart toont een kapot beeld. Bij een tijdelijke teststack niet aanzien voor een bug.
- **2026-12-11** — Een open `<dialog>` via `showModal()` in een groep met `hidden` blijft modal: de rest van de pagina is
  inert, maar je ziet de dialoog niet (Terug-knop of menuwissel op Instellingen). Opgelost in V38: `Dialog` in
  `Settings.jsx` leest context `GroupVisible` en roept `onClose` als zijn groep verborgen wordt.
