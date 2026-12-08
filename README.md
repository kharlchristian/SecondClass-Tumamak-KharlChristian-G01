# SecondClass

SecondClass is a Django-rendered campus marketplace for students buying and selling used textbooks organized by course. It includes student and administrator accounts, role-specific dashboards, course-linked listing management, wishlists and status alerts, private buyer-seller messaging, course-based activity reports, and administrator course/listing management.

## Requirements

- Python 3.12 or newer
- PostgreSQL 14 or newer

SQLite is not used for production application data. Django's normal database is PostgreSQL; the test-only settings can use an in-memory SQLite database for automated tests or a local SQLite file for a preview without PostgreSQL.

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

   Put the generated value in `DJANGO_SECRET_KEY` in `.env`. For Supabase, use its connection host, database name, user, password, and port, and set `POSTGRES_SSLMODE=require`. Never commit `.env`; it is ignored by Git.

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

- Students can create, browse, filter by course/edition/condition/price, update, and delete textbook listings.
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
- Removing a saved textbook requires confirmation and removes its related alert in the same database transaction.
- A student's saved listings remain visible in their wishlist if their status changes. When a seller changes a saved textbook's status or an administrator removes it, an in-app alert records the latest status.
- Students can view and mark their own alerts as read. Repeated changes to the same listing update its existing alert rather than creating duplicate alerts.
- Wishlist entries and alerts are stored in PostgreSQL and are removed with their associated listing or account.
- Apply migrations with `python manage.py migrate` to create the wishlist and alert tables.

## In-app messaging

- Students can start a private conversation with the seller from an available textbook listing. Every interested buyer gets a separate thread for that listing.
- The Messages inbox shows each conversation's listing and participant account. Sellers can open each buyer's thread separately; buyers can only access their own conversations.
- Both participants can reply and explicitly mark incoming messages as read; opening a thread does not change read state.
- Message text cannot be blank or whitespace-only. Listings with messages cannot be permanently deleted, preserving their conversation history.
- Existing messages are assigned to their matching buyer-specific conversation when migrations are applied with `python manage.py migrate`.

## Seller dashboard and activity summary

- Students can view counts of their available, reserved, and sold listings from the seller dashboard.
- Students and administrators can view listing activity grouped by course; administrators see all listings and students see only their own.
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

The test-only settings enable local static-file serving for the SQLite preview.

## Production static files

Production settings keep `DEBUG=False` by default and use WhiteNoise for collected static assets. Include `python manage.py collectstatic --no-input` in the deployment build command (for example, on Render) after installing requirements. Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and the `POSTGRES_*` environment variables in the hosting provider; for Supabase set `POSTGRES_SSLMODE=require`. Do not use `config.test_settings` or commit `.env` in production.

## Deployment

- **Deployment link:** [SecondClass on Render](https://secondclass-tumamak-kharlchristian-g01.onrender.com)
- **GitHub repository:** [SecondClass](https://github.com/kharlchristian/SecondClass-Tumamak-KharlChristian-G01)

### Demo accounts

The buyer and seller accounts are student accounts used to demonstrate the buyer and seller workflows. These are public demo credentials; do not reuse these passwords for personal accounts.

Sign in using the listed email address and test password; the application authenticates with email rather than username.

| Demo role | Username | Login email | Name | Test password |
|---|---|---|---|---|
| Buyer (student) | `student1demo` | `juan.delacruz@uni.edu` | Juan De la Cruz | `123student1test` |
| Seller (student) | `student2demo` | `kerwin.noja@uni.edu` | Kerwin Noja | `123student2test` |
| Administrator | `admindemo` | `kharlchristian.tumamak@uni.edu` | Kharl Christian Tumamak | `123admintest` |

### Deployment steps followed

1. Kept the application code in the GitHub repository and deployed the `main` branch.
2. Used Supabase PostgreSQL as the hosted production database. Configured the database connection in Render using environment variables rather than committing credentials or a `.env` file.
3. Created a Render web service connected to the repository. Set the production environment variables: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, and the `POSTGRES_*` database settings. Set `POSTGRES_SSLMODE=require` for Supabase.
4. Set the Render build command to `pip install -r requirements.txt && python manage.py collectstatic --no-input`.
5. Applied database migrations with `python manage.py migrate` and set the Render start command to `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`, not Django's development server.
6. Opened the public HTTPS deployment and verified the student and administrator workflows.

In another PowerShell window using the same `.venv`, run account tests without setting `DJANGO_TEST_DATABASE` to keep their database in memory:

```powershell
python manage.py test accounts --settings=config.test_settings
```
