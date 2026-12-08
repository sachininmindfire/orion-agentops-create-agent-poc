import os
from uuid import UUID

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient


def verified_employee(authorization: str = Header(default="")) -> str:
    tenant = os.environ["ENTRA_TENANT_ID"]
    audience = os.environ["ENTRA_API_AUDIENCE"]
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="A bearer access token is required")
    token = authorization[7:]
    issuer = f"https://login.microsoftonline.com/{tenant}/v2.0"
    jwks = PyJWKClient(f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys")
    try:
        key = jwks.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], audience=audience, issuer=issuer,
            options={"require": ["exp", "iat", "iss", "aud", "oid", "tid", "scp"]},
        )
        if (not isinstance(claims["tid"], str) or not isinstance(claims["scp"], str)
                or claims["tid"].lower() != tenant.lower() or "leave.read" not in claims["scp"].split()):
            raise ValueError("The required delegated scope or tenant is missing")
        return str(UUID(claims["oid"]))
    except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=401, detail="Invalid employee access token") from exc
