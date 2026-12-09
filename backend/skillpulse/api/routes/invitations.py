"""Administrator API for inviting people to an organisation."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError

from skillpulse.api.dependencies.auth import (
    OrganizationAccess,
    require_organization_roles,
)
from skillpulse.core.identity_admin import (
    IdentityAdminError,
    IdentityUserExistsError,
    delete_identity_user,
    invite_identity_user,
)
from skillpulse.db.identity import MembershipRole
from skillpulse.db.invitations import (
    CohortNotFoundError,
    UserAlreadyExistsError,
    create_invitation,
)
from skillpulse.schemas.invitations import InvitationCreate, InvitationResponse

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/invitations",
    tags=["invitations"],
)

_require_admin_access = require_organization_roles(MembershipRole.ADMIN)

AdminAccess = Annotated[
    OrganizationAccess,
    Depends(_require_admin_access),
]

_ALREADY_EXISTS = "A user with this email already exists."
_UNAVAILABLE = "The invitation service is unavailable."
_COHORT_NOT_FOUND = "Cohort was not found."


def _undo_identity_user(subject: str) -> None:
    """Remove a Firebase user whose invitation could not be saved."""

    try:
        delete_identity_user(subject)
    except IdentityAdminError:
        logger.error("Could not remove Firebase user after a failed invitation.")


@router.post(
    "",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a person to the organisation",
)
def create_organization_invitation(
    payload: InvitationCreate,
    access: AdminAccess,
) -> InvitationResponse:
    """Create a Firebase account, save the invite and return a set-up link."""

    try:
        identity = invite_identity_user(
            email=payload.email,
            full_name=payload.full_name,
        )
    except IdentityUserExistsError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, _ALREADY_EXISTS) from exc
    except (IdentityAdminError, ValueError) as exc:
        logger.warning("Firebase invitation failed: %s", exc.__class__.__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _UNAVAILABLE) from exc

    try:
        invitation = create_invitation(
            organization_id=access.organization_id,
            email=payload.email,
            full_name=payload.full_name,
            role=payload.role,
            auth_subject=identity.subject,
            cohort_id=payload.cohort_id,
        )
    except CohortNotFoundError as exc:
        _undo_identity_user(identity.subject)
        raise HTTPException(status.HTTP_404_NOT_FOUND, _COHORT_NOT_FOUND) from exc
    except UserAlreadyExistsError as exc:
        _undo_identity_user(identity.subject)
        raise HTTPException(status.HTTP_409_CONFLICT, _ALREADY_EXISTS) from exc
    except SQLAlchemyError as exc:
        _undo_identity_user(identity.subject)
        logger.warning("Invitation save failed: %s", exc.__class__.__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _UNAVAILABLE) from exc

    return InvitationResponse(
        user_id=invitation.user_id,
        membership_id=invitation.membership_id,
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        # Admins are not placed in a cohort, so report no cohort for them.
        cohort_id=None if payload.role is MembershipRole.ADMIN else payload.cohort_id,
        setup_link=identity.setup_link,
    )
