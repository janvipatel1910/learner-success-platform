from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from skillpulse.core.config import Settings
from skillpulse.core.security import (
    AuthenticationConfigurationError,
    FirebaseIdTokenVerifier,
    TokenVerificationError,
)


@pytest.fixture(scope="module")
def private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        firebase_project_id="skillpulse-example",
        jwt_clock_skew_seconds=0,
    )


def _valid_claims(settings: Settings) -> dict[str, Any]:
    now = datetime.now(UTC)

    return {
        "aud": settings.firebase_project_id,
        "auth_time": int((now - timedelta(minutes=1)).timestamp()),
        "exp": now + timedelta(minutes=5),
        "iat": now,
        "iss": settings.firebase_issuer,
        "sub": "example-firebase-uid",
        "email": "demo.learner@example.com",
    }


def _encode_token(
    claims: dict[str, Any],
    private_key: rsa.RSAPrivateKey,
) -> str:
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


def _configure_signing_key(
    verifier: FirebaseIdTokenVerifier,
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signing_key = SimpleNamespace(key=private_key.public_key())
    monkeypatch.setattr(
        verifier._jwks_client,
        "get_signing_key_from_jwt",
        lambda _: signing_key,
    )


def test_valid_firebase_id_token_is_accepted(
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings()
    verifier = FirebaseIdTokenVerifier(settings)
    _configure_signing_key(verifier, private_key, monkeypatch)
    token = _encode_token(_valid_claims(settings), private_key)

    claims = verifier.verify(token)

    assert claims["sub"] == "example-firebase-uid"


@pytest.mark.parametrize(
    ("claim_name", "invalid_value"),
    [
        ("aud", "another-project"),
        ("iss", "https://securetoken.google.com/another-project"),
        ("sub", ""),
    ],
)
def test_invalid_firebase_claim_is_rejected(
    claim_name: str,
    invalid_value: str,
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings()
    verifier = FirebaseIdTokenVerifier(settings)
    _configure_signing_key(verifier, private_key, monkeypatch)
    claims = _valid_claims(settings)
    claims[claim_name] = invalid_value
    token = _encode_token(claims, private_key)

    with pytest.raises(TokenVerificationError, match="Invalid access token"):
        verifier.verify(token)


def test_expired_access_token_is_rejected(
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings()
    verifier = FirebaseIdTokenVerifier(settings)
    _configure_signing_key(verifier, private_key, monkeypatch)
    claims = _valid_claims(settings)
    claims["exp"] = datetime.now(UTC) - timedelta(minutes=1)
    token = _encode_token(claims, private_key)

    with pytest.raises(TokenVerificationError, match="Invalid access token"):
        verifier.verify(token)


def test_token_with_untrusted_signature_is_rejected(
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings()
    verifier = FirebaseIdTokenVerifier(settings)
    _configure_signing_key(verifier, private_key, monkeypatch)
    untrusted_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    token = _encode_token(_valid_claims(settings), untrusted_key)

    with pytest.raises(TokenVerificationError, match="Invalid access token"):
        verifier.verify(token)


@pytest.mark.parametrize("missing_claim", ["aud", "auth_time", "sub"])
def test_token_missing_a_required_claim_is_rejected(
    missing_claim: str,
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings()
    verifier = FirebaseIdTokenVerifier(settings)
    _configure_signing_key(verifier, private_key, monkeypatch)
    claims = _valid_claims(settings)
    del claims[missing_claim]
    token = _encode_token(claims, private_key)

    with pytest.raises(TokenVerificationError, match="Invalid access token"):
        verifier.verify(token)


def test_sign_in_time_in_the_future_is_rejected(
    private_key: rsa.RSAPrivateKey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings()
    verifier = FirebaseIdTokenVerifier(settings)
    _configure_signing_key(verifier, private_key, monkeypatch)
    claims = _valid_claims(settings)
    claims["auth_time"] = int((datetime.now(UTC) + timedelta(hours=1)).timestamp())
    token = _encode_token(claims, private_key)

    with pytest.raises(TokenVerificationError, match="Invalid access token"):
        verifier.verify(token)


def test_missing_firebase_configuration_fails_closed() -> None:
    with pytest.raises(
        AuthenticationConfigurationError,
        match="Authentication is not configured",
    ):
        FirebaseIdTokenVerifier(Settings(_env_file=None))
