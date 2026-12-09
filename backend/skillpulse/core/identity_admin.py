"""Firebase Authentication administrator operations used for invitations.

An invited person gets a Firebase account with no password. The admin is
given a one-time set-up link (a Firebase password-reset link) to send them,
so they choose their own password. This avoids the free plan's daily limit
on emails sent by Firebase.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from skillpulse.core.config import get_settings


class IdentityUserExistsError(Exception):
    """Raised when the email already has a Firebase account."""


class IdentityAdminError(Exception):
    """Raised when a Firebase administrator call fails for any other reason."""


@dataclass(frozen=True, slots=True)
class InvitedIdentity:
    """The new Firebase user and the link that lets them set a password."""

    subject: str
    setup_link: str


@lru_cache(maxsize=1)
def get_firebase_app() -> Any:
    """Return the Firebase Admin app, created from the service account secret."""

    import firebase_admin
    from firebase_admin import credentials

    settings = get_settings()
    project_id = settings.validated_firebase_project_id()
    if settings.firebase_service_account_json is None:
        raise IdentityAdminError("Firebase service account is not configured.")

    try:
        key = json.loads(settings.firebase_service_account_json.get_secret_value())
        certificate = credentials.Certificate(key)
    except (ValueError, KeyError) as exc:
        raise IdentityAdminError("Firebase service account is not valid.") from exc

    return firebase_admin.initialize_app(
        certificate,
        {"projectId": project_id},
        name="skillpulse-admin",
    )


def invite_identity_user(*, email: str, full_name: str) -> InvitedIdentity:
    """Create a Firebase user and return their ID and a password set-up link."""

    from firebase_admin import auth, exceptions

    app = get_firebase_app()
    try:
        user = auth.create_user(
            email=email,
            display_name=full_name,
            email_verified=False,
            app=app,
        )
    except auth.EmailAlreadyExistsError as exc:
        raise IdentityUserExistsError(email) from exc
    except (exceptions.FirebaseError, ValueError) as exc:
        raise IdentityAdminError("Firebase could not create the user.") from exc

    try:
        link = auth.generate_password_reset_link(email, app=app)
    except (exceptions.FirebaseError, ValueError) as exc:
        # Without a link the person cannot sign in, so undo the account.
        delete_identity_user(user.uid)
        raise IdentityAdminError("Firebase could not create a set-up link.") from exc

    return InvitedIdentity(subject=user.uid, setup_link=link)


def delete_identity_user(subject: str) -> None:
    """Delete a Firebase user, used to undo an invite that failed to save."""

    from firebase_admin import auth, exceptions

    try:
        auth.delete_user(subject, app=get_firebase_app())
    except auth.UserNotFoundError:
        return
    except (exceptions.FirebaseError, ValueError) as exc:
        raise IdentityAdminError("Firebase could not delete the user.") from exc
