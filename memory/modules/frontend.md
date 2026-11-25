# Frontend (FrontEnd/)

## Where things live
- `src/App.jsx` — `App` = login-gate (token → `me()` → `Workspace`); hash-routes `#/portfolio`,
  `#/sparring[/<gesprek>|/lora/<id>]`, `#/instellingen`. Geen detailpagina meer (V4). Pollt `/api/tasks` zolang er iets loopt.
- `src/pages/Portfolio.jsx` — massaal uploaden (file input multiple + slepen, `UploadStatus` per bestand),
  selecteer-modus om te verwijderen, `Viewer` (`<dialog>`) om groot te bekijken, `Loras.jsx` eronder.
- `src/pages/Sparring.jsx` — de chat (zie memory/modules/sparring.md).
- `src/pages/Login.jsx` — inloggen / account maken, optionele 2FA-code.
- `src/services/auth.js` — `getToken`, `login`, `register`, `logout`, `me`, `imageUrl(url)` (+`?token=`).
- `src/services/portfolio.js` — `request()`: zet `Authorization`, bij 401 met token → `logout()` (reload).
- `src/services/ai.js` — wachtrij/LoRA/gesprek-calls via `request()`.
- `nginx.conf` en `vite.config.js` — proxy `/api` en `/auth` naar de backend.

## Notes / gotchas
- Elke `<img>`/download/`fetch` van een backend-afbeelding moet via `imageUrl()`.
- Bouwen: `npm ci && npm run build` (node_modules staat niet in git).

- AI Atelier en Inspiratie bestaan niet meer (plan v2): alles met AI gaat via de sparringpartner.

_Last updated: 2026-11-25._
