import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Any

from fastapi import HTTPException, status

from backend.config import Settings


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _b64decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + padding)


def _json_dumps(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()


def create_access_token(
    *,
    subject: str,
    role: str,
    department: str,
    settings: Settings,
) -> tuple[str, int]:
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "department": department,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "exp": int(expires_at.timestamp()),
        "iat": int(datetime.now(timezone.utc).timestamp()),
    }
    signing_input = f"{_b64encode(_json_dumps(header))}.{_b64encode(_json_dumps(payload))}"
    signature = hmac.new(
        settings.jwt_secret.encode(),
        signing_input.encode(),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_b64encode(signature)}", settings.access_token_minutes * 60


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        header_raw, payload_raw, signature_raw = token.split(".")
    except ValueError as exc:
        raise _credentials_error("Malformed token") from exc

    signing_input = f"{header_raw}.{payload_raw}"
    expected = hmac.new(
        settings.jwt_secret.encode(),
        signing_input.encode(),
        hashlib.sha256,
    ).digest()
    try:
        supplied = _b64decode(signature_raw)
    except Exception as exc:
        raise _credentials_error("Invalid token signature") from exc
    if not hmac.compare_digest(expected, supplied):
        raise _credentials_error("Invalid token signature")

    try:
        header = json.loads(_b64decode(header_raw))
        payload = json.loads(_b64decode(payload_raw))
    except Exception as exc:
        raise _credentials_error("Invalid token payload") from exc

    if header.get("alg") != "HS256":
        raise _credentials_error("Unsupported token algorithm")
    if payload.get("iss") != settings.jwt_issuer or payload.get("aud") != settings.jwt_audience:
        raise _credentials_error("Invalid token audience")
    if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
        raise _credentials_error("Token expired")
    return payload


def _credentials_error(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
