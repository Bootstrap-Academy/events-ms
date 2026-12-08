"""Contract regressions across the Pydantic 2 migration."""

from datetime import datetime, timezone

import pytest
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError

from api.schemas.calendar import Calendar, Coaching, EventType, Webinar
from api.schemas.user import UserAccessToken, UserInfo
from api.schemas.user_export import CoinOperation, SettlementClaim
from api.schemas.webinars import UpdateWebinar

EVENT: dict[str, object] = {"id": "event", "start": 1, "duration": 30, "booked": False, "bookable": True}
WEBINAR = EVENT | {"creation_date": 0, "max_participants": 4, "participants": 0}


def test__partial_webinar_update_keeps_omitted_fields() -> None:
    update = UpdateWebinar()
    assert update.model_dump(exclude_unset=True) == {}
    assert all(value is None for value in update.model_dump().values())


def test__optional_event_fields_default_to_none_and_event_types_stay_fixed() -> None:
    webinar, coaching = Webinar.model_validate(WEBINAR), Coaching.model_validate(EVENT)
    assert (webinar.title, webinar.price, webinar.instructor, coaching.student) == (None, None, None, None)
    calendar = Calendar(ics_token="token", events=[webinar, coaching])
    assert [event["type"] for event in jsonable_encoder(calendar)["events"]] == ["webinar", "coaching"]
    with pytest.raises(ValidationError):
        Webinar.model_validate(WEBINAR | {"type": EventType.COACHING})


def test__unknown_fields_are_rejected_except_in_tokens_and_user_info() -> None:
    with pytest.raises(ValidationError):
        UpdateWebinar.model_validate({"unknown": 1})
    token = UserAccessToken.model_validate(
        {"uid": "user", "rt": "session", "exp": 1, "data": {"email_verified": True, "admin": False, "name": "Name"}}
    )
    assert token.to_user().model_dump() == {"id": "user", "email_verified": True, "admin": False}
    assert UserInfo.model_validate({"id": 42, "name": "Name"}).model_dump() == {"id": "42", "avatar_url": None}


def test__export_timestamps_keep_isoformat() -> None:
    timestamp = datetime(2026, 9, 4, 10, 0, 0, 123456, tzinfo=timezone.utc)
    claim = jsonable_encoder(
        SettlementClaim(id="claim", event_id="event", created_at=timestamp, coins=None, resolved_at=None)
    )
    assert (claim["created_at"], claim["resolved_at"]) == (timestamp.isoformat(), None)
    operation = CoinOperation(
        id="operation", event_id="event", coins=1, description="text", completed_at=timestamp, attempts=0
    )
    assert jsonable_encoder(operation)["completed_at"] == "2026-09-04T10:00:00.123456+00:00"
