import pytest
from scheduler.repository import AppointmentRepository
from scheduler.service import AppointmentService, BusinessConfig

@pytest.fixture
def service(tmp_path):
    repo = AppointmentRepository(str(tmp_path / "test.db"))
    return AppointmentService(repo, BusinessConfig(slot_minutes=30, buffer_minutes=10))

@pytest.fixture
def repo(service):
    return service.repository
