# SecondClass

SecondClass is a Django-rendered campus marketplace for students buying and selling used textbooks organized by course. It includes account registration, authentication, role-specific dashboards, profile editing, and a textbook listing vertical slice for creating, browsing, updating, deleting, and moderating listings.

## Requirements

- Python 3.12 or newer
- PostgreSQL 14 or newer

SQLite is not used by the application. Django's default database is PostgreSQL; the separate in-memory SQLite configuration is only for running the automated tests without a PostgreSQL service.

## Local setup

1. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Create a PostgreSQL database and user, then copy `.env.example` to `.env`. Set the database values and generate a private Django key:

   ```powershell
   Copy-Item .env.example .env
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

   Put the generated value in `DJANGO_SECRET_KEY` in `.env`. Never commit `.env`; it is ignored by Git.

4. Apply migrations and create an administrator:

   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   ```

   A superuser is assigned the `ADMIN` role. New registrations receive the `STUDENT` role.

5. Start the development server:

   ```powershell
   python manage.py runserver
   ```

   Visit `http://127.0.0.1:8000/`. Administrators can use the custom panel at `/admin/`.

## Account feature

- Registration validates required fields, email format, case-insensitive username/email uniqueness, and matching passwords. Django password validators run before the password is hashed.
- Login uses email and password; logout is a CSRF-protected POST that ends the session.
- Students and administrators are redirected to separate dashboards. Direct access to the other role's dashboard is denied.
- Signed-in users can view and update only their own name, email, and contact number at `/profile/`.

## Textbook listings

- Students can create, browse, filter by course/subject/edition/condition/price, update, and delete textbook listings.
- Each listing is linked to its student seller and a course. Prices must be positive; title, edition, and condition are required.
- Listing prices are entered and displayed in Philippine pesos (PHP).
- Sellers can change status between available, reserved, and sold. Sold or removed listings cannot be returned to an active status, and each seller may have at most 20 active listings.
- Administrators can remove listings and maintain course references in the custom admin panel.
- The initial migration seeds these placeholder course options, which administrators can update in the custom admin panel:
  - `CSIT321` — Applications Development and Emerging Technologies
  - `CSIT340` — Industry Elective 1
  - `IT365` — Data Analytics 1
  - `CSIT212` — Quantitative Methods
  - `CSIT284` — Platform-based Development 3 (Mobile)
  - `CSIT227` — Object-oriented Programming1
  - `CSIT228` — Object-oriented Programming 2
  - `CSIT111` — Introduction to Computing

Apply the new marketplace migrations with `python manage.py migrate` as part of the local setup.

## Wishlists and listing alerts

- Students can save available textbooks from the marketplace to a personal wishlist and remove saved items at any time. A student cannot save their own listing, and wishlist entries are private to their owner.
- A student's saved listings remain visible in their wishlist if their status changes. When a seller changes a saved textbook's status or an administrator removes it, an in-app alert records the latest status.
- Students can view and mark their own alerts as read. Repeated changes to the same listing update its existing alert rather than creating duplicate alerts.
- Wishlist entries and alerts are stored in PostgreSQL and are removed with their associated listing or account.
- Apply migrations with `python manage.py migrate` to create the wishlist and alert tables.

## In-app messaging

- Students can start a private conversation with the seller from an available textbook listing. Every interested buyer gets a separate thread for that listing.
- The Messages inbox shows each conversation's listing and participant account. Sellers can open each buyer's thread separately; buyers can only access their own conversations.
- Both participants can reply. Opening a thread marks incoming messages as read.
- Message text cannot be blank or whitespace-only. Listings with messages cannot be permanently deleted, preserving their conversation history.
- Existing messages are assigned to their matching buyer-specific conversation when migrations are applied with `python manage.py migrate`.

## Seller dashboard and activity summary

- Students can view counts of their available, reserved, and sold listings from the seller dashboard.
- Sellers can view their listing activity grouped by course or subject. Administrators can view the same report across all listings.
- Reports aggregate each listing's current status, including removed listings; summaries are derived from existing PostgreSQL listing data and require no additional migration.

## Tests

Run the account and marketplace test suite:

```powershell
python manage.py test
```

When `DJANGO_SETTINGS_MODULE` is not explicitly set, `manage.py test` selects the test-only settings and uses an in-memory SQLite database. Normal application commands use PostgreSQL through `config.settings`.

If PostgreSQL is not available for a local preview, you can use a temporary SQLite database with the test-only settings. This is only for previewing and is not the application's PostgreSQL setup:

```powershell
$env:DJANGO_TEST_DATABASE = (Join-Path (Get-Location) "db.sqlite3")
python manage.py migrate --settings=config.test_settings
python manage.py runserver --settings=config.test_settings
```

The test-only settings enable Django's development static-file serving so the preview includes the project's CSS. Do not use these settings in production.

In another PowerShell window using the same `.venv`, run account tests without setting `DJANGO_TEST_DATABASE` to keep their database in memory:

```powershell
python manage.py test accounts --settings=config.test_settings
```
