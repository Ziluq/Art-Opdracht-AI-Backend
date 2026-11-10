"""Genereer authenticator-QR-codes lokaal, zonder externe QR-dienst."""

from io import BytesIO

import qrcode


def authenticator_qr(provisioning_uri: str) -> bytes:
    """Zet de otpauth-URI om naar een scanbare PNG met een witte rand."""
    image = qrcode.make(provisioning_uri, box_size=8, border=4)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
