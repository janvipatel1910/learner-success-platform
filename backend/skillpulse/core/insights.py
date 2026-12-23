"""Turn per-learner, per-topic numbers into a tutor insights report.

Confidence comes from the learner's own Green / Yellow / Red rating after
class (stored as 100 / 60 / 20). Competence comes from the share of quiz and
exam questions on that topic the learner answered correctly.

The rules are deliberately simple and shown to tutors, so they can judge the
result themselves. A learner-topic pair is only compared when it has at least
MINIMUM_ANSWERS answered questions, because one or two answers say very
little about what someone knows.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from skillpulse.schemas.cohort_insights import (
    CohortInsightsResponse,
    InsightThresholds,
    LearnerTopicInsight,
    TopicInsight,
)

MINIMUM_ANSWERS = 5
CONFIDENT_AT_LEAST = 80  # mostly Green
STRUGGLING_BELOW = 50  # fewer than half correct
UNSURE_AT_MOST = 60  # Yellow or Red on average
STRONG_AT_LEAST = 80  # most answers correct
RETEACH_BELOW = 60  # cohort average for a topic

THRESHOLDS = InsightThresholds(
    minimum_answers=MINIMUM_ANSWERS,
    confident_at_least=CONFIDENT_AT_LEAST,
    struggling_below=STRUGGLING_BELOW,
    unsure_at_most=UNSURE_AT_MOST,
    strong_at_least=STRONG_AT_LEAST,
    reteach_below=RETEACH_BELOW,
)


@dataclass(frozen=True)
class TopicRow:
    """One course topic."""

    topic_id: UUID
    title: str
    sequence_number: int


@dataclass(frozen=True)
class LearnerTopicRow:
    """Raw numbers for one learner on one topic."""

    learner_id: UUID
    full_name: str
    topic_id: UUID
    answers: int
    correct: int
    checks: int
    confidence_total: int
    green: int
    yellow: int
    red: int


def _percent(part: float, whole: float) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def build_insights(
    topics: Iterable[TopicRow],
    rows: Iterable[LearnerTopicRow],
) -> CohortInsightsResponse:
    """Build the report from raw counts. Pure function: easy to test."""

    topic_list = sorted(topics, key=lambda topic: topic.sequence_number)
    titles = {topic.topic_id: topic.title for topic in topic_list}
    row_list = [row for row in rows if row.topic_id in titles]

    topic_insights: list[TopicInsight] = []
    for topic in topic_list:
        topic_rows = [row for row in row_list if row.topic_id == topic.topic_id]
        answers = sum(row.answers for row in topic_rows)
        correct = sum(row.correct for row in topic_rows)
        checks = sum(row.checks for row in topic_rows)
        confidence_total = sum(row.confidence_total for row in topic_rows)
        quiz_score = _percent(correct, answers)
        topic_insights.append(
            TopicInsight(
                topic_id=topic.topic_id,
                topic_title=topic.title,
                sequence_number=topic.sequence_number,
                answers=answers,
                learners_assessed=sum(1 for row in topic_rows if row.answers),
                quiz_score=quiz_score,
                understanding_checks=checks,
                green=sum(row.green for row in topic_rows),
                yellow=sum(row.yellow for row in topic_rows),
                red=sum(row.red for row in topic_rows),
                average_confidence=(
                    round(confidence_total / checks, 1) if checks else None
                ),
                reteach=(
                    answers >= MINIMUM_ANSWERS
                    and quiz_score is not None
                    and quiz_score < RETEACH_BELOW
                ),
            )
        )

    hidden_strugglers: list[LearnerTopicInsight] = []
    doubting_achievers: list[LearnerTopicInsight] = []
    for row in row_list:
        if row.answers < MINIMUM_ANSWERS or not row.checks:
            continue
        quiz_score = round(100 * row.correct / row.answers, 1)
        confidence = round(row.confidence_total / row.checks, 1)
        insight = LearnerTopicInsight(
            learner_id=row.learner_id,
            full_name=row.full_name,
            topic_id=row.topic_id,
            topic_title=titles[row.topic_id],
            answers=row.answers,
            quiz_score=quiz_score,
            average_confidence=confidence,
            gap=round(confidence - quiz_score, 1),
        )
        if confidence >= CONFIDENT_AT_LEAST and quiz_score < STRUGGLING_BELOW:
            hidden_strugglers.append(insight)
        elif confidence <= UNSURE_AT_MOST and quiz_score >= STRONG_AT_LEAST:
            doubting_achievers.append(insight)

    hidden_strugglers.sort(key=lambda item: (-item.gap, item.full_name))
    doubting_achievers.sort(key=lambda item: (item.gap, item.full_name))

    return CohortInsightsResponse(
        thresholds=THRESHOLDS,
        total_answers=sum(row.answers for row in row_list),
        learners_with_answers=len(
            {row.learner_id for row in row_list if row.answers}
        ),
        topics=topic_insights,
        hidden_strugglers=hidden_strugglers,
        doubting_achievers=doubting_achievers,
    )
