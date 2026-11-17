# Project Decisions & Conventions

- **Eén database**: alles in PostgreSQL. Geen SQLite meer (oud `litesqldb.py` → `app/util/store.py`).
- **Eigenaarschap**: elke rij van een gebruiker heeft `user_id` → `users.id` met `ON DELETE CASCADE`;
  store-functies die één rij lezen/verwijderen vragen `user_id` mee.
- **Taal**: code-commentaar, docstrings, UI-teksten en README in het Nederlands.
- **Shortcuts**: bewuste beperkingen krijgen een `shortcut:`- (of oudere `ponytail:`-) commentaar.
- **Tests**: integratietests praten met echte Postgres (`DATABASE_URL`, `MFA_ENCRYPTION_KEY` uit `.env` of env).
