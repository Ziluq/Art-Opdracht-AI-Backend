"""2FA integration tests against local PostgreSQL; only generated accounts are changed."""

import time
import unittest
from io import BytesIO
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pyotp
import qrcode
from fastapi.testclient import TestClient
from PIL import Image

from main import app


class MFAIntegrationTest(unittest.TestCase):
    def test_mfa_lifecycle(self):
        name = "mfa_test_" + uuid4().hex
        other = "mfa_test_" + uuid4().hex
        password = "Test-password-123!"
        payload = {"username": name, "password": password}
        clock = (int(time.time()) // 30) * 30 + 5
        with (
            patch("app.scheduler.run", new=AsyncMock()),
            TestClient(app) as client,
            patch("app.util.Database.time.time", return_value=clock) as timer,
        ):
            db = app.state.database
            try:
                for username in (name, other):
                    self.assertEqual(
                        client.post(
                            "/auth/register",
                            json={"username": username, "password": password},
                        ).status_code,
                        201,
                    )

                def login(code=None):
                    return client.post("/auth/login", json={**payload, "code": code})

                def headers(response):
                    self.assertEqual(response.status_code, 200, response.text)
                    return {
                        "Authorization": "Bearer " + response.json()["access_token"]
                    }

                auth = headers(login())
                other_auth = headers(
                    client.post(
                        "/auth/login", json={"username": other, "password": password}
                    )
                )
                self.assertEqual(
                    client.post(
                        "/auth/2fa/setup", json={"password": password}
                    ).status_code,
                    401,
                )
                self.assertEqual(
                    client.post(
                        "/auth/2fa/setup", headers=auth, json={"password": "incorrect"}
                    ).status_code,
                    401,
                )
                setup = client.post(
                    "/auth/2fa/setup?format=json",
                    headers=auth,
                    json={"password": password},
                )
                self.assertEqual(setup.status_code, 200, setup.text)
                self.assertEqual(setup.headers["cache-control"], "no-store")
                secret = setup.json()["secret"]
                totp = pyotp.TOTP(secret)
                self.assertEqual(
                    pyotp.parse_uri(setup.json()["provisioning_uri"]).secret, secret
                )
                with db.connect() as conn:
                    user = conn.execute(
                        "SELECT * FROM users WHERE username = %s", (name,)
                    ).fetchone()
                    self.assertNotEqual(user["mfa_pending"], secret)
                    self.assertIsNone(user["mfa_secret"])
                # De standaardsetup geeft een echte PNG met de juiste otpauth-gegevens.
                with patch("app.util.QRCode.qrcode.make", wraps=qrcode.make) as make_qr:
                    qr = client.post(
                        "/auth/2fa/setup", headers=auth, json={"password": password}
                    )
                    self.assertEqual(
                        qr.status_code, 200, qr.text if qr.status_code != 200 else ""
                    )
                    self.assertEqual(qr.headers["content-type"], "image/png")
                    self.assertEqual(qr.headers["cache-control"], "no-store")
                    image = Image.open(BytesIO(qr.content))
                    self.assertEqual(image.format, "PNG")
                    self.assertEqual(image.width, image.height)
                    image.verify()
                    uri = make_qr.call_args.args[0]
                    secret = pyotp.parse_uri(uri).secret
                    totp = pyotp.TOTP(secret)
                with db.connect() as conn:
                    pending = conn.execute(
                        "SELECT mfa_pending FROM users WHERE username = %s", (name,)
                    ).fetchone()
                    self.assertEqual(
                        db.cipher.decrypt(pending["mfa_pending"].encode()).decode(),
                        secret,
                    )
                # De QR-route vereist ook een geldige sessie en het juiste wachtwoord.
                self.assertEqual(
                    client.post(
                        "/auth/2fa/setup", json={"password": password}
                    ).status_code,
                    401,
                )
                self.assertEqual(
                    client.post(
                        "/auth/2fa/setup", headers=auth, json={"password": "incorrect"}
                    ).status_code,
                    401,
                )
                # Another account cannot confirm the first account's pending setup.
                code = totp.at(clock)
                self.assertEqual(
                    client.post(
                        "/auth/2fa/confirm",
                        headers=other_auth,
                        json={"password": password, "code": code},
                    ).status_code,
                    401,
                )
                self.assertEqual(
                    client.post(
                        "/auth/2fa/confirm",
                        headers=auth,
                        json={"password": password, "code": "badbad"},
                    ).status_code,
                    401,
                )
                confirmed = client.post(
                    "/auth/2fa/confirm",
                    headers=auth,
                    json={"password": password, "code": code},
                )
                self.assertEqual(confirmed.status_code, 200, confirmed.text)
                codes = confirmed.json()["recovery_codes"]
                self.assertEqual(len(set(codes)), 8)
                self.assertEqual(client.get("/auth/me", headers=auth).status_code, 401)
                self.assertEqual(login().status_code, 401)
                self.assertEqual(login("badbad").status_code, 401)
                self.assertEqual(
                    login(code).status_code, 401
                )  # Confirmation code is already consumed.
                timer.return_value = clock + 30
                auth = headers(login(totp.at(clock + 30)))
                self.assertTrue(
                    client.get("/auth/me", headers=auth).json()["mfa_enabled"]
                )
                self.assertEqual(login(totp.at(clock + 30)).status_code, 401)
                self.assertEqual(
                    client.post(
                        "/auth/2fa/setup", headers=auth, json={"password": password}
                    ).status_code,
                    409,
                )
                headers(login(codes[0]))
                self.assertEqual(login(codes[0]).status_code, 401)
                with db.connect() as conn:
                    user = conn.execute(
                        "SELECT * FROM users WHERE username = %s", (name,)
                    ).fetchone()
                    self.assertNotEqual(user["mfa_secret"], secret)
                    self.assertNotIn(codes[1], user["recovery_hashes"])
                self.assertEqual(
                    client.post(
                        "/auth/2fa/disable",
                        headers=auth,
                        json={"password": password, "code": codes[1]},
                    ).status_code,
                    204,
                )
                self.assertEqual(client.get("/auth/me", headers=auth).status_code, 401)
                auth = headers(login())
                self.assertFalse(
                    client.get("/auth/me", headers=auth).json()["mfa_enabled"]
                )
                # Persistent per-account throttling also applies to login with 2FA disabled.
                for _ in range(5):
                    self.assertEqual(
                        client.post(
                            "/auth/login", json={**payload, "password": "incorrect"}
                        ).status_code,
                        401,
                    )
                self.assertEqual(login().status_code, 401)
                self.assertEqual(
                    client.get("/auth/me", headers=other_auth).status_code, 200
                )
            finally:
                with db.connect() as conn:
                    conn.execute(
                        "DELETE FROM users WHERE username = ANY(%s)", ([name, other],)
                    )


if __name__ == "__main__":
    unittest.main()
