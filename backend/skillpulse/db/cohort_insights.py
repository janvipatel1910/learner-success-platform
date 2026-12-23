"""Read the raw numbers behind the tutor cohort insights report."""

from uuid import UUID

from sqlalchemy import text

from skillpulse.core.insights import LearnerTopicRow, TopicRow
from skillpulse.db.connection import get_engine

_SCOPE = """
    scope AS (
        SELECT h.id AS cohort_id, h.course_id, c.organization_id
        FROM cohorts AS h
        JOIN courses AS c
            ON c.id = h.course_id
        WHERE
            h.id = :cohort_id
            AND h.course_id = :course_id
            AND c.organization_id = :organization_id
    )
"""

_LIST_TOPICS = text(
    f"""
    WITH {_SCOPE}
    SELECT t.id AS topic_id, t.title, t.sequence_number
    FROM scope AS s
    JOIN topics AS t
        ON t.course_id = s.course_id
    ORDER BY t.sequence_number
    """
)

# Only active learners with an active student membership are counted,
# matching the rest of the tutor views.
_LIST_LEARNER_TOPICS = text(
    f"""
    WITH {_SCOPE},
    learners AS (
        SELECT u.id AS learner_id, u.full_name
        FROM scope AS s
        JOIN cohort_memberships AS cm
            ON cm.cohort_id = s.cohort_id
            AND cm.cohort_role = 'learner'
            AND cm.status = 'active'
        JOIN users AS u
            ON u.id = cm.user_id
            AND u.status = 'active'
        JOIN organization_memberships AS om
            ON om.organization_id = s.organization_id
            AND om.user_id = u.id
            AND om.role = 'student'
            AND om.status = 'active'
    ),
    answers AS (
        SELECT
            aa.learner_id,
            q.topic_id,
            COUNT(*) AS answers,
            COUNT(*) FILTER (WHERE qr.is_correct) AS correct
        FROM scope AS s
        JOIN assessments AS a
            ON a.course_id = s.course_id
        JOIN assessment_attempts AS aa
            ON aa.assessment_id = a.id
            AND aa.status = 'submitted'
        JOIN learners AS l
            ON l.learner_id = aa.learner_id
        JOIN question_responses AS qr
            ON qr.attempt_id = aa.id
            AND qr.is_correct IS NOT NULL
        JOIN questions AS q
            ON q.id = qr.question_id
        GROUP BY aa.learner_id, q.topic_id
    ),
    confidence AS (
        SELECT
            uc.learner_id,
            cs.topic_id,
            COUNT(*) AS checks,
            SUM(uc.confidence_score) AS confidence_total,
            COUNT(*) FILTER (WHERE uc.rating = 'green') AS green,
            COUNT(*) FILTER (WHERE uc.rating = 'yellow') AS yellow,
            COUNT(*) FILTER (WHERE uc.rating = 'red') AS red
        FROM scope AS s
        JOIN class_sessions AS cs
            ON cs.cohort_id = s.cohort_id
        JOIN understanding_checks AS uc
            ON uc.session_id = cs.id
        JOIN learners AS l
            ON l.learner_id = uc.learner_id
        GROUP BY uc.learner_id, cs.topic_id
    )
    SELECT
        l.learner_id,
        l.full_name,
        COALESCE(a.topic_id, c.topic_id) AS topic_id,
        COALESCE(a.answers, 0) AS answers,
        COALESCE(a.correct, 0) AS correct,
        COALESCE(c.checks, 0) AS checks,
        COALESCE(c.confidence_total, 0) AS confidence_total,
        COALESCE(c.green, 0) AS green,
        COALESCE(c.yellow, 0) AS yellow,
        COALESCE(c.red, 0) AS red
    FROM learners AS l
    JOIN (
        SELECT learner_id, topic_id FROM answers
        UNION
        SELECT learner_id, topic_id FROM confidence
    ) AS pairs
        ON pairs.learner_id = l.learner_id
    LEFT JOIN answers AS a
        ON a.learner_id = pairs.learner_id
        AND a.topic_id = pairs.topic_id
    LEFT JOIN confidence AS c
        ON c.learner_id = pairs.learner_id
        AND c.topic_id = pairs.topic_id
    ORDER BY l.full_name, l.learner_id
    """
)


def load_insight_inputs(
    organization_id: UUID,
    course_id: UUID,
    cohort_id: UUID,
) -> tuple[list[TopicRow], list[LearnerTopicRow]]:
    """Return the course topics and per-learner, per-topic counts."""

    parameters = {
        "organization_id": organization_id,
        "course_id": course_id,
        "cohort_id": cohort_id,
    }

    with get_engine().connect() as connection:
        topics = [
            TopicRow(
                topic_id=row["topic_id"],
                title=row["title"],
                sequence_number=row["sequence_number"],
            )
            for row in connection.execute(_LIST_TOPICS, parameters).mappings()
        ]
        rows = [
            LearnerTopicRow(
                learner_id=row["learner_id"],
                full_name=row["full_name"],
                topic_id=row["topic_id"],
                answers=int(row["answers"]),
                correct=int(row["correct"]),
                checks=int(row["checks"]),
                confidence_total=int(row["confidence_total"]),
                green=int(row["green"]),
                yellow=int(row["yellow"]),
                red=int(row["red"]),
            )
            for row in connection.execute(
                _LIST_LEARNER_TOPICS,
                parameters,
            ).mappings()
        ]

    return topics, rows
