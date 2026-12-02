import pytest
from scheduler.repository import BookingError, ValidationError
from scheduler.service import AppointmentService, BusinessConfig
from scheduler.repository import AppointmentRepository

def test_slots_use_india_timezone(service):
    slots = service.available_slots("2026-12-07")
    assert slots[0]["label"] == "09:00 AM"
    assert slots[-1]["label"] == "04:30 PM"
    assert slots[0]["start"].endswith("+05:30")

def test_holiday_has_no_slots(service, repo):
    repo.add_holiday("2026-12-07", "Holiday")
    assert service.available_slots("2026-12-07") == []

def test_weekend_has_no_slots(service):
    assert service.available_slots("2026-12-06") == []

def test_overlapping_booking_rejected(service):
    service.book("Asha", "2026-12-07T10:00:00+05:30")
    with pytest.raises(BookingError, match="overlaps"):
        service.book("Mehul", "2026-12-07T10:20:00+05:30")

def test_buffer_time_prevents_adjacent_booking(service):
    service.book("Asha", "2026-12-07T10:00:00+05:30")
    with pytest.raises(BookingError, match="buffer"):
        service.book("Mehul", "2026-12-07T10:40:00+05:30")

def test_exact_boundary_allowed_when_buffer_is_zero(tmp_path):
    repo = AppointmentRepository(str(tmp_path / "boundary.db"))
    svc = AppointmentService(repo, BusinessConfig(buffer_minutes=0))
    svc.book("Asha", "2026-12-07T10:00:00+05:30")
    svc.book("Mehul", "2026-12-07T10:30:00+05:30")

def test_timezone_offset_is_required(service):
    with pytest.raises(ValidationError, match="timezone offset"):
        service.book("Asha", "2026-12-07T10:00:00")

def test_outside_working_hours_rejected(service):
    with pytest.raises(ValidationError, match="working hours"):
        service.book("Asha", "2026-12-07T08:30:00+05:30")

def test_soft_delete_and_restore(service, repo):
    booking_id = service.book("Asha", "2026-12-07T10:00:00+05:30")
    assert repo.soft_delete(booking_id)
    record = repo.get_booking(booking_id)
    assert record["deleted_at"] is not None
    assert record["retention_until"]
    repo.restore(booking_id, service)
    assert repo.get_booking(booking_id)["deleted_at"] is None

def test_restore_rechecks_conflicts(service, repo):
    old_id = service.book("Asha", "2026-12-07T10:00:00+05:30")
    repo.soft_delete(old_id)
    service.book("Mehul", "2026-12-07T10:00:00+05:30")
    with pytest.raises(BookingError, match="Cannot restore"):
        repo.restore(old_id, service)

def test_appointment_cannot_cross_midnight(service):
    with pytest.raises(ValidationError, match="cross midnight"):
        service.book("Asha", "2026-12-07T16:50:00+05:30", 30)
