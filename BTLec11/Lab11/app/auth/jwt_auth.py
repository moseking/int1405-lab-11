"""A local HS256 issuer and the Bearer dependency used by order routes."""

from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.config import AUDIENCE, ISSUER

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False, scheme_name="BearerJWT", bearerFormat="JWT")


def issue_token(secret, subject, lifetime_seconds=900):
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("subject must be nonempty")
    if not 1 <= lifetime_seconds <= 3600:
        raise ValueError("token lifetime must be between 1 and 3600 seconds")
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": subject, "iss": ISSUER, "aud": AUDIENCE, "iat": now,
                       "exp": now + timedelta(seconds=lifetime_seconds)}, secret, algorithm=ALGORITHM)


def verify_token(secret, token):
    try:
        claims = jwt.decode(token, secret, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                            options={"require": ["sub", "iss", "aud", "iat", "exp"]})
    except (TypeError, OverflowError) as exc:
        raise jwt.InvalidTokenError("invalid claim type") from exc
    if not isinstance(claims["sub"], str) or not claims["sub"].strip():
        raise jwt.InvalidTokenError("invalid subject")
    return claims["sub"]


def require_bearer(request: Request,
                   credential: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]):
    if credential is not None and len(request.headers.getlist("authorization")) == 1:
        try:
            return verify_token(request.app.state.settings.secret, credential.credentials)
        except jwt.InvalidTokenError:
            pass
    raise HTTPException(status_code=401, detail="Valid Bearer token required",
                        headers={"WWW-Authenticate": "Bearer"})

