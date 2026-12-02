# Mediahigh — Appointment Slot Scheduler

**Stage 1: Core Engineering | Python + Flask + SQLite**

A starter appointment booking service for a regional Gujarati news portal. It generates
slots from working hours, holidays, appointment duration, buffer time, and active bookings.

## Features
- Slot generation in `Asia/Kolkata` timezone.
- Monday–Friday, 09:00–17:00 default working hours.
- Configurable slot length and buffer.
- Holiday exclusion and conflict detection.
- Clear validation and conflict messages.
- Soft deletes only, restore path, and a seven-year retention timestamp.
- SQLite write transaction (`BEGIN IMMEDIATE`) rechecks conflicts before inserting.
- Pytest suite for overlaps, boundaries, holidays, timezone, restore and retention.

## Setup
Python 3.10+ is required.

```bash
python -m venv .venv
# Windows
.venv\\Scripts\\activate
# macOS/Linux
source .venv/bin/activate
pip install -r requirements.txt
```

## Run
```bash
python app.py
```
Open http://127.0.0.1:5000. The database is created at `instance/mediahigh.db`.
Set `MEDIAHIGH_DB` to change the database path.

## Tests
```bash
pytest -v
```
The included `test-report.txt` and `test-report.png` show the generated test run.

## API
- `GET /` — booking page
- `GET /api/slots?date=YYYY-MM-DD` — available slots
- `POST /api/bookings` — create booking; JSON:
  `{"customer_name":"Asha","start":"2026-12-07T10:00:00+05:30","duration_minutes":30}`
- `GET /api/bookings/<id>` — read booking
- `DELETE /api/bookings/<id>` — soft-delete booking
- `POST /api/bookings/<id>/restore` — restore booking
- `POST /api/holidays` — add holiday; JSON: `{"date":"2026-12-25","name":"Holiday"}`

Conflict responses use HTTP 409; invalid input uses HTTP 400.

## Design note

### Data model
`appointments` stores customer name, UTC start/end, creation timestamp, soft-delete
timestamp, and retention-until timestamp. `holidays` stores local holiday dates.
`working_hours` supports per-weekday opening/closing times and enabled status.

### Algorithms
1. Parse incoming ISO-8601 timestamps with an explicit offset.
2. Convert to `Asia/Kolkata`; store instants in UTC.
3. Generate 30-minute candidate slots inside configured working hours.
4. Exclude holidays, non-working days, and buffered overlaps.
5. Serialize booking writes using SQLite `BEGIN IMMEDIATE`, check for conflicts inside
   the transaction, then insert.
6. Soft-delete by setting `deleted_at`. Restore only after checking for conflicts again.

### Edge cases and retention
- Intervals are half-open (`[start, end)`); exact adjacency is allowed when buffer is zero.
- The default 10-minute buffer is applied on both sides of each appointment.
- Naive datetimes, out-of-hours bookings, holidays and cross-midnight appointments are rejected.
- A restore can fail if another active booking now conflicts.
- No hard-delete function or purge endpoint exists. `retention_until` is set to at least
  seven years after creation. Backups and access controls are still required operationally.

## Before production
Confirm Mediahigh's real working hours, holidays and appointment policy. Add authentication,
CSRF protection, HTTPS, backups, audit logging and monitoring. For multi-server production,
use PostgreSQL and database-level concurrency protection rather than relying on SQLite.
