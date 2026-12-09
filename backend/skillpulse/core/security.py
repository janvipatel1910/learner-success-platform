"""Firebase Authentication ID-token verification."""

from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError

from skillpulse.core.config import Settings, get_settings

# Google's public signing keys for Firebase ID tokens, in JWK format.
FIREBASE_JWKS_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/"
    "securetoken@system.gserviceaccount.com"
)


class AuthenticationConfigurationError(RuntimeError):
    """Raised when trusted authentication settings are unavailable."""


class TokenVerificationError(ValueError):
    """Raised when an ID token cannot be trusted."""


class FirebaseIdTokenVerifier:
    """Verify Firebase ID-token signatures and required claims.

    Follows Firebase's rules for verifying ID tokens with a third-party JWT
    library: RS256 signature from Google's keys, issuer and audience set to
    the project, not expired, issued and authenticated in the past, and a
    non-empty subject (the Firebase user ID).
    """

    def __init__(self, settings: Settings) -> None:
        try:
            project_id = settings.validated_firebase_project_id()
        except ValueError as exc:
            raise AuthenticationConfigurationError(
                "Authentication is not configured."
            ) from exc

        self._project_id = project_id
        self._issuer = settings.firebase_issuer
        self._clock_skew_seconds = settings.jwt_clock_skew_seconds
        self._jwks_client = PyJWKClient(FIREBASE_JWKS_URL)

    def verify(self, token: str) -> dict[str, Any]:
        """Verify a signed Firebase ID token and return trusted claims."""

        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._project_id,
                issuer=self._issuer,
                leeway=self._clock_skew_seconds,
                options={
                    "require": ["aud", "auth_time", "exp", "iat", "iss", "sub"],
                },
            )
        except (InvalidTokenError, PyJWKClientError) as exc:
            raise TokenVerificationError("Invalid access token.") from exc

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 128:
            raise TokenVerificationError("Invalid access token.")

        auth_time = claims.get("auth_time")
        if not isinstance(auth_time, int | float) or auth_time > claims["iat"] + (
            self._clock_skew_seconds
        ):
            raise TokenVerificationError("Invalid access token.")

        return claims


@lru_cache(maxsize=1)
def get_token_verifier() -> FirebaseIdTokenVerifier:
    """Return the shared verifier and its cached Google key client."""

    return FirebaseIdTokenVerifier(get_settings())
