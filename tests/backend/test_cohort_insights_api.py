"""Tests for the tutor cohort insights route."""

from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from skillpulse.api.dependencies.auth import get_current_user
from skillpulse.api.routes import cohort_insights as insights_routes
from skillpulse.core.insights import LearnerTopicRow, TopicRow
from skillpulse.db.identity import (
    AuthenticatedUser,
    MembershipRole,
    OrganizationMembership,
)

ORGANIZATION_ID = UUID("10000000-0000-0000-0000-000000000001")
USER_ID = UUID("20000000-0000-0000-0000-000000000002")
LEARNER_ID = UUID("20000000-0000-0000-0000-000000000003")
COURSE_ID = UUID("40000000-0000-0000-0000-000000000001")
COHORT_ID = UUID("42000000-0000-0000-0000-000000000001")
TOPIC_ID = UUID("41000000-0000-0000-0000-000000000001")

PATH = f"/api/v1/catalog/courses/{COURSE_ID}/cohorts/{COHORT_ID}/insights"
HEADERS = {"X-Organization-ID": str(ORGANIZATION_ID)}

TOPICS = [TopicRow(topic_id=TOPIC_ID, title="Networking and VPC", sequence_number=1)]
ROWS = [
    LearnerTopicRow(
        learner_id=LEARNER_ID,
        full_name="Synthetic Learner",
        topic_id=TOPIC_ID,
        answers=10,
        correct=2,
        checks=1,
        confidence_total=100,
        green=1,
        yellow=0,
        red=0,
    )
]


def create_application(role: MembershipRole) -> FastAPI:
    application = FastAPI()
    application.include_router(insights_routes.router, prefix="/api/v1")

    def override_user() -> AuthenticatedUser:
        return AuthenticatedUser(
            user_id=USER_ID,
            email="current.user@skillpulse.example",
            full_name="Current User",
            memberships=(
                OrganizationMembership(
                    organization_id=ORGANIZATION_ID,
                    organization_name="SkillPulse Demo Academy",
                    organization_slug="skillpulse-demo-academy",
                    role=role,
                ),
            ),
        )

    application.dependency_overrides[get_current_user] = override_user
    return application


def unexpected(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("Must not be called.")


def stub(
    monkeypatch: pytest.MonkeyPatch,
    *,
    cohort: object = object(),
    is_tutor: object = lambda *_args: True,
    load: object = lambda *_args: (TOPICS, ROWS),
) -> None:
    monkeypatch.setattr(
        insights_routes.cohort_repository,
        "get_cohort",
        lambda *_args: cohort,
    )
    monkeypatch.setattr(
        insights_routes.membership_repository,
        "has_active_cohort_role",
        is_tutor,
    )
    monkeypatch.setattr(
        insights_routes.insights_repository,
        "load_insight_inputs",
        load,
    )


def test_assigned_tutor_gets_report(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []

    def fake_load(*args: object) -> tuple[list[TopicRow], list[LearnerTopicRow]]:
        calls.append(args)
        return TOPICS, ROWS

    stub(monkeypatch, load=fake_load)
    with TestClient(create_application(MembershipRole.TUTOR)) as client:
        response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert body["hidden_strugglers"][0]["full_name"] == "Synthetic Learner"
    assert body["hidden_strugglers"][0]["quiz_score"] == 20.0
    assert body["topics"][0]["reteach"] is True
    assert body["thresholds"]["minimum_answers"] == 5
    assert calls == [(ORGANIZATION_ID, COURSE_ID, COHORT_ID)]


def test_admin_does_not_need_tutor_assignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub(monkeypatch, is_tutor=unexpected)
    with TestClient(create_application(MembershipRole.ADMIN)) as client:
        response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 200


def test_unassigned_tutor_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    stub(monkeypatch, is_tutor=lambda *_args: False, load=unexpected)
    with TestClient(create_application(MembershipRole.TUTOR)) as client:
        response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 403
    assert response.json() == {"detail": "Tutor is not assigned to this cohort."}


def test_student_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    stub(monkeypatch, cohort=unexpected, is_tutor=unexpected, load=unexpected)
    monkeypatch.setattr(
        insights_routes.cohort_repository, "get_cohort", unexpected
    )
    with TestClient(create_application(MembershipRole.STUDENT)) as client:
        response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 403


def test_unknown_cohort_returns_404(monkeypatch: pytest.MonkeyPatch) -> None:
    stub(monkeypatch, cohort=None, is_tutor=unexpected, load=unexpected)
    with TestClient(create_application(MembershipRole.ADMIN)) as client:
        response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 404
    assert response.json() == {"detail": "Cohort was not found."}


def test_database_failure_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: object) -> None:
        raise SQLAlchemyError("down")

    stub(monkeypatch, load=broken)
    with TestClient(create_application(MembershipRole.TUTOR)) as client:
        response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 503
    assert response.json() == {"detail": "Cohort insights service is unavailable."}
