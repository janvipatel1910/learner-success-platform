from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from skillpulse.api.routes.auth import router as auth_router
from skillpulse.api.routes.blocker_interventions import (
    router as blocker_intervention_router,
)
from skillpulse.api.routes.catalog import router as catalog_router
from skillpulse.api.routes.certificate_eligibility import (
    router as certificate_eligibility_router,
)
from skillpulse.api.routes.certificate_issuance import router as certificate_issuance_router
from skillpulse.api.routes.class_sessions import router as class_session_router
from skillpulse.api.routes.cohort_insights import router as cohort_insights_router
from skillpulse.api.routes.enrollments import router as enrollment_router
from skillpulse.api.routes.final_project_reviews import router as final_project_review_router
from skillpulse.api.routes.final_projects import router as final_project_router
from skillpulse.api.routes.health import router as health_router
from skillpulse.api.routes.invitations import router as invitation_router
from skillpulse.api.routes.module_assessments import router as module_assessment_router
from skillpulse.api.routes.module_assignments import router as module_assignment_router
from skillpulse.api.routes.module_progress import router as module_progress_router
from skillpulse.api.routes.practice_assessments import router as practice_assessment_router
from skillpulse.api.routes.readiness import router as readiness_router
from skillpulse.api.routes.session_engagement import (
    router as session_engagement_router,
)
from skillpulse.core.config import Settings, get_settings
from skillpulse.db.connection import close_database_connections


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    close_database_connections()


def create_application(settings: Settings | None = None) -> FastAPI:
    application_settings = settings or get_settings()

    application = FastAPI(
        title=application_settings.app_name,
        version=application_settings.app_version,
        description=(
            "Learner-success API for assessments, labs, blockers, "
            "interventions and explainable exam readiness."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=application_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router)
    # Same checks under /api, so they can be reached through CloudFront
    # (which only forwards /api/* to the server) by the uptime monitor.
    application.include_router(
        health_router,
        prefix="/api",
        include_in_schema=False,
    )
    application.include_router(
        auth_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        catalog_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        class_session_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        session_engagement_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        cohort_insights_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        blocker_intervention_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        enrollment_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        readiness_router,
        prefix=application_settings.api_prefix,
    )

    application.include_router(
        module_progress_router,
        prefix=application_settings.api_prefix,
    )

    application.include_router(
        module_assessment_router,
        prefix=application_settings.api_prefix,
    )

    application.include_router(
        final_project_router,
        prefix=application_settings.api_prefix,
    )

    application.include_router(
        final_project_review_router,
        prefix=application_settings.api_prefix,
    )

    application.include_router(
        certificate_eligibility_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        certificate_issuance_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        practice_assessment_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        invitation_router,
        prefix=application_settings.api_prefix,
    )
    application.include_router(
        module_assignment_router,
        prefix=application_settings.api_prefix,
    )
    @application.get("/", include_in_schema=False)
    def service_information() -> dict[str, str]:
        return {
            "service": application_settings.app_name,
            "version": application_settings.app_version,
            "documentation": "/docs",
            "health": "/health",
            "readiness": "/ready",
            "authentication": f"{application_settings.api_prefix}/auth/me",
        }

    return application


app = create_application()
