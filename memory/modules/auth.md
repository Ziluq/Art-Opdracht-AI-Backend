# Auth en gebruikers

## Where things live
- `app/routes/auth.py` — `/auth/register|login|me`, `DELETE /auth/me`, `/auth/2fa/*`.
- `app/util/users.py` — `current_user` (Bearer-header → `users.id`), `image_user` (header of `?token=`),
  `unauthorized()` (401). Staat hier en niet in routes/auth.py om een import-kringetje te voorkomen.
- `app/schemas/auth.py` — Pydantic-modellen.

## How it fits together
- Token: `secrets.token_urlsafe`, opgeslagen als sha256 in `auth_sessions`; elk gebruik (`get_account`) verlengt tot 1 uur later (V34).
- `/api`-routes: `User = Annotated[int, Depends(current_user)]`. Alleen `GET /api/portfolio/images/{name}`
  gebruikt `image_user` (een `<img>` kan geen header sturen).
- `DELETE /auth/me`: sha's van eigen LoRA's ophalen → account weg (cascade) → `rmtree(user_dir(id))` →
  `drop_lora_file(sha)` (in `app/routes/ai.py`) voor `store.unused_shas`.

## Notes / gotchas
- Een taak die nog draait voor een verwijderd account kan een los beeld in de map zetten (shortcut).

_Last updated: 2026-11-17._
