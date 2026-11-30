# Project Decisions & Conventions

- **Eén database**: alles in PostgreSQL. Geen SQLite meer (oud `litesqldb.py` → `app/util/store.py`).
- **Eigenaarschap**: elke rij van een gebruiker heeft `user_id` → `users.id` met `ON DELETE CASCADE`;
  store-functies die één rij lezen/verwijderen vragen `user_id` mee.
- **Taal**: code-commentaar, docstrings, UI-teksten en README in het Nederlands.
- **Shortcuts**: bewuste beperkingen krijgen een `shortcut:`- (of oudere `ponytail:`-) commentaar.
- **Tests**: integratietests praten met echte Postgres (`DATABASE_URL`, `MFA_ENCRYPTION_KEY` uit `.env` of env).
- **Modellen (2026-11-30)**: `.env` zet de standaardmodellen: `CHAT_MODEL` (Ollama) en `IMAGE_MODEL` (HF). Het
  beeldmodel is ook het trainmodel (LoRA = aanpassing op één model, V16): `trainer.TRAIN[IMAGE_MODEL]` geeft de
  ai-toolkit-instellingen. Oude LoRA's genereren op hun eigen `base_model`. `IMAGE_SIZE`/`IMAGE_STEPS` horen bij het
  model en staan voorlopig in `.env`. V17 (wens gebruiker): elke student voegt modellen toe in Instellingen en iedereen
  ziet dezelfde lijst; elke student kiest zijn eigen taal- en beeldmodel, het beeldmodel geldt ook voor nieuwe
  trainingen. Nog open: maat/stappen per model, verwijderen, en wie mag toevoegen (nu iedereen).
- **UI-regels frontend (2026-11-30)**: radius via `--radius-sm` 4 (beelden in een kaart), `--radius` 8 (knoppen,
  velden), `--radius-lg` 12 (`.panel`, kaarten, dialoog). Alles wat je aantikt is minstens 44px hoog. Hover-stijlen
  alleen binnen `@media (hover: hover)` in `styles.css`. Eén `.pill.primary` per scherm. Geen ✦ of rode
  streep-links; rood alleen voor fouten en verwijderen. Uitleg achter `<Disclosure>` (components.jsx, `.disclosure`), nooit een kale `<details>`,
  niet als grijze zin onder een kop.
