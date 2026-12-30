from datetime import datetime, timezone
import secrets
import unittest

import jwt

from app.auth.jwt_auth import issue_token, verify_token
from app.config import AUDIENCE, ISSUER, Settings


class JwtTests(unittest.TestCase):
    def setUp(self):
        self.secret = secrets.token_hex(32)

    def token(self, **changes):
        now = int(datetime.now(timezone.utc).timestamp())
        claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "alice", "iat": now, "exp": now + 60}
        if changes.get("exp") is None and "exp" in changes:
            del claims["exp"]
            del changes["exp"]
        claims.update(changes)
        return jwt.encode(claims, self.secret, algorithm="HS256")

    def test_valid_token_passes(self):
        self.assertEqual(verify_token(self.secret, issue_token(self.secret, "alice")), "alice")

    def test_wrong_signature_is_rejected(self):
        with self.assertRaises(jwt.InvalidSignatureError):
            verify_token(self.secret, issue_token(secrets.token_hex(32), "alice"))

    def test_expired_token_is_rejected(self):
        with self.assertRaises(jwt.ExpiredSignatureError):
            verify_token(self.secret, self.token(exp=1, iat=0))

    def test_invalid_issuer_and_audience_are_rejected(self):
        for claims in ({"iss": "wrong"}, {"aud": "wrong"}):
            with self.subTest(claims=claims), self.assertRaises(jwt.InvalidTokenError):
                verify_token(self.secret, self.token(**claims))

    def test_missing_expiration_and_blank_subject_are_rejected(self):
        for claims in ({"exp": None}, {"sub": " "}):
            with self.subTest(claims=claims), self.assertRaises(jwt.InvalidTokenError):
                verify_token(self.secret, self.token(**claims))

    def test_malformed_token_is_rejected(self):
        for token in ("invalid.jwt", self.token(iat=[]), self.token(exp={})):
            with self.subTest(), self.assertRaises(jwt.InvalidTokenError):
                verify_token(self.secret, token)

    def test_short_secret_rejected(self):
        with self.assertRaises(ValueError):
            Settings("short", None)

