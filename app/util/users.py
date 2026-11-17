"""Wie doet de aanvraag. Gebruik in een route: `user_id: Annotated[int, Depends(current_user)]`.

De user-ID is users.id uit de auth (app.util.Database); het sessietoken komt als Bearer-header mee.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def unauthorized() -> HTTPException:
    """Maak een algemene 401-fout zonder prijs te geven welke inlogcontrole mislukte."""
    return HTTPException(
        401,
        "Ongeldige inloggegevens of verlopen sessie",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _user_id(request: Request, token: str | None) -> int:
    account = token and request.app.state.database.get_account(token)
    if not account:
        raise unauthorized()
    return account["id"]


def current_user(request: Request, auth: Bearer) -> int:
    return _user_id(request, auth and auth.credentials)


def image_user(request: Request, auth: Bearer, token: Annotated[str | None, Query()] = None) -> int:
    """Als current_user, maar het token mag ook als ?token=: een <img> kan geen Authorization-header sturen."""
    return _user_id(request, auth.credentials if auth else token)
