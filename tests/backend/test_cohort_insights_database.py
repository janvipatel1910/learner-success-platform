"""PostgreSQL checks for the tutor cohort insights report."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from skillpulse.core.insights import build_insights
from skillpulse.db import cohort_insights as insights_repository
from skillpulse.db.connection import get_engine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_DATABASE_TESTS") != "true",
        reason="Set RUN_DATABASE_TESTS=true to run database checks.",
    ),
    pytest.mark.usefixtures("demo_course_content"),
]

ORGANIZATION_ID = UUID("10000000-0000-0000-0000-000000000001")
OTHER_ORGANIZATION_ID = UUID("10000000-0000-0000-0000-000000000099")
COURSE_ID = UUID("40000000-0000-0000-0000-000000000001")
COHORT_ID = UUID("42000000-0000-0000-0000-000000000001")
VPC_TOPIC = UUID("41000000-0000-0000-0000-000000000001")
S3_TOPIC = UUID("41000000-0000-0000-0000-000000000002")
# Seeded understanding checks: Learner One Green on VPC, Yellow on S3;
# Learner Two Green on VPC, Red on S3.
LEARNER_ONE = UUID("20000000-0000-0000-0000-000000000003")
LEARNER_TWO = UUID("20000000-0000-0000-0000-000000000004")
VPC_QUIZ = UUID("63000000-0000-0000-0000-000000000001")
S3_QUIZ = UUID("63000000-0000-0000-0000-000000000002")


@contextmanager
def submitted_attempt(
    learner_id: UUID,
    assessment_id: UUID,
    topic_id: UUID,
    *,
    answers: int,
    correct: int,
) -> Iterator[None]:
    """Insert one submitted attempt with chosen results, then remove it."""

    attempt_id = uuid4()
    with get_engine().begin() as connection:
        question_ids = connection.execute(
            text(
                """
                SELECT q.id
                FROM assessment_questions AS aq
                JOIN questions AS q ON q.id = aq.question_id
                WHERE aq.assessment_id = :assessment_id
                  AND q.topic_id = :topic_id
                ORDER BY aq.sequence_number
                LIMIT :answers
                """
            ),
            {
                "assessment_id": assessment_id,
                "topic_id": topic_id,
                "answers": answers,
            },
        ).scalars().all()
        assert len(question_ids) == answers
        connection.execute(
            text(
                """
                INSERT INTO assessment_attempts (
                    id, assessment_id, learner_id, attempt_number,
                    submitted_at, score, percentage, passed, status
                )
                VALUES (
                    :id, :assessment_id, :learner_id, 900,
                    NOW(), :correct, :percentage, FALSE, 'submitted'
                )
                """
            ),
            {
                "id": attempt_id,
                "assessment_id": assessment_id,
                "learner_id": learner_id,
                "correct": correct,
                "percentage": round(100 * correct / answers, 2),
            },
        )
        for index, question_id in enumerate(question_ids):
            connection.execute(
                text(
                    """
                    INSERT INTO question_responses (
                        attempt_id, question_id, is_correct, marks_awarded
                    )
                    VALUES (:attempt_id, :question_id, :is_correct, 0)
                    """
                ),
                {
                    "attempt_id": attempt_id,
                    "question_id": question_id,
                    "is_correct": index < correct,
                },
            )
    try:
        yield
    finally:
        with get_engine().begin() as connection:
            connection.execute(
                text("DELETE FROM assessment_attempts WHERE id = :id"),
                {"id": attempt_id},
            )


def report():
    topics, rows = insights_repository.load_insight_inputs(
        ORGANIZATION_ID,
        COURSE_ID,
        COHORT_ID,
    )
    return build_insights(topics, rows)


def test_report_lists_course_topics_in_order() -> None:
    result = report()

    assert [topic.topic_title for topic in result.topics] == [
        "Networking and VPC",
        "Storage and S3",
    ]
    vpc = result.topics[0]
    assert vpc.green == 2
    assert vpc.understanding_checks == 2


def test_confident_low_scorer_and_unsure_high_scorer_are_found() -> None:
    with (
        submitted_attempt(
            LEARNER_TWO, VPC_QUIZ, VPC_TOPIC, answers=6, correct=1
        ),
        submitted_attempt(
            LEARNER_ONE, S3_QUIZ, S3_TOPIC, answers=6, correct=6
        ),
    ):
        result = report()

    strugglers = [
        (item.learner_id, item.topic_id) for item in result.hidden_strugglers
    ]
    achievers = [
        (item.learner_id, item.topic_id) for item in result.doubting_achievers
    ]
    assert (LEARNER_TWO, VPC_TOPIC) in strugglers
    assert (LEARNER_ONE, S3_TOPIC) in achievers


def test_other_organisation_sees_nothing() -> None:
    topics, rows = insights_repository.load_insight_inputs(
        OTHER_ORGANIZATION_ID,
        COURSE_ID,
        COHORT_ID,
    )

    assert topics == []
    assert rows == []
