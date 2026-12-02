"""Invoer- en uitvoermodellen voor accounts, sessies en tweestapsverificatie."""

from pydantic import BaseModel, Field


# Deze modellen bepalen welke JSON-velden Swagger toont en welke invoer FastAPI accepteert.
class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class Account(BaseModel):
    id: int
    username: str
    mfa_enabled: bool = False


class LoginCredentials(Credentials):
    code: str | None = Field(
        default=None,
        min_length=6,
        max_length=20,
        description="Authenticatorcode of een ongebruikte herstelcode; verplicht als 2FA actief is",
    )


class PasswordCheck(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class MFACheck(PasswordCheck):
    code: str = Field(min_length=6, max_length=20)


class MFASetup(BaseModel):
    secret: str
    provisioning_uri: str
    expires_in: int
    qr: str | None = Field(default=None, description="Dezelfde QR-code als format=qr, als data:image/png;base64-URL")


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
