# Known Pitfalls

- **2026-11-17** — `.gitignore` bevat `tests/`: nieuwe testbestanden worden niet getrackt. Gebruik `git add -f`.
- **2026-11-17** — Een `<img src>` naar `/api/...` stuurt geen Bearer-header; daarom `imageUrl()` in de frontend
  en `image_user` in de backend.
- **2026-11-17** — Een Bash-heredoc met een groot bestand liep stuk in Git Bash ("unexpected EOF"); schrijf grote
  bestanden met de Write-tool.
- **2026-11-25** — De meeste bestanden in `tests/` (test_ai, test_scheduler, test_portfolio, test_imagegen,
  test_litesqldb) importeren nog `litesqldb`, dat sinds V1 niet meer bestaat: ze draaien niet. Actueel zijn
  test_app, test_auth, test_mfa (getrackt) en test_sparring. `tests/test_store.py` uit V1 ontbreekt lokaal.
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
  Check vóór een browsertest `netstat -ano | grep ":8000 .*LISTEN"` en start geen tweede backend.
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
