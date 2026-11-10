from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.util.Database import Database, MFAConflict, UsernameTaken
from app.util.QRCode import authenticator_qr

router = APIRouter(prefix="/auth", tags=["Accounts"])
bearer = HTTPBearer()


# Deze modellen bepalen welke JSON-velden Swagger toont en welke invoer FastAPI accepteert.
class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class Account(BaseModel):
    id: int
    username: str
    mfa_enabled: bool = False


class LoginCredentials(Credentials):
    code: str | None = Field(default=None, min_length=6, max_length=20,
                             description="Authenticatorcode of een ongebruikte herstelcode; verplicht als 2FA actief is")


class PasswordCheck(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class MFACheck(PasswordCheck):
    code: str = Field(min_length=6, max_length=20)


class MFASetup(BaseModel):
    secret: str
    provisioning_uri: str
    expires_in: int


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600


def database(request: Request) -> Database:
    """Haal de gedeelde databasehelper op die bij het starten van de app is ingesteld."""
    return request.app.state.database


# FastAPI levert via deze dependencies de databasehelper en het Bearer-token aan de routes.
DB = Annotated[Database, Depends(database)]
Auth = Annotated[HTTPAuthorizationCredentials, Depends(bearer)]


def unauthorized():
    """Maak een algemene 401-fout zonder prijs te geven welke inlogcontrole mislukte."""
    return HTTPException(401, "Ongeldige inloggegevens of verlopen sessie", headers={"WWW-Authenticate": "Bearer"})


@router.post("/register", response_model=Account, status_code=201)
def register(credentials: Credentials, db: DB):
    """Maak een account aan en geef HTTP 409 terug als de gebruikersnaam al bestaat."""
    try:
        return db.create_account(credentials.username, credentials.password)
    except UsernameTaken:
        raise HTTPException(409, "Deze gebruikersnaam bestaat al") from None


@router.post("/login", response_model=Token)
def login(credentials: LoginCredentials, db: DB, response: Response):
    """Geef een sessietoken terug na geldige inloggegevens en eventuele 2FA-controle."""
    response.headers["Cache-Control"] = "no-store"
    token = db.login(credentials.username, credentials.password, credentials.code)
    if token is None:
        raise unauthorized()
    return Token(access_token=token)


@router.get("/me", response_model=Account)
def me(auth: Auth, db: DB):
    """Toon uitsluitend het account dat bij het meegegeven Bearer-token hoort."""
    account = db.get_account(auth.credentials)
    if account is None:
        raise unauthorized()
    return account


@router.delete("/me", status_code=204)
def delete_account(auth: Auth, db: DB):
    """Verwijder het eigen account en geef bij succes een lege HTTP 204-respons terug."""
    if not db.delete_account(auth.credentials):
        raise unauthorized()
    return Response(status_code=204)


@router.post(
    "/2fa/setup",
    response_class=Response,
    responses={200: {"description": "Scanbare QR-code; kies format=json voor handmatige instelgegevens.",
                     "content": {"image/png": {"schema": {"type": "string", "format": "binary"}},
                                 "application/json": {"schema": MFASetup.model_json_schema()}}}},
)
def setup_mfa(body: PasswordCheck, auth: Auth, db: DB, format: Literal["qr", "json"] = "qr"):
    """Scan de QR-code in Microsoft Authenticator en bevestig daarna via /2fa/confirm."""
    try:
        result = db.setup_mfa(auth.credentials, body.password)
    except MFAConflict as exc:
        raise HTTPException(409, str(exc)) from None
    if result is None:
        raise unauthorized()
    # De afbeelding bevat de geheime instelsleutel en mag niet worden gecachet.
    headers = {"Cache-Control": "no-store", "Pragma": "no-cache"}
    if format == "json":
        return JSONResponse(content=MFASetup(**result).model_dump(), headers=headers)
    return Response(content=authenticator_qr(result["provisioning_uri"]), media_type="image/png",
                    headers={**headers, "Content-Disposition": 'inline; filename="authenticator-setup.png"'})


@router.post("/2fa/confirm", response_model=RecoveryCodes)
def confirm_mfa(body: MFACheck, auth: Auth, db: DB, response: Response):
    """Activeer 2FA; bewaar herstelcodes. Alle sessies vervallen: log opnieuw in."""
    response.headers["Cache-Control"] = "no-store"
    try:
        codes = db.confirm_mfa(auth.credentials, body.password, body.code)
    except MFAConflict as exc:
        raise HTTPException(409, str(exc)) from None
    if codes is None:
        raise unauthorized()
    return RecoveryCodes(recovery_codes=codes)


@router.post("/2fa/disable", status_code=204)
def disable_mfa(body: MFACheck, auth: Auth, db: DB):
    """Schakel 2FA uit met wachtwoord en een verse appcode of herstelcode."""
    try:
        success = db.disable_mfa(auth.credentials, body.password, body.code)
    except MFAConflict as exc:
        raise HTTPException(409, str(exc)) from None
    if not success:
        raise unauthorized()
    return Response(status_code=204)
