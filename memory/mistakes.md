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
