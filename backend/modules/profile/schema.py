import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAYS: tuple[Weekday, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlayerProfile(InputModel):
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]
    chess_com_username: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
        ]
        | None
    ) = None
    rating: Annotated[int, Field(strict=True, ge=1, le=9999)] | None = None


class TrainingSchedule(InputModel):
    days: Annotated[list[Weekday], Field(min_length=1, max_length=7)]
    session_minutes: Annotated[int, Field(strict=True, ge=1, le=1440)]

    @field_validator("days")
    @classmethod
    def order_unique_days(cls, days: list[Weekday]) -> list[Weekday]:
        if len(set(days)) != len(days):
            raise ValueError("Training days must be unique.")
        return [day for day in WEEKDAYS if day in days]


class CampaignConfiguration(InputModel):
    goal: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    target_date: date
    time_control: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)
    ]

    @field_validator("target_date", mode="before")
    @classmethod
    def require_calendar_date(cls, value: object) -> object:
        if type(value) is date or (
            isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
        ):
            return value
        raise ValueError("Provide a calendar date in YYYY-MM-DD format.")


class Configuration(InputModel):
    profile: PlayerProfile
    schedule: TrainingSchedule
    campaign: CampaignConfiguration | None = None


class SavedConfiguration(Configuration):
    revision: Annotated[int, Field(strict=True, ge=1)]


class SetupState(BaseModel):
    configuration: SavedConfiguration | None
