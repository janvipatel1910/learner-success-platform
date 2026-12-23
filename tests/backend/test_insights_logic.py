"""Tests for the pure insights calculation."""

from uuid import UUID

from skillpulse.core.insights import (
    MINIMUM_ANSWERS,
    LearnerTopicRow,
    TopicRow,
    build_insights,
)

VPC = UUID("41000000-0000-0000-0000-000000000001")
S3 = UUID("41000000-0000-0000-0000-000000000002")
AMY = UUID("20000000-0000-0000-0000-0000000000a1")
RAJ = UUID("20000000-0000-0000-0000-0000000000a2")

TOPICS = [
    TopicRow(topic_id=S3, title="Storage and S3", sequence_number=2),
    TopicRow(topic_id=VPC, title="Networking and VPC", sequence_number=1),
]


def row(
    learner_id: UUID,
    topic_id: UUID,
    *,
    answers: int,
    correct: int,
    ratings: tuple[str, ...] = (),
    name: str = "Learner",
) -> LearnerTopicRow:
    scores = {"green": 100, "yellow": 60, "red": 20}
    return LearnerTopicRow(
        learner_id=learner_id,
        full_name=name,
        topic_id=topic_id,
        answers=answers,
        correct=correct,
        checks=len(ratings),
        confidence_total=sum(scores[rating] for rating in ratings),
        green=ratings.count("green"),
        yellow=ratings.count("yellow"),
        red=ratings.count("red"),
    )


def test_confident_learner_with_low_scores_is_a_hidden_struggler() -> None:
    report = build_insights(
        TOPICS,
        [row(AMY, VPC, answers=10, correct=3, ratings=("green",), name="Amy")],
    )

    assert [item.full_name for item in report.hidden_strugglers] == ["Amy"]
    struggler = report.hidden_strugglers[0]
    assert struggler.topic_title == "Networking and VPC"
    assert struggler.quiz_score == 30.0
    assert struggler.average_confidence == 100.0
    assert struggler.gap == 70.0
    assert report.doubting_achievers == []


def test_unsure_learner_with_high_scores_is_a_doubting_achiever() -> None:
    report = build_insights(
        TOPICS,
        [row(RAJ, S3, answers=8, correct=8, ratings=("red", "yellow"), name="Raj")],
    )

    assert [item.full_name for item in report.doubting_achievers] == ["Raj"]
    assert report.doubting_achievers[0].average_confidence == 40.0
    assert report.hidden_strugglers == []


def test_learner_who_says_red_and_scores_low_is_not_hidden() -> None:
    # They already asked for help, so the existing Red filter covers them.
    report = build_insights(
        TOPICS,
        [row(AMY, VPC, answers=10, correct=1, ratings=("red",))],
    )

    assert report.hidden_strugglers == []
    assert report.doubting_achievers == []


def test_too_few_answers_are_not_compared() -> None:
    report = build_insights(
        TOPICS,
        [
            row(
                AMY,
                VPC,
                answers=MINIMUM_ANSWERS - 1,
                correct=0,
                ratings=("green",),
            )
        ],
    )

    assert report.hidden_strugglers == []
    assert report.topics[0].reteach is False


def test_no_understanding_check_means_no_comparison() -> None:
    report = build_insights(TOPICS, [row(AMY, VPC, answers=10, correct=0)])

    assert report.hidden_strugglers == []
    assert report.topics[0].average_confidence is None


def test_topic_summary_is_weighted_by_answers_and_ordered() -> None:
    report = build_insights(
        TOPICS,
        [
            row(AMY, VPC, answers=10, correct=2, ratings=("green",)),
            row(RAJ, VPC, answers=2, correct=2, ratings=("yellow", "red")),
        ],
    )

    vpc, s3 = report.topics
    assert vpc.topic_title == "Networking and VPC"
    assert vpc.answers == 12
    assert vpc.learners_assessed == 2
    assert vpc.quiz_score == 33.3
    assert (vpc.green, vpc.yellow, vpc.red) == (1, 1, 1)
    assert vpc.average_confidence == 60.0
    assert vpc.reteach is True
    assert s3.answers == 0
    assert s3.quiz_score is None
    assert s3.reteach is False
    assert report.total_answers == 12
    assert report.learners_with_answers == 2


def test_strugglers_sorted_by_largest_gap() -> None:
    report = build_insights(
        TOPICS,
        [
            row(AMY, VPC, answers=10, correct=4, ratings=("green",), name="Amy"),
            row(RAJ, VPC, answers=10, correct=0, ratings=("green",), name="Raj"),
        ],
    )

    assert [item.full_name for item in report.hidden_strugglers] == ["Raj", "Amy"]


def test_rows_for_unknown_topics_are_ignored() -> None:
    other = UUID("41000000-0000-0000-0000-000000000099")
    report = build_insights(
        TOPICS,
        [row(AMY, other, answers=10, correct=0, ratings=("green",))],
    )

    assert report.hidden_strugglers == []
    assert report.total_answers == 0
