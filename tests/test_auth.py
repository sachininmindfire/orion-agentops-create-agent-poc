from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
import jwt
import pytest

from hr_leave import auth

TENANT = "11111111-1111-1111-1111-111111111111"
OID = "00000000-0000-0000-0000-000000000042"


@pytest.fixture
def signed_token(monkeypatch):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv("ENTRA_TENANT_ID", TENANT)
    monkeypatch.setenv("ENTRA_API_AUDIENCE", "api://leave")
    monkeypatch.setattr(auth, "PyJWKClient", lambda _: SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=private.public_key())
    ))
    def make(**overrides):
        now = datetime.now(timezone.utc)
        claims = {
            "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
            "aud": "api://leave", "tid": TENANT, "oid": OID,
            "scp": "leave.read", "iat": now, "exp": now + timedelta(minutes=5),
        }
        claims.update(overrides)
        return "Bearer " + jwt.encode(claims, private, algorithm="RS256")
    return make


def test_valid_delegated_token(signed_token):
    assert auth.verified_employee(signed_token()) == OID


@pytest.mark.parametrize("override", [
    {"aud": "api://another"}, {"tid": "22222222-2222-2222-2222-222222222222"},
    {"scp": "other"}, {"oid": "not-a-uuid"},
    {"scp": ["leave.read"]},
    {"exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
])
def test_wrong_or_expired_token_rejected(signed_token, override):
    with pytest.raises(HTTPException) as exc:
        auth.verified_employee(signed_token(**override))
    assert exc.value.status_code == 401
