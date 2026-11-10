"""Wie doet de aanvraag. Gebruik in een route: `user_id: Annotated[str, Depends(current_user)]`."""


def current_user() -> str:
    # ponytail: nog geen login, iedereen is "testuser" (placeholder). Met login komt de user-ID hier uit de sessie;
    # de routes en de opslag hoeven dan niet te veranderen.
    return "testuser"
