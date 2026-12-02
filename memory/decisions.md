# Project Decisions & Conventions

- **Eén database**: alles in PostgreSQL. Geen SQLite meer (oud `litesqldb.py` → `app/util/store.py`).
- **Eigenaarschap**: elke rij van een gebruiker heeft `user_id` → `users.id` met `ON DELETE CASCADE`;
  store-functies die één rij lezen/verwijderen vragen `user_id` mee.
- **Taal**: code-commentaar, docstrings, UI-teksten en README in het Nederlands.
- **Shortcuts**: bewuste beperkingen krijgen een `shortcut:`- (of oudere `ponytail:`-) commentaar.
- **Tests**: integratietests praten met echte Postgres (`DATABASE_URL`, `MFA_ENCRYPTION_KEY` uit `.env` of env).
- **Modellen (2026-11-30)**: `.env` zet de standaardmodellen: `CHAT_MODEL` (Ollama) en `IMAGE_MODEL` (HF). Het
  beeldmodel is ook het trainmodel (LoRA = aanpassing op één model, V16): `trainer.IMAGE_MODELS[IMAGE_MODEL]` geeft de
  ai-toolkit-instellingen. Oude LoRA's genereren op hun eigen `base_model`. `IMAGE_SIZE`/`IMAGE_STEPS` horen bij het
  model. V20 (wens gebruiker, 2026-12-01): beeldmodellen zijn een vaste lijst in `trainer.IMAGE_MODELS` (SD 1.5 en
  Qwen-Image 2.1) met maat, stappen en LoRA-instellingen; niet meer zelf toevoegen. Taalmodellen voegt elke student
  toe (zoeklijst alleen uit Ollama, niet Hugging Face: daar weet je pas na downloaden of tools werken). Elke student
  kiest zijn eigen taal- en beeldmodel. Iedereen ziet het GPU-serveroverzicht (geen admin-rol). Nog open: verwijderen,
  wie mag toevoegen.
- **UI-regels frontend (2026-11-30)**: radius via `--radius-sm` 4 (beelden in een kaart), `--radius` 8 (knoppen,
  velden), `--radius-lg` 12 (`.panel`, kaarten, dialoog). Alles wat je aantikt is minstens 44px hoog. Hover-stijlen
  alleen binnen `@media (hover: hover)` in `styles.css`. Eén `.pill.primary` per scherm. Geen ✦ of rode
  streep-links; rood alleen voor fouten en verwijderen. Uitleg achter `<Disclosure>` (components.jsx, `.disclosure`), nooit een kale `<details>`,
  niet als grijze zin onder een kop.
