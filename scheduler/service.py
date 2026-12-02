from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from .repository import ValidationError, BookingError

UTC = timezone.utc

@dataclass
class BusinessConfig:
    timezone_name: str = "Asia/Kolkata"
    slot_minutes: int = 30
    buffer_minutes: int = 10
    working_hours: dict = field(default_factory=lambda: {
        0: ("09:00", "17:00"), 1: ("09:00", "17:00"),
        2: ("09:00", "17:00"), 3: ("09:00", "17:00"),
        4: ("09:00", "17:00")
    })

class AppointmentService:
    def __init__(self, repository, config=None):
        self.repository = repository
        self.config = config or BusinessConfig()
        self.local_tz = ZoneInfo(self.config.timezone_name)

    def _parse_start(self, value):
        try:
            parsed = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            raise ValidationError("Start time must be ISO 8601 and include a timezone offset.")
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValidationError("Start time must include a timezone offset, e.g. +05:30.")
        return parsed.astimezone(self.local_tz)

    @staticmethod
    def _utc(value):
        return value.astimezone(UTC).isoformat()

    def _validate_window(self, start, end):
        if start.date() != end.date():
            raise ValidationError("Appointments cannot cross midnight.")
        day = start.date().isoformat()
        if self.repository.is_holiday(day):
            raise ValidationError("Appointments cannot be booked on a holiday.")
        hours = self.repository.get_working_hours(start.weekday(), self.config.working_hours)
        if not hours:
            raise ValidationError("This date is outside working days.")
        opening = datetime.combine(start.date(), time.fromisoformat(hours[0]), self.local_tz)
        closing = datetime.combine(start.date(), time.fromisoformat(hours[1]), self.local_tz)
        if start < opening or end > closing:
            raise ValidationError("Appointment must fit within working hours.")

    def available_slots(self, date_text):
        try:
            target = date.fromisoformat(date_text)
            if target.isoformat() != date_text:
                raise ValueError()
        except (TypeError, ValueError):
            raise ValidationError("Date must use YYYY-MM-DD.")
        if self.repository.is_holiday(date_text):
            return []
        hours = self.repository.get_working_hours(target.weekday(), self.config.working_hours)
        if not hours:
            return []
        cursor = datetime.combine(target, time.fromisoformat(hours[0]), self.local_tz)
        closing = datetime.combine(target, time.fromisoformat(hours[1]), self.local_tz)
        duration = timedelta(minutes=self.config.slot_minutes)
        result = []
        while cursor + duration <= closing:
            end = cursor + duration
            if not self.repository.has_conflict(self._utc(cursor), self._utc(end),
                                                self.config.buffer_minutes):
                result.append({"start": cursor.isoformat(), "end": end.isoformat(),
                               "label": cursor.strftime("%I:%M %p")})
            cursor += duration
        return result

    def book(self, customer_name, start_text, duration_minutes=None):
        name = (customer_name or "").strip()
        if not name:
            raise ValidationError("Customer name is required.")
        duration = self.config.slot_minutes if duration_minutes is None else duration_minutes
        if not isinstance(duration, int) or duration < 1 or duration > 240:
            raise ValidationError("Duration must be a whole number between 1 and 240 minutes.")
        start = self._parse_start(start_text)
        end = start + timedelta(minutes=duration)
        self._validate_window(start, end)
        return self.repository.create_booking(name, self._utc(start), self._utc(end), self)
