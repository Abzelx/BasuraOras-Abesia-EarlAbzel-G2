# BasuraOras

Barangay garbage-collection schedule app (Django templates + PostgreSQL/Supabase).

## Features
**Standard features (Project Development 1)** – registration, login/logout, role-based dashboards (Resident / Barangay Staff), user profile.

**Core feature (Project Development 2): Missed Collection Reporting**
A resident reports that a scheduled pickup on their street did not happen. Barangay staff review the report and move it through its life-cycle.

| Who | What they can do |
|---|---|
| Resident | File a report for a scheduled collection of **their own street** (last 7 days), view their own reports (filter by status), edit the description while it is still *Submitted* |
| Staff | See reports for **their own barangay**, acknowledge / resolve / dismiss with a response (dismissal needs an explanation), manage collection schedules (add, edit, delete or deactivate) for their barangay's streets |

Business rules enforced (SDD): BR-08–BR-11 (schedules), BR-20–BR-25 (reports) – e.g. one report per schedule per date, max 3 reports per 24 h, status flow `SUBMITTED → ACKNOWLEDGED → RESOLVED` or `→ DISMISSED`, final statuses can't change, reports are never deleted.
Data lives in three tables: `locations_street` → `pickups_collectionschedule` → `pickups_missedreport` (linked to `accounts_user` twice: reporter and handler).

## Setup
```bash
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt            # includes Pillow for profile photos
copy .env.example .env           # macOS/Linux: cp .env.example .env  -> fill in SECRET_KEY and DATABASE_URL (Supabase)
python manage.py makemigrations locations accounts pickups   # only needed if migration files are missing
python manage.py migrate
python manage.py seed_locations  # sample barangay + streets
python manage.py createsuperuser
python manage.py runserver
```
Then in `/admin/` create a **staff** user (role = Staff, barangay = the sample barangay) and run `python manage.py seed_schedules` for sample collection days. Open http://127.0.0.1:8000/

## Running the tests
All tests (Standard Features + core feature + hardening):
```bash
python manage.py test
```
Only the core feature (Missed Collection Reporting and schedules):
```bash
python manage.py test pickups
```
Only the account features:
```bash
python manage.py test accounts
```
Add `-v 2` to see each test name. Django creates a temporary test database, runs everything, and deletes it afterwards, so the database user needs permission to create databases. Tests that use dates freeze "today" to Monday 16 Nov 2026, so they pass on any day.

Test files: `accounts/tests/`, `pickups/tests/` (`test_schedule.py`, `test_reports.py`, `test_review.py`, `test_dashboards.py`, `test_hardening.py`).

## Hardening (Project Development 3)
- Custom 404, 403, 500, 400 and CSRF-failure pages (`templates/`); `DEBUG` comes from `.env` and defaults to off.
- Every core view checks login and role inside the view; records are looked up with `get_object_or_404` filtered by owner or barangay, so changing an ID in the URL cannot open someone else's record.
- Updates and deletes only happen on POST with a CSRF token; deleting a schedule shows a confirmation page first.
- Multi-step saves use `transaction.atomic()`; report submission and status changes lock the row to prevent double submits and clashing updates.
- Lists are paginated (10 per page) and use `select_related`.
- Profile photos: JPG, PNG or WebP up to 2 MB, stored in `media/`. For a real deployment use persistent storage (for example Supabase Storage); local disk is wiped on many hosts.
- `.env` settings: `SECRET_KEY`, `DEBUG`, `DATABASE_URL`, `ALLOWED_HOSTS`, `USE_HTTPS`, `CSRF_TRUSTED_ORIGINS`.

## Git workflow
`main` (stable) ← `develop` (integration) ← `feature/*`. See `docs/PD2_GUIDE.md`.

## Deployment
**Live site:** https://basuraoras-earl.onrender.com
(Free hosting sleeps when unused; the first load can take up to a minute.)

### Test accounts (test passwords only)
| Role | Username | Password |
|---|---|---|
| Admin (/admin/) | Admin | admin123 |
| Barangay Staff | staff_test | tester123 |
| Resident | resident_test | tester123 |

### Deployment steps I followed
1. Added gunicorn and WhiteNoise to requirements.txt and configured production settings (DEBUG from environment, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, WhiteNoise, HTTPS proxy header).
2. Added build.sh (pip install, collectstatic, migrate).
3. Created a Supabase PostgreSQL database and used its session-pooler URL as DATABASE_URL.
4. Created a Render Web Service from the main branch: build command `bash build.sh`, start command `gunicorn config.wsgi:application`, free instance.
5. Set environment variables on Render: PYTHON_VERSION, SECRET_KEY, DEBUG=False, DATABASE_URL, USE_HTTPS=True, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS.
6. Created test accounts and sample data, then tested in a private window.

### Known limitation
Uploaded profile photos are stored on the server's disk, which free hosting wipes on redeploy.