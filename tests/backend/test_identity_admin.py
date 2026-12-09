"""Firebase invitation helper tests (no network: Firebase calls are faked)."""

from types import SimpleNamespace

import pytest
from firebase_admin import auth, exceptions

from skillpulse.core import identity_admin
from skillpulse.core.config import Settings

APP = object()


@pytest.fixture
def firebase(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Replace the Firebase Admin calls with recorders."""

    state = SimpleNamespace(created=[], deleted=[], create_error=None, link_error=None)

    def create_user(**kwargs):
        assert kwargs["app"] is APP
        if state.create_error is not None:
            raise state.create_error
        state.created.append(kwargs)
        return SimpleNamespace(uid="new-firebase-uid")

    def generate_password_reset_link(email, app):
        assert app is APP
        if state.link_error is not None:
            raise state.link_error
        return f"https://example.firebaseapp.com/__/auth/action?email={email}"

    def delete_user(uid, app):
        assert app is APP
        state.deleted.append(uid)

    monkeypatch.setattr(identity_admin, "get_firebase_app", lambda: APP)
    monkeypatch.setattr(auth, "create_user", create_user)
    monkeypatch.setattr(auth, "generate_password_reset_link", generate_password_reset_link)
    monkeypatch.setattr(auth, "delete_user", delete_user)
    return state


def test_invite_creates_user_without_password_and_returns_setup_link(firebase) -> None:
    invited = identity_admin.invite_identity_user(
        email="new.learner@example.com",
        full_name="New Learner",
    )

    assert invited.subject == "new-firebase-uid"
    assert invited.setup_link.startswith("https://example.firebaseapp.com/")
    created = firebase.created[0]
    assert created["email"] == "new.learner@example.com"
    assert created["display_name"] == "New Learner"
    assert "password" not in created


def test_existing_email_is_reported(firebase) -> None:
    firebase.create_error = auth.EmailAlreadyExistsError("exists", None, None)

    with pytest.raises(identity_admin.IdentityUserExistsError):
        identity_admin.invite_identity_user(email="a@example.com", full_name="A")


def test_other_firebase_errors_become_admin_errors(firebase) -> None:
    firebase.create_error = exceptions.PermissionDeniedError("denied")

    with pytest.raises(identity_admin.IdentityAdminError):
        identity_admin.invite_identity_user(email="a@example.com", full_name="A")


def test_failed_setup_link_undoes_the_new_user(firebase) -> None:
    firebase.link_error = exceptions.UnavailableError("down")

    with pytest.raises(identity_admin.IdentityAdminError, match="set-up link"):
        identity_admin.invite_identity_user(email="a@example.com", full_name="A")

    assert firebase.deleted == ["new-firebase-uid"]


def test_deleting_a_missing_user_is_not_an_error(monkeypatch) -> None:
    def delete_user(uid, app):
        raise auth.UserNotFoundError("gone")

    monkeypatch.setattr(identity_admin, "get_firebase_app", lambda: APP)
    monkeypatch.setattr(auth, "delete_user", delete_user)

    identity_admin.delete_identity_user("missing-uid")


def test_missing_service_account_fails_closed(monkeypatch) -> None:
    identity_admin.get_firebase_app.cache_clear()
    monkeypatch.setattr(
        identity_admin,
        "get_settings",
        lambda: Settings(_env_file=None, firebase_project_id="skillpulse-example"),
    )

    with pytest.raises(identity_admin.IdentityAdminError, match="not configured"):
        identity_admin.get_firebase_app()

    identity_admin.get_firebase_app.cache_clear()


def test_invalid_service_account_fails_closed(monkeypatch) -> None:
    identity_admin.get_firebase_app.cache_clear()
    monkeypatch.setattr(
        identity_admin,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            firebase_project_id="skillpulse-example",
            firebase_service_account_json="not json",
        ),
    )

    with pytest.raises(identity_admin.IdentityAdminError, match="not valid"):
        identity_admin.get_firebase_app()

    identity_admin.get_firebase_app.cache_clear()
