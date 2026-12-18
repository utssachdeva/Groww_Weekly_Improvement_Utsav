from pydantic import ValidationError
import pytest

from src.models import IDENTITY_FIELDS, Review


def _valid_review_kwargs(**overrides: object) -> dict:
    data: dict = {
        "review_id": "r1",
        "package_id": "com.nextbillion.groww",
        "rating": 4,
        "title": "ok",
        "text": "app is fine",
        "submitted_at": "2026-01-15T00:00:00Z",
        "locale": "en_IN",
        "source": "play_public_export",
    }
    data.update(overrides)
    return data


def test_review_required_fields() -> None:
    review = Review.model_validate(_valid_review_kwargs())
    dumped = review.model_dump()
    for field in (
        "review_id",
        "package_id",
        "rating",
        "title",
        "text",
        "submitted_at",
        "locale",
        "source",
    ):
        assert field in dumped


def test_review_does_not_serialize_identity_fields() -> None:
    extras = {name: "should-not-appear" for name in IDENTITY_FIELDS}
    review = Review.model_validate(_valid_review_kwargs(**extras))
    dumped = review.model_dump()
    for name in IDENTITY_FIELDS:
        assert name not in dumped
        assert not hasattr(review, name)


def test_review_rating_bounds() -> None:
    with pytest.raises(ValidationError):
        Review.model_validate(_valid_review_kwargs(rating=0))
    with pytest.raises(ValidationError):
        Review.model_validate(_valid_review_kwargs(rating=6))
