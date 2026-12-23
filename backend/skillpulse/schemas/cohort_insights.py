"""API schemas for the tutor cohort insights report."""

from uuid import UUID

from pydantic import BaseModel


class TopicInsight(BaseModel):
    """How the cohort is doing on one course topic."""

    topic_id: UUID
    topic_title: str
    sequence_number: int
    answers: int
    learners_assessed: int
    quiz_score: float | None
    understanding_checks: int
    green: int
    yellow: int
    red: int
    average_confidence: float | None
    reteach: bool


class LearnerTopicInsight(BaseModel):
    """One learner whose confidence and quiz results disagree on a topic."""

    learner_id: UUID
    full_name: str
    topic_id: UUID
    topic_title: str
    answers: int
    quiz_score: float
    average_confidence: float
    gap: float


class InsightThresholds(BaseModel):
    """The rules used, shown to tutors so the report is transparent."""

    minimum_answers: int
    confident_at_least: int
    struggling_below: int
    unsure_at_most: int
    strong_at_least: int
    reteach_below: int


class CohortInsightsResponse(BaseModel):
    """Cohort-level analysis of confidence against quiz performance."""

    thresholds: InsightThresholds
    total_answers: int
    learners_with_answers: int
    topics: list[TopicInsight]
    hidden_strugglers: list[LearnerTopicInsight]
    doubting_achievers: list[LearnerTopicInsight]
