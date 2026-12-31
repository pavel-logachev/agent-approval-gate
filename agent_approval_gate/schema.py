"""Time helpers shared by the approval gate."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator

MSK = timezone(timedelta(hours=3))


def now() -> datetime:
    return datetime.now(UTC)


def utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=MSK)
    return value.astimezone(UTC)


def blank_null(value):
    return None if value == "" else value


Time = Annotated[datetime, AfterValidator(utc)]
OptionalTime = Annotated[Time | None, BeforeValidator(blank_null)]
