"""Tutor insights: where learners' confidence and quiz results disagree."""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError

from skillpulse.api.dependencies.auth import (
    OrganizationAccess,
    require_organization_roles,
)
from skillpulse.core.insights import build_insights
from skillpulse.db import cohort_insights as insights_repository
from skillpulse.db import cohort_memberships as membership_repository
from skillpulse.db import cohorts as cohort_repository
from skillpulse.db.identity import MembershipRole
from skillpulse.schemas.cohort_insights import CohortInsightsResponse
from skillpulse.schemas.enrollment import CohortRole

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/catalog", tags=["cohort insights"])

_require_staff_role = require_organization_roles(
    MembershipRole.TUTOR,
    MembershipRole.ADMIN,
)

StaffRoleAccess = Annotated[
    OrganizationAccess,
    Depends(_require_staff_role),
]


def _insights_unavailable(exc: SQLAlchemyError) -> HTTPException:
    logger.warning(
        "Cohort insights database operation failed: %s",
        exc.__class__.__name__,
    )
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Cohort insights service is unavailable.",
    )


@router.get(
    "/courses/{course_id}/cohorts/{cohort_id}/insights",
    response_model=CohortInsightsResponse,
)
def get_cohort_insights(
    course_id: UUID,
    cohort_id: UUID,
    access: StaffRoleAccess,
) -> CohortInsightsResponse:
    """Return the insights report for an admin or the cohort's tutor."""

    try:
        cohort = cohort_repository.get_cohort(
            access.organization_id,
            course_id,
            cohort_id,
        )
        if cohort is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cohort was not found.",
            )

        if MembershipRole.ADMIN not in access.roles and not (
            membership_repository.has_active_cohort_role(
                access.organization_id,
                course_id,
                cohort_id,
                access.user.user_id,
                CohortRole.TUTOR,
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tutor is not assigned to this cohort.",
            )

        topics, rows = insights_repository.load_insight_inputs(
            access.organization_id,
            course_id,
            cohort_id,
        )
    except SQLAlchemyError as exc:
        raise _insights_unavailable(exc) from exc

    return build_insights(topics, rows)
