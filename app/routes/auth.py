import base64
import shutil
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.routes.ai import drop_lora_file
from app.routes.portfolio import user_dir
from app.schemas.auth import (
    Account,
    Credentials,
    LoginCredentials,
    MFACheck,
    MFASetup,
    PasswordCheck,
    RecoveryCodes,
    Token,
)
from app.util import store
from app.util.Database import Database, MFAConflict, UsernameTaken
from app.util.QRCode import authenticator_qr
from app.util.users import unauthorized

router = APIRouter(prefix="/auth", tags=["Accounts"])
bearer = HTTPBearer()


def database(request: Request) -> Database:
    """Haal de gedeelde databasehelper op die bij het starten van de app is ingesteld."""
    return request.app.state.database


# FastAPI levert via deze dependencies de databasehelper en het Bearer-token aan de routes.
DatabaseDependency = Annotated[Database, Depends(database)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(bearer)]


@router.post("/register", response_model=Account, status_code=201)
def register(credentials: Credentials, db: DatabaseDependency):
    """Maak een account aan en geef HTTP 409 terug als de gebruikersnaam al bestaat."""
    try:
        return db.create_account(credentials.username, credentials.password)
    except UsernameTaken:
        raise HTTPException(409, "Deze gebruikersnaam bestaat al") from None


@router.post("/login", response_model=Token)
def login(credentials: LoginCredentials, db: DatabaseDependency, response: Response):
    """Geef een sessietoken terug na geldige inloggegevens en eventuele 2FA-controle."""
    response.headers["Cache-Control"] = "no-store"
    token = db.login(credentials.username, credentials.password, credentials.code)
    if token is None:
        raise unauthorized()
    return Token(access_token=token)


@router.get("/me", response_model=Account)
def me(auth: BearerCredentials, db: DatabaseDependency):
    """Toon uitsluitend het account dat bij het meegegeven Bearer-token hoort."""
    account = db.get_account(auth.credentials)
    if account is None:
        raise unauthorized()
    return account


@router.delete("/me", status_code=204)
async def delete_account(auth: BearerCredentials, db: DatabaseDependency):
    """Verwijder het eigen account met al zijn werken, LoRA's en beelden; bij succes HTTP 204."""
    account = db.get_account(auth.credentials)
    if account is None:
        raise unauthorized()
    shas = {lora["sha256"] for lora in store.loras(account["id"])}
    # De rijen in works, loras, tasks en generations gaan mee (ON DELETE CASCADE).
    if not db.delete_account(auth.credentials):
        raise unauthorized()
    # shortcut: een taak die nu nog op een GPU draait kan daarna een los beeld in deze map zetten.
    shutil.rmtree(user_dir(account["id"]), ignore_errors=True)
    for sha in store.unused_shas(shas):
        await drop_lora_file(sha)
    return Response(status_code=204)


@router.post(
    "/2fa/setup",
    response_class=Response,
    responses={
        200: {
            "description": "Scanbare QR-code; kies format=json voor handmatige instelgegevens.",
            "content": {
                "image/png": {"schema": {"type": "string", "format": "binary"}},
                "application/json": {"schema": MFASetup.model_json_schema()},
            },
        }
    },
)
def setup_mfa(
    body: PasswordCheck,
    auth: BearerCredentials,
    db: DatabaseDependency,
    response_format: Annotated[Literal["qr", "json"], Query(alias="format")] = "qr",
):
    """Scan de QR-code in Microsoft Authenticator en bevestig daarna via /2fa/confirm."""
    try:
        result = db.setup_mfa(auth.credentials, body.password)
    except MFAConflict as exc:
        raise HTTPException(409, str(exc)) from None
    if result is None:
        raise unauthorized()
    # De afbeelding bevat de geheime instelsleutel en mag niet worden gecachet.
    headers = {"Cache-Control": "no-store", "Pragma": "no-cache"}
    if response_format == "json":
        # De QR-code zit erbij: elke setup maakt een nieuwe sleutel, dus twee aanvragen passen niet bij elkaar.
        qr = "data:image/png;base64," + base64.b64encode(authenticator_qr(result["provisioning_uri"])).decode()
        return JSONResponse(content=MFASetup(**result, qr=qr).model_dump(), headers=headers)
    return Response(
        content=authenticator_qr(result["provisioning_uri"]),
        media_type="image/png",
        headers={
            **headers,
            "Content-Disposition": 'inline; filename="authenticator-setup.png"',
        },
    )


@router.post("/2fa/confirm", response_model=RecoveryCodes)
def confirm_mfa(
    body: MFACheck, auth: BearerCredentials, db: DatabaseDependency, response: Response
):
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
def disable_mfa(body: MFACheck, auth: BearerCredentials, db: DatabaseDependency):
    """Schakel 2FA uit met wachtwoord en een verse appcode of herstelcode."""
    try:
        success = db.disable_mfa(auth.credentials, body.password, body.code)
    except MFAConflict as exc:
        raise HTTPException(409, str(exc)) from None
    if not success:
        raise unauthorized()
    return Response(status_code=204)
