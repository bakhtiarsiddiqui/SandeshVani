"""Gmail send-only adapter. Never registered with the simulator."""

import asyncio
import base64
import hashlib
import json
import secrets
import time
from email.message import EmailMessage
from email.policy import SMTP
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException

from app.core.config import Settings
from app.distribution.adapters import BaseChannelAdapter
from app.models.gmail import GmailGrant

SCOPE = "https://www.googleapis.com/auth/gmail.send"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
SEND = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode()


def cipher(cfg: Settings) -> AESGCM:
    try:
        key = base64.b64decode(cfg.gmail_token_key, altchars=b"-_", validate=True)
        url = urlsplit(cfg.gmail_redirect_uri)
        if (
            len(key) == 32
            and cfg.gmail_client_id
            and cfg.gmail_client_secret
            and url.hostname
            and not url.username
            and not url.query
            and not url.fragment
            and url.path == cfg.api_v1_prefix + "/gmail/callback"
            and (
                url.scheme == "https"
                or (
                    cfg.deployment_environment == "development"
                    and url.scheme == "http"
                    and url.hostname in ("localhost", "127.0.0.1")
                )
            )
        ):
            return AESGCM(key)
    except (ValueError, UnicodeError):
        pass
    raise HTTPException(503, "Gmail is not configured.")


def binding(row: GmailGrant) -> bytes:
    return f"gmail:{row.organization_id}:{row.connection_id}:{row.status}".encode()


def seal(cfg, row, payload):
    nonce = secrets.token_bytes(12)
    row.ciphertext = encode(
        nonce + cipher(cfg).encrypt(nonce, json.dumps(payload).encode(), binding(row))
    )


def unseal(cfg, row):
    try:
        data = base64.urlsafe_b64decode(row.ciphertext)
        return json.loads(cipher(cfg).decrypt(data[:12], data[12:], binding(row)))
    except (InvalidTag, ValueError):
        raise HTTPException(
            503, "Gmail credential unavailable. Check the encryption key."
        ) from None


def authorization_url(cfg, state, verifier):
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
        {
            "client_id": cfg.gmail_client_id,
            "redirect_uri": cfg.gmail_redirect_uri,
            "response_type": "code",
            "access_type": "offline",
            "prompt": "consent select_account",
            "scope": SCOPE,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": encode(hashlib.sha256(verifier.encode()).digest()).rstrip(
                "="
            ),
        }
    )


class GoogleError(Exception):
    """Only fixed local codes may leave the HTTP boundary."""


async def post(url, **kwargs):
    try:
        async with httpx.AsyncClient(
            timeout=8, trust_env=False, follow_redirects=False
        ) as client:
            return await client.post(url, **kwargs)
    except httpx.HTTPError:
        raise GoogleError("unknown") from None


async def tokens(cfg, *, refresh=None, code=None, verifier=None):
    params = {
        "client_id": cfg.gmail_client_id,
        "client_secret": cfg.gmail_client_secret,
    }
    if refresh:
        params.update(grant_type="refresh_token", refresh_token=refresh)
    else:
        params.update(
            grant_type="authorization_code",
            code=code,
            code_verifier=verifier,
            redirect_uri=cfg.gmail_redirect_uri,
        )
    response = await post(TOKEN, data=params)
    try:
        data = response.json()
        if data.get("error") == "invalid_grant":
            raise GoogleError("revoked")
        if (
            response.status_code != 200
            or data.get("scope", SCOPE if refresh else "") != SCOPE
            or data.get("token_type", "").lower() != "bearer"
        ):
            raise GoogleError("rejected")
        access = data["access_token"]
        renewal = data.get("refresh_token", refresh)
        if not all(
            isinstance(x, str) and x and x.isascii() and x.isprintable()
            for x in (access, renewal)
        ):
            raise GoogleError("rejected")
        return {
            "access": access,
            "refresh": renewal,
            "expires": time.time() + int(data["expires_in"]),
        }
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        raise GoogleError("rejected") from None


async def revoke(refresh):
    response = await post(REVOKE, data={"token": refresh})
    if response.status_code == 200:
        return
    if response.status_code == 400:
        try:
            if response.json().get("error") == "invalid_token":
                return
        except (AttributeError, ValueError):
            pass
    raise GoogleError("rejected")


class GmailAdapter(BaseChannelAdapter):
    channel = "email"
    adapter_name = "Gmail"
    simulated = False

    def validate_payload(self, content, recipient):
        try:
            validate_email(
                recipient["email"], check_deliverability=False, allow_smtputf8=False
            )
        except (KeyError, EmailNotValidError, TypeError):
            return ["Invalid recipient"]
        for field, limit in (("subject", 250), ("body", 25000)):
            value = content.get(field)
            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > limit
                or "{{" in value
                or "}}" in value
            ):
                return ["Invalid or unresolved email content"]
        if not content["subject"].isprintable():
            return ["Invalid subject"]
        return []

    def message(self, address, content):
        if self.validate_payload(content, {"email": address}):
            raise HTTPException(
                409, "Check addresses, subject, body and unresolved placeholders."
            )
        mail = EmailMessage(policy=SMTP)
        mail["To"] = validate_email(
            address, check_deliverability=False, allow_smtputf8=False
        ).ascii_email
        mail["Subject"] = content["subject"]
        mail.set_content(content["body"])
        return encode(mail.as_bytes())

    async def send(self, access, raw):
        # Only a definite throttling rejection is safe to retry. A timeout or
        # 5xx after submission may already have queued the message at Google.
        for attempt in range(2):
            response = await post(
                SEND, headers={"Authorization": f"Bearer {access}"}, json={"raw": raw}
            )
            if response.status_code == 401:
                raise GoogleError("unauthorized")
            if response.status_code == 429 and not attempt:
                delay = response.headers.get("Retry-After", "2")
                if delay in {"0", "1", "2", "3"}:
                    await asyncio.sleep(max(1, int(delay)))
                    continue
            if response.status_code == 200:
                try:
                    if response.json().get("id"):
                        return "accepted"
                except (ValueError, AttributeError):
                    pass
            if 400 <= response.status_code < 500 and response.status_code != 408:
                return "rejected"
            return "unknown"
