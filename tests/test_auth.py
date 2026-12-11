"""Integratietest: gebruikt PostgreSQL uit .env en ruimt eigen testaccounts op."""

import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from main import app


class AuthIntegrationTest(unittest.TestCase):
    def test_account_lifecycle_and_isolation(self):
        names = [f"test_{uuid4().hex}" for _ in range(2)]
        password = "Test-wachtwoord-123!"
        with patch("app.scheduler.run", new=AsyncMock()), TestClient(app) as client:
            db = app.state.database
            try:
                for name in names:
                    response = client.post(
                        "/auth/register", json={"username": name, "password": password}
                    )
                    self.assertEqual(response.status_code, 201, response.text)
                    self.assertNotIn("password_hash", response.json())
                payload = {"username": names[0], "password": password}
                self.assertEqual(
                    client.post("/auth/register", json=payload).status_code, 409
                )
                self.assertEqual(
                    client.post(
                        "/auth/login", json={**payload, "password": "incorrect"}
                    ).status_code,
                    401,
                )
                self.assertEqual(
                    client.post(
                        "/auth/register", json={"username": "short", "password": "x"}
                    ).status_code,
                    422,
                )
                self.assertEqual(client.delete("/auth/me").status_code, 401)
                tokens = []
                for name in names:
                    response = client.post(
                        "/auth/login", json={"username": name, "password": password}
                    )
                    self.assertEqual(response.status_code, 200, response.text)
                    tokens.append(response.json()["access_token"])
                headers = [{"Authorization": f"Bearer {token}"} for token in tokens]
                for name, header in zip(names, headers):
                    self.assertEqual(
                        client.get("/auth/me", headers=header).json()["username"], name
                    )
                with db.connect() as conn:
                    stored = conn.execute(
                        "SELECT password_hash FROM users WHERE username = %s",
                        (names[0],),
                    ).fetchone()
                    self.assertTrue(stored["password_hash"].startswith("scrypt$"))
                    self.assertNotEqual(stored["password_hash"], password)
                self.assertEqual(
                    client.delete("/auth/me", headers=headers[0]).status_code, 204
                )
                self.assertEqual(
                    client.get("/auth/me", headers=headers[0]).status_code, 401
                )
                self.assertEqual(
                    client.post("/auth/login", json=payload).status_code, 401
                )
                self.assertEqual(
                    client.get("/auth/me", headers=headers[1]).status_code, 200
                )
                with db.connect() as conn:
                    conn.execute(
                        "UPDATE auth_sessions SET expires_at = CURRENT_TIMESTAMP - INTERVAL '1 second' WHERE token_hash = %s",
                        (db.token_hash(tokens[1]),),
                    )
                self.assertEqual(
                    client.delete("/auth/me", headers=headers[1]).status_code, 401
                )
                self.assertEqual(client.get("/docs").status_code, 200)
            finally:
                with db.connect() as conn:
                    conn.execute("DELETE FROM users WHERE username = ANY(%s)", (names,))

    def test_sessie_loopt_een_uur_na_het_laatste_gebruik(self):
        # Een les duurt langer dan een uur: wie bezig is, wordt niet midden in een chat uitgelogd.
        name, password = f"test_{uuid4().hex}", "Test-wachtwoord-123!"
        with patch("app.scheduler.run", new=AsyncMock()), TestClient(app) as client:
            db = app.state.database
            try:
                client.post("/auth/register", json={"username": name, "password": password})
                token = client.post("/auth/login", json={"username": name, "password": password}).json()["access_token"]
                header = {"Authorization": f"Bearer {token}"}

                def minutes_left(set_to=None):
                    with db.connect() as conn:
                        if set_to:
                            conn.execute("UPDATE auth_sessions SET expires_at = CURRENT_TIMESTAMP + %s::interval"
                                         " WHERE token_hash = %s", (set_to, db.token_hash(token)))
                        return conn.execute("SELECT EXTRACT(EPOCH FROM expires_at - CURRENT_TIMESTAMP) / 60 AS m"
                                            " FROM auth_sessions WHERE token_hash = %s",
                                            (db.token_hash(token),)).fetchone()["m"]

                minutes_left("2 minutes")  # na 58 minuten werken
                self.assertEqual(client.get("/auth/me", headers=header).status_code, 200)
                self.assertGreater(minutes_left(), 59)
                minutes_left("-1 second")  # een uur niets gedaan: verlopen, en gebruik verlengt hem niet
                self.assertEqual(client.get("/auth/me", headers=header).status_code, 401)
                self.assertLess(minutes_left(), 0)
            finally:
                with db.connect() as conn:
                    conn.execute("DELETE FROM users WHERE username = %s", (name,))


if __name__ == "__main__":
    unittest.main()
