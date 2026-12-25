"""Works out who is asking, from the token Firebase gives a signed-in browser.

Firebase stores the passwords and signs people in. The browser then sends a
token with every request, and this file proves that Firebase really made it, for
this project. The token cannot be forged without Google's private key, so
nothing here needs a secret of its own.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass

import httpx
import jwt

from modules.config import FirebaseSettings
from modules.errors import AppError

log = logging.getLogger("querious")
KEYS_URL = ("https://www.googleapis.com/service_accounts/v1/jwk/"
            "securetoken@system.gserviceaccount.com")
KEYS_LAST_SECONDS = 3600
RETRY_SECONDS = 30  # so made-up tokens cannot make this server call Google all day
CLOCK_ERROR_SECONDS = 60


@dataclass(frozen=True)
class User:
    id: str
    email: str


def _signed_out() -> AppError:
    return AppError("signed_out", "You are not logged in, or your login has ended.",
                    "Log in, then try again.", 401)


class Accounts:
    def __init__(self, settings: FirebaseSettings):
        self.settings = settings
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched = self._tried = float("-inf")
        self._lock = asyncio.Lock()

    async def user_of(self, authorization: str) -> User:
        """The user behind an Authorization header. Raises unless every check passes."""
        kind, _, token = authorization.partition(" ")
        if kind.lower() != "bearer" or not token:
            raise _signed_out()
        try:
            key = await self._key(str(jwt.get_unverified_header(token).get("kid")))
            claims = jwt.decode(
                token, key, algorithms=["RS256"],  # never the algorithm the token asks for
                audience=self.settings.project_id,
                issuer=f"https://securetoken.google.com/{self.settings.project_id}",
                leeway=CLOCK_ERROR_SECONDS,
                options={"require": ["exp", "iat", "aud", "iss", "sub", "auth_time"]})
        except jwt.InvalidTokenError as error:
            log.info("Refused a login token: %s", error)
            raise _signed_out() from None
        if not claims["sub"] or len(claims["sub"]) > 128:
            raise _signed_out()
        # Otherwise anyone could make endless accounts with invented addresses.
        if claims.get("email_verified") is not True:
            raise AppError("email_not_verified", "Your email address is not confirmed yet.",
                           "Open the link in the email from Querious, then try again.", 403)
        return User(claims["sub"], str(claims.get("email", "")))

    async def _key(self, key_id: str) -> jwt.PyJWK:
        now = time.monotonic()
        if key_id not in self._keys or now - self._fetched > KEYS_LAST_SECONDS:
            async with self._lock:
                if time.monotonic() - self._tried > RETRY_SECONDS:
                    await self._fetch()
        if key_id in self._keys:
            return self._keys[key_id]
        if not self._keys:
            raise AppError("login_unavailable", "Logins cannot be checked right now.",
                           "Check that the server is online, then try again in a minute.", 503)
        raise jwt.InvalidTokenError("unknown key")

    async def _fetch(self):
        self._tried = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5) as http:
                reply = (await http.get(KEYS_URL)).raise_for_status().json()
            self._keys = {k["kid"]: jwt.PyJWK(k, algorithm="RS256") for k in reply["keys"]}
            self._fetched = time.monotonic()
        except (httpx.HTTPError, json.JSONDecodeError, KeyError, TypeError, jwt.PyJWTError):
            # The keys from last time stay in use. They change every few days.
            log.warning("Google's login keys could not be loaded", exc_info=True)
