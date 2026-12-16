import datetime

import pytest
from pydantic import ValidationError

from app.keyboards.inline.post_generator_filters import transform_auction_date_to_range
from app.services.post_generation.lang_chain_agent.schemas import get_final_lots_response_schema


class _FixedDate(datetime.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 16)


def test_only_today_ends_on_the_next_calendar_day(monkeypatch):
    monkeypatch.setattr(
        "app.keyboards.inline.post_generator_filters.datetime.date",
        _FixedDate,
    )
    assert transform_auction_date_to_range("Only today") == {
        "auction_date_from": "2026-12-16",
        "auction_date_to": "2026-12-17",
    }


def test_today_to_tomorrow_stays_wider_than_only_today(monkeypatch):
    monkeypatch.setattr(
        "app.keyboards.inline.post_generator_filters.datetime.date",
        _FixedDate,
    )
    assert transform_auction_date_to_range("From Today to Tomorrow") == {
        "auction_date_from": "2026-12-16",
        "auction_date_to": "2026-12-18",
    }


def test_duplicate_final_lot_ids_are_kept_once():
    schema = get_final_lots_response_schema(10, 10)
    parsed = schema.model_validate(
        {
            "lot_ids": [1, 1, 1, 2, 2, 3, 4, 5, 6, 7],
            "is_need_more_lots": False,
            "lots_needed": 0,
        }
    )
    assert parsed.lot_ids == [1, 2, 3, 4, 5, 6, 7]


def test_empty_unique_lot_ids_fail_validation():
    schema = get_final_lots_response_schema(10, 10)
    with pytest.raises(ValidationError):
        schema.model_validate(
            {
                "lot_ids": [0, 0, -1],
                "is_need_more_lots": False,
                "lots_needed": 0,
            }
        )
    with pytest.raises(ValidationError):
        schema.model_validate(
            {
                "lot_ids": [],
                "is_need_more_lots": False,
                "lots_needed": 0,
            }
        )
