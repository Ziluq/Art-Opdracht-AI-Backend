# Art-Opdracht-AI-Backend
Dit is de backend applicatie voor de Art opdracht van de Minor AI for society.

FastAPI-backend met PostgreSQL-accounts en inloggen.

## Rollout

Zie [de rollout-handleiding](docs/ROLLOUT.md) voor serverinstallatie, PostgreSQL,
2FA-configuratie, controles, back-ups en rollback.

## Setup

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate the environment with `.venv\Scripts\activate`.

## Folders

- `app/routes/auth.py`: API-routes voor accounts, inloggen en 2FA.
- `app/schemas/auth.py`: invoer- en uitvoermodellen voor de API en Swagger.
- `app/util/Database.py`: databaselogica, wachtwoordcontrole en sessies.
- `app/util/QRCode.py`: lokale generatie van authenticator-QR-codes.
- `tests/`: integratietests met tijdelijke accounts in PostgreSQL.


## Run locally

```bash
uvicorn main:app --reload
```

The server runs at http://127.0.0.1:8000. Interactive API documentation is
available at http://127.0.0.1:8000/docs and http://127.0.0.1:8000/redoc.
The root URL returns 404 until a route is added.

## Accounts testen in Swagger

Start PostgreSQL in Docker en zet `DATABASE_URL` in `.env` in deze backendmap.
De bestaande URL met `postgresql+psycopg://` wordt ondersteund. Bij het starten
worden ontbrekende tabellen `users` en `auth_sessions` aangemaakt; bestaande
gebruikers blijven behouden. De databaselogica staat in `app/util/Database.py`.

1. Start via **Schoolproject: FastAPI** in VS Code (F5), of met het commando hierboven.
2. Open http://127.0.0.1:8000/docs.
3. Gebruik `POST /auth/register` met bijvoorbeeld
   `{"username": "student_demo", "password": "EenTestWachtwoord123!"}`.
4. Gebruik `POST /auth/login` met dezelfde gegevens en kopieer `access_token`.
5. Klik bovenaan op **Authorize**, plak alleen het token en bevestig.
6. `GET /auth/me` toont je eigen account. `DELETE /auth/me` verwijdert je eigen
   account en alle bijbehorende sessies. Deze verwijdering is definitief.

Gebruikersnamen zijn uniek en hoofdlettergevoelig, bevatten 3–50 letters,
cijfers, punten, underscores of streepjes. Wachtwoorden bevatten 8–128 tekens
en worden met scrypt gehasht. Tokens zijn één uur geldig en worden alleen
als SHA-256-hash opgeslagen. Bestaande accounts met een ander hashformaat
kunnen met deze implementatie niet inloggen; bestaande hashes worden niet aangepast.

## Integratietest

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

De test gebruikt de database uit `.env`, maakt twee fictieve accounts aan en
ruimt die op. Hij controleert registreren, dubbele namen, verkeerd wachtwoord,
tokenverval en dat een account alleen zichzelf kan verwijderen.

## Tweestapsverificatie met je telefoon

2FA is optioneel per account; bestaande accounts blijven werken. De backend
gebruikt tijdgebonden codes (TOTP), bijvoorbeeld met Google Authenticator of
Microsoft Authenticator. Instellen en uitschakelen vereist opnieuw je wachtwoord.

1. Log in via `/auth/login` en plak het token bij **Authorize** in Swagger.
2. Roep `POST /auth/2fa/setup` aan met `{"password": "jouw wachtwoord"}`.
   Laat de parameter `format` op `qr` staan. De response is een PNG-afbeelding
   die Swagger onder **Response body** toont of als download aanbiedt.
3. Open Microsoft Authenticator op je telefoon, kies **+ → Ander account**
   en scan de QR-code op je computerscherm. Als Swagger een download aanbiedt,
   open de PNG op je computer en scan die. De afbeelding wordt lokaal gegenereerd.
   De optie `format=json` blijft beschikbaar voor handmatige invoer.
4. Roep binnen 10 minuten `POST /auth/2fa/confirm` aan met je wachtwoord en
   `code` uit de app (een string met zes cijfers, zodat een beginnul behouden blijft).
5. Bewaar de acht ontvangen `recovery_codes` veilig; ze worden maar één keer
   getoond. Elke herstelcode kan één keer worden gebruikt in plaats van een appcode.
6. Alle oude sessies zijn nu ongeldig. Wacht op de volgende code in de app en
   log opnieuw in via `/auth/login`:

```json
{
  "username": "student_demo",
  "password": "EenTestWachtwoord123!",
  "code": "123456"
}
```

`123456` is slechts een voorbeeld; gebruik de actuele code op je telefoon.
Een gebruikte appcode kan niet opnieuw worden gebruikt. Er is een marge van
één tijdvak (30 seconden) voor klokverschillen. Zet de klok van je telefoon
en computer op automatisch. `/auth/me` toont de status in `mfa_enabled`.

Uitschakelen kan via `POST /auth/2fa/disable` met wachtwoord plus een verse
appcode of een ongebruikte herstelcode. Dit maakt ook alle sessies ongeldig.
Na vijf mislukte pogingen wordt authenticatie voor dat account vijf minuten
geblokkeerd; deze teller wordt in PostgreSQL bewaard.

De TOTP-sleutels zijn versleuteld met `MFA_ENCRYPTION_KEY` uit `.env`.
Deze sleutel is lokaal aangemaakt. Bewaar een veilige back-up en vervang hem
niet zomaar: bestaande 2FA-sleutels kunnen dan niet meer worden ontsleuteld.
Op een nieuwe installatie genereer je één sleutel met:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Voeg de uitvoer toe als `MFA_ENCRYPTION_KEY=...` in je lokale `.env`.
Voor toegang buiten localhost is HTTPS nodig. De implementatie volgt de
[PyOTP-richtlijnen](https://pyauth.github.io/pyotp/) voor geheime sleutels,
eenmalig gebruik en het beperken van inlogpogingen.

## Code opmaken en controleren

Installeer eerst `requirements-dev.txt`. De formatter en linter gebruiken
`pyproject.toml` voor consistente opmaak en Python 3.10-compatibiliteit.

```bash
python -m ruff format app main.py tests
python -m ruff check app main.py tests
```
