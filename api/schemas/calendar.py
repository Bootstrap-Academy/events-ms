import enum
from typing import Literal

from pydantic import Field

from api.schemas import BaseModel
from api.schemas.user import UserInfo


class EventType(enum.Enum):
    WEBINAR = "webinar"
    COACHING = "coaching"


class Event(BaseModel):
    id: str = Field(description="The ID of the event")
    type: EventType = Field(description="The type of the event")
    title: str | None = Field(default=None, description="The title of the event")
    description: str | None = Field(default=None, description="The description of the event")
    skill_id: str | None = Field(default=None, description="The skill ID")
    start: int = Field(description="The start time of the event")
    duration: int = Field(description="The duration of the event in minutes")
    price: int | None = Field(
        default=None, description="Offer price, or known charge for a booked coaching; null means unconfirmed"
    )
    payment_state: str | None = Field(default=None, description="Payment status of the current booking, if applicable")
    admin_link: str | None = Field(default=None, description="The meeting link for the instructor")
    link: str | None = Field(default=None, description="The meeting link for participants")
    instructor: UserInfo | None = Field(default=None, description="The instructor")
    instructor_rating: float | None = Field(
        default=None, description="Rating of the instructor for the corresponding skill"
    )
    booked: bool = Field(description="Whether the event is booked")
    bookable: bool = Field(description="Whether the event is bookable")


class Webinar(Event):
    type: Literal[EventType.WEBINAR] = Field(default=EventType.WEBINAR, description="The type of the event")
    creation_date: int = Field(description="Creation date")
    max_participants: int = Field(description="Maximum number of participants")
    participants: int = Field(description="Number of registered participants")


class Coaching(Event):
    type: Literal[EventType.COACHING] = Field(default=EventType.COACHING, description="The type of the event")
    student: UserInfo | None = Field(default=None, description="The student (booked coachings only)")


class CalendarToken(BaseModel):
    ics_token: str = Field(description="The token to access the calendar via the ics endpoint")


class Calendar(CalendarToken):
    events: list[Webinar | Coaching] = Field(description="List of events")
