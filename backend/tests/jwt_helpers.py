import json
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt import PyJWK

TEST_SUPABASE_URL = "http://localhost:54321"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_KID = "test-es256-kid"

_EC_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
_TEST_PUBLIC_JWK = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(_EC_PRIVATE_KEY.public_key()))
_TEST_PUBLIC_JWK["kid"] = TEST_KID
_TEST_PUBLIC_JWK["use"] = "sig"
_TEST_PUBLIC_JWK["alg"] = "ES256"
TEST_SIGNING_KEY = PyJWK.from_dict(_TEST_PUBLIC_JWK)


class TestJWKSClient:
    def get_signing_key_from_jwt(self, _token: str) -> PyJWK:
        return TEST_SIGNING_KEY


def make_test_jwt(
    user_id: str,
    email: str,
    *,
    issuer: str = TEST_ISSUER,
    exp_offset_seconds: int = 3600,
) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": user_id,
            "email": email,
            "aud": "authenticated",
            "iss": issuer,
            "role": "authenticated",
            "iat": now,
            "exp": now + exp_offset_seconds,
        },
        _EC_PRIVATE_KEY,
        algorithm="ES256",
        headers={"kid": TEST_KID},
    )
