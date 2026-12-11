# Frontend (FrontEnd/)

## Where things live
- `src/App.jsx` — `App` = login-gate (token → `me()` → `Workspace`); hash-routes `#/home` (standaard), `#/portfolio[/loras]`,
  `#/sparring[/<gesprek>|/lora/<id>]`, `#/instellingen` (`pages/Settings.jsx`, V26). Geen detailpagina meer (V4). Pollt `/api/tasks` zolang er iets loopt.
- `src/pages/Home.jsx` — startpagina: hero + 3 kaarten (portfolio, LoRA's, laatste gesprek). Haalt zelf
  `listLoras`/`listConversations` op; werken en taken komen uit `Workspace`.
- `#/portfolio/loras`: `App` scrolt na de routewissel naar `#loras` i.p.v. naar boven.
- `src/pages/Portfolio.jsx` — massaal uploaden (file input multiple + slepen, `UploadStatus` per bestand),
  zoeken op titel, knop Verwijderen = kies-modus, bevestigen in `ConfirmDelete` (`<dialog>`, V14),
  `ImageViewer` (components.jsx, V31, ook gebruikt in de chat) om groot te bekijken, `Loras.jsx` eronder.
- `src/pages/Sparring.jsx` — de chat (zie memory/modules/sparring.md). Vult het scherm (V32): `App` zet `.app-shell.fill`
  (100dvh) en `.main-sparring` op die route, zonder breadcrumb; gesprekken = zijbalk links, chat in de rest. Op een
  telefoon (<= 760px) zet `.app-shell.fill { height: auto }` het weer terug naar gestapeld met scrollende pagina.
- `src/pages/Settings.jsx` — `#/instellingen[/sparringpartner|account|geavanceerd]` (V38): menu links (`GROUPS`), één
  `.panel.settings` met het onderdeel rechts. Alle onderdelen blijven gemount (`Group hidden`), dus een half getypte
  systeemprompt overleeft een wissel. `Settings` laadt `settings` (tot ~10 s) en `useServers`. Rijen = `SettingRow`.
  Sparringpartner: `Outages` (wat op geen enkele server draait, of geen server met Ollama+beeldserver samen), `Models` (Wijzigen opent `ModelPicker`).
  `ModelPicker` = `Dialog wide` met `footer`: vaste hoogte, lijst en detail scrollen apart. `ImageModelForm`: LoRA-velden
  in `<details className="model-advanced">`, `onInvalidCapture` klapt open (anders blokkeert een fout veld stil).
  Vaste beeldmodellen zijn aan te passen (V37, "Standaard terugzetten"); het standaard-taalmodel is disabled.
  Verwijderen bevestigt in de pop-up zelf (`DeleteModel`). `Dialog` sluit via context `GroupVisible`
  als zijn groep verborgen wordt (anders blijft de pagina inert). Account: `AccountSettings`, verwijderen als laatste.
  Geavanceerd: `SystemPrompt` + `Servers`. Dialogen: eigen `Dialog` (native `<dialog>`, padding op `.dialog-body`).
- 2FA-routes geven 401 op een fout wachtwoord: roep ze aan met `keepSession: true` (`request()` in portfolio.js),
  anders logt de app uit. Aan- en uitzetten trekken alle sessies in: daarna altijd "Opnieuw inloggen" tonen.
- `src/pages/Uitleg.jsx` — `#/uitleg` "Hoe het werkt" (V22): modellen van de student uit `getSettings()`, training,
  hoe een observatie ontstaat, privacy. Teksten moeten kloppen met `sparring.py` (SYSTEM, tools, REJECT): pas ze mee aan.
- `src/pages/Login.jsx` — inloggen / account maken, optionele 2FA-code.
- `src/services/auth.js` — `getToken`, `login`, `register`, `logout`, `me`, `imageUrl(url)` (+`?token=`).
- `src/services/portfolio.js` — `request()`: zet `Authorization`, bij 401 met token → `logout()` (reload).
- `src/services/ai.js` — wachtrij/LoRA/gesprek-calls via `request()`.
- `nginx.conf` en `vite.config.js` — proxy `/api` en `/auth` naar de backend.

## Notes / gotchas
- Elke `<img>`/download/`fetch` van een backend-afbeelding moet via `imageUrl()`.
- Bouwen: `npm ci && npm run build` (node_modules staat niet in git).

- AI Atelier en Inspiratie bestaan niet meer (plan v2): alles met AI gaat via de sparringpartner.

- Sparring-chat: `<textarea>` groeit tot 5 regels met CSS `field-sizing: content` (Firefox: blijft 1 regel),
  Enter verstuurt, Shift+Enter nieuwe regel. `following`-ref: de log scrollt alleen mee als je al onderaan stond;
  versturen of ander gesprek zet hem weer aan. Starters met `needsLora` worden verborgen zonder LoRA.
- Sparring is een chat (V9): welkomstbericht + LoRA-keuze (`Partner`-kaarten) bestaan alleen in de browser en staan
  buiten `messages.map`, want `lastAnswer`/`unanswered` tellen in de server-berichten. `ready` (= `loading` uit App
  en `loras` geladen) voorkomt een flits van "upload eerst je werk". De LoRA ligt vast na de eerste vraag.
- Testen met een LoRA zonder training: zet een rij in `loras` voor een testgebruiker (nep-sha, `dataset_id` =
  werk-ids). Account verwijderen ruimt hem op; de node-delete faalt stil.
- `Portfolio.jsx` `fileRules`: toegestane types + max MB, getoond in lege staat, sleepmelding en knop-tooltip.
- Leeg portfolio (`empty`, V10): alleen het grote `.first-upload`-vak; `Loras` geeft `null` zonder werk, LoRA's en
  trainingen, en toont zonder werk nooit `NewLora`.
- Avatar (`.profile-dot`) toont de eerste letter van `account.username`.

_Last updated: 2026-11-30, na de chat-sparringpagina (V9)._
- Browsertest zonder de echte backend te raken: eigen backend op 8081 zonder scheduler (scratchpad-script dat
  `app.scheduler.run` patcht) + vite met een tijdelijke config op 5174. Zelfde Postgres: snapshot `platform_settings` en
  `custom_models` vooraf en vergelijk na afloop.
- Testen in Chrome (2026-12-11): Browser 1 kon localhost niet openen, Browser 2 wel (keuze gebruiker). Het venster laat zich niet
  verkleinen: telefoonweergave testen met een same-origin `<iframe>` van 390px op de pagina.
