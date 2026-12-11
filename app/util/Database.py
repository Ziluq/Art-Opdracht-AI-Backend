"""PostgreSQL accounts en sessies; configuratie komt uit de backend-.env."""

import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
import pyotp
from cryptography.fernet import Fernet
from dotenv import load_dotenv
from psycopg.rows import dict_row


class MFAConflict(Exception):
    """De gevraagde 2FA-actie past niet bij de huidige accountstatus."""


class UsernameTaken(Exception):
    """De gebruikersnaam is al gekoppeld aan een bestaand account."""


def hash_password(password: str, salt: str | None = None) -> str:
    """Maak een scrypt-wachtwoordhash met een willekeurige salt, of hergebruik de opgegeven salt."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1
    )
    return f"scrypt${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Bereken de hash met de opgeslagen salt opnieuw en vergelijk beide hashes veilig."""
    try:
        algorithm, salt, _ = stored.split("$")
        return algorithm == "scrypt" and hmac.compare_digest(
            hash_password(password, salt), stored
        )
    except (ValueError, TypeError):
        return False


class Database:
    """Beheer PostgreSQL-accounts, sessies en versleutelde authenticatorgegevens."""

    def __init__(self) -> None:
        """Laad de database-URL en versleutelsleutel uit .env en bereid wachtwoordcontrole voor."""
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL ontbreekt in de backend-.env")
        self.url = url.replace("postgresql+psycopg://", "postgresql://", 1)
        key = os.environ.get("MFA_ENCRYPTION_KEY")
        if not key:
            raise RuntimeError(
                "MFA_ENCRYPTION_KEY ontbreekt in de backend-.env; zie README"
            )
        self.cipher = Fernet(key.encode())
        # Ook bij een onbekende gebruikersnaam voeren we een wachtwoordhashcontrole uit.
        self.dummy_hash = hash_password(secrets.token_urlsafe(32))

    def connect(self):
        """Open een verbinding die rijen als dictionaries teruggeeft.

        Gebruik met ``with``: bij succes wordt de transactie opgeslagen,
        bij fouten teruggedraaid. Daarna wordt de verbinding gesloten.
        """
        return psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5)

    def initialize(self) -> None:
        """Maak de account- en sessietabellen aan als deze nog niet bestaan."""
        with self.connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    username VARCHAR(50) NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TIMESTAMPTZ NOT NULL
                )
            """)

    def initialize_mfa(self) -> None:
        """Voeg ontbrekende 2FA-kolommen toe zonder bestaande accounts te wijzigen."""
        with self.connect() as conn:
            conn.execute("""ALTER TABLE users
                ADD COLUMN IF NOT EXISTS mfa_secret TEXT,
                ADD COLUMN IF NOT EXISTS mfa_pending TEXT,
                ADD COLUMN IF NOT EXISTS mfa_pending_until TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS mfa_last_step BIGINT NOT NULL DEFAULT -1,
                ADD COLUMN IF NOT EXISTS recovery_hashes TEXT[] NOT NULL DEFAULT '{}',
                ADD COLUMN IF NOT EXISTS auth_failures INTEGER NOT NULL DEFAULT 0,
                ADD COLUMN IF NOT EXISTS auth_locked_until TIMESTAMPTZ
            """)

    def create_account(self, username: str, password: str):
        """Sla een account met wachtwoordhash op; meld een al gebruikte gebruikersnaam."""
        password_hash = hash_password(password)
        try:
            with self.connect() as conn:
                return conn.execute(
                    "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id, username",
                    (username, password_hash),
                ).fetchone()
        except psycopg.errors.UniqueViolation as exc:
            raise UsernameTaken from exc

    def login(
        self, username: str, password: str, code: str | None = None
    ) -> str | None:
        """Controleer wachtwoord en eventuele tweede factor en maak een sessie van één uur."""
        with self.connect() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE username = %s FOR UPDATE", (username,)
            ).fetchone()
            password_matches = verify_password(
                password, user["password_hash"] if user else self.dummy_hash
            )
            if not user or self._is_locked(user):
                return None
            if not password_matches or (
                user["mfa_secret"] and not self._verify_second_factor(conn, user, code)
            ):
                self._record_failed_attempt(conn, user)
                return None
            self._reset_failed_attempts(conn, user)
            token = secrets.token_urlsafe(32)
            conn.execute(
                "DELETE FROM auth_sessions WHERE expires_at <= CURRENT_TIMESTAMP"
            )
            conn.execute(
                """INSERT INTO auth_sessions (token_hash, user_id, expires_at)
                   VALUES (%s, %s, CURRENT_TIMESTAMP + INTERVAL '1 hour')""",
                (self.token_hash(token), user["id"]),
            )
            return token

    def get_account(self, token: str):
        """Geef de openbare accountgegevens terug als het sessietoken geldig en niet verlopen is.

        Elk gebruik verlengt de sessie tot een uur later: wie bezig is, wordt niet midden in een les uitgelogd.
        """
        with self.connect() as conn:
            return conn.execute(
                """
                UPDATE auth_sessions
                SET expires_at = CURRENT_TIMESTAMP + INTERVAL '1 hour'
                FROM users
                WHERE users.id = auth_sessions.user_id
                  AND token_hash = %s AND expires_at > CURRENT_TIMESTAMP
                RETURNING users.id, users.username,
                          (users.mfa_secret IS NOT NULL) AS mfa_enabled
                """,
                (self.token_hash(token),),
            ).fetchone()

    def delete_account(self, token: str) -> bool:
        """Verwijder het account van het geldige token; gekoppelde sessies worden automatisch verwijderd."""
        with self.connect() as conn:
            result = conn.execute(
                """DELETE FROM users WHERE id = (
                       SELECT user_id FROM auth_sessions
                       WHERE token_hash = %s AND expires_at > CURRENT_TIMESTAMP
                   ) RETURNING id""",
                (self.token_hash(token),),
            ).fetchone()
            return result is not None

    def setup_mfa(self, token: str, password: str):
        """Controleer het wachtwoord en maak een instelsleutel die tien minuten geldig is."""
        with self.connect() as conn:
            user = self._get_session_user(conn, token)
            if not user or self._is_locked(user):
                return None
            if not verify_password(password, user["password_hash"]):
                self._record_failed_attempt(conn, user)
                return None
            if user["mfa_secret"]:
                raise MFAConflict("Tweestapsverificatie is al actief")
            secret = pyotp.random_base32()
            conn.execute(
                """
                UPDATE users
                SET mfa_pending = %s,
                    mfa_pending_until = CURRENT_TIMESTAMP + INTERVAL '10 minutes'
                WHERE id = %s
                """,
                (self.cipher.encrypt(secret.encode()).decode(), user["id"]),
            )
            return {
                "secret": secret,
                "provisioning_uri": pyotp.TOTP(secret).provisioning_uri(
                    name=user["username"], issuer_name="Schoolproject Art AI"
                ),
                "expires_in": 600,
            }

    def confirm_mfa(self, token: str, password: str, code: str):
        """Activeer 2FA na codecontrole, maak herstelcodes en trek bestaande sessies in."""
        with self.connect() as conn:
            user = self._get_session_user(conn, token)
            if not user or self._is_locked(user):
                return None
            if user["mfa_secret"]:
                raise MFAConflict("Tweestapsverificatie is al actief")
            setup_expires_at = user["mfa_pending_until"]
            if not user["mfa_pending"] or setup_expires_at <= datetime.now(
                timezone.utc
            ):
                return None
            step = self._get_valid_totp_step(user["mfa_pending"], code)
            if not verify_password(password, user["password_hash"]) or step is None:
                self._record_failed_attempt(conn, user)
                return None
            recovery_codes = [secrets.token_hex(10) for _ in range(8)]
            conn.execute(
                """
                UPDATE users
                SET mfa_secret = mfa_pending,
                    mfa_pending = NULL,
                    mfa_pending_until = NULL,
                    mfa_last_step = %s,
                    recovery_hashes = %s,
                    auth_failures = 0,
                    auth_locked_until = NULL
                WHERE id = %s
                """,
                (step, [self.token_hash(c) for c in recovery_codes], user["id"]),
            )
            self._revoke_sessions(conn, user["id"])
            return recovery_codes

    def disable_mfa(self, token: str, password: str, code: str) -> bool:
        """Schakel 2FA uit na wachtwoord- en codecontrole en trek alle sessies in."""
        with self.connect() as conn:
            user = self._get_session_user(conn, token)
            if not user or self._is_locked(user):
                return False
            if not user["mfa_secret"]:
                raise MFAConflict("Tweestapsverificatie is niet actief")
            if not verify_password(
                password, user["password_hash"]
            ) or not self._verify_second_factor(conn, user, code):
                self._record_failed_attempt(conn, user)
                return False
            conn.execute(
                """
                UPDATE users
                SET mfa_secret = NULL,
                    mfa_pending = NULL,
                    mfa_pending_until = NULL,
                    mfa_last_step = -1,
                    recovery_hashes = '{}',
                    auth_failures = 0,
                    auth_locked_until = NULL
                WHERE id = %s
                """,
                (user["id"],),
            )
            self._revoke_sessions(conn, user["id"])
            return True

    @staticmethod
    def token_hash(token: str) -> str:
        """Maak een SHA-256-hash zodat tokens en herstelcodes niet leesbaar worden opgeslagen."""
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def _is_locked(user) -> bool:
        """Controleer of het account tijdelijk is geblokkeerd na mislukte pogingen."""
        locked_until = user["auth_locked_until"]
        return locked_until is not None and locked_until > datetime.now(timezone.utc)

    @staticmethod
    def _record_failed_attempt(conn, user) -> None:
        """Tel een mislukte poging en blokkeer het account na vijf fouten vijf minuten."""
        conn.execute(
            """
            UPDATE users
            SET auth_failures = CASE
                    WHEN auth_locked_until <= CURRENT_TIMESTAMP THEN 1
                    ELSE auth_failures + 1
                END,
                auth_locked_until = CASE
                    WHEN auth_locked_until <= CURRENT_TIMESTAMP THEN NULL
                    WHEN auth_failures + 1 >= 5
                        THEN CURRENT_TIMESTAMP + INTERVAL '5 minutes'
                    ELSE auth_locked_until
                END
            WHERE id = %s
            """,
            (user["id"],),
        )

    @staticmethod
    def _reset_failed_attempts(conn, user) -> None:
        """Wis de foutenteller en tijdelijke blokkade na succesvol inloggen."""
        conn.execute(
            "UPDATE users SET auth_failures = 0, auth_locked_until = NULL WHERE id = %s",
            (user["id"],),
        )

    def _get_valid_totp_step(
        self, encrypted_secret: str, code: str | None, last_step: int = -1
    ) -> int | None:
        """Geef het tijdvak van een geldige, ongebruikte appcode terug; anders None."""
        if not code or len(code) != 6 or not code.isascii() or not code.isdigit():
            return None
        totp = pyotp.TOTP(self.cipher.decrypt(encrypted_secret.encode()).decode())
        # Elke code hoort bij een tijdvak van 30 seconden; één tijdvak marge vangt klokverschil op.
        step = int(time.time()) // 30
        for candidate in (step, step - 1, step + 1):
            if candidate > last_step and hmac.compare_digest(
                totp.at(candidate * 30), code
            ):
                return candidate
        return None

    def _verify_second_factor(self, conn, user, code: str | None) -> bool:
        """Controleer en verbruik een appcode of een eenmalige herstelcode."""
        step = self._get_valid_totp_step(
            user["mfa_secret"], code, user["mfa_last_step"]
        )
        if step is not None:
            conn.execute(
                "UPDATE users SET mfa_last_step = %s WHERE id = %s", (step, user["id"])
            )
            return True
        recovery_hash = self.token_hash(code or "")
        if recovery_hash in user["recovery_hashes"]:
            conn.execute(
                """
                UPDATE users
                SET recovery_hashes = array_remove(recovery_hashes, %s)
                WHERE id = %s
                """,
                (recovery_hash, user["id"]),
            )
            return True
        return False

    def _get_session_user(self, conn, token):
        """Zoek het account bij een geldig token en vergrendel de rij tijdens de transactie."""
        return conn.execute(
            """
            SELECT users.*
            FROM users
            JOIN auth_sessions ON users.id = auth_sessions.user_id
            WHERE token_hash = %s AND expires_at > CURRENT_TIMESTAMP
            FOR UPDATE OF users
            """,
            (self.token_hash(token),),
        ).fetchone()

    @staticmethod
    def _revoke_sessions(conn, user_id: int) -> None:
        """Trek alle sessies in zodat opnieuw inloggen na een 2FA-wijziging nodig is."""
        conn.execute("DELETE FROM auth_sessions WHERE user_id = %s", (user_id,))
