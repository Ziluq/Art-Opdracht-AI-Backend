# Frontend (FrontEnd/)

## Where things live
- `src/App.jsx` — `App` = login-gate (token → `me()` → `Workspace`); `Workspace` = de oude app (hash-routes).
- `src/pages/Login.jsx` — inloggen / account maken, optionele 2FA-code.
- `src/services/auth.js` — `getToken`, `login`, `register`, `logout`, `me`, `imageUrl(url)` (+`?token=`).
- `src/services/portfolio.js` — `request()`: zet `Authorization`, bij 401 met token → `logout()` (reload).
- `src/services/ai.js` — wachtrij/LoRA/generatie-calls via `request()`.
- `nginx.conf` en `vite.config.js` — proxy `/api` en `/auth` naar de backend.

## Notes / gotchas
- Elke `<img>`/download/`fetch` van een backend-afbeelding moet via `imageUrl()` (ook `addWork`).
- Bouwen: `npm ci && npm run build` (node_modules staat niet in git).

_Last updated: 2026-11-17._
