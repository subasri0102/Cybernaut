# SkillSwap
Peer-to-peer skill exchange and time credit management platform.

## Local setup (Windows PowerShell)
Install Python 3.11 or 3.12, then open this folder in VS Code and run:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate --run-syncdb
python manage.py seed_demo
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/ . Demo accounts: demo_arya, demo_kavin, demo_meera, demo_rahul; password SkillSwapDemo2026! (local demonstration only). Admin: use the superuser you created. Sign in to see the Admin link. Verify new accounts to issue starter credits. Add skills through Admin, then users can add skills and future availability in Profile.

## Demo workflow
1. Sign in as demo_arya. Discover a different mentor and request a future session within their availability.
2. Sign out and sign in as that mentor. Accept the request in Sessions. Check Wallet as the learner: credits are reserved.
3. Cancel to release credits, or after the session end both users confirm completion. The mentor earns credits. The learner can submit feedback.
4. View Analytics for session status counts and most requested skills. Admin sees platform-wide analytics and audit logs. Students see their own session statistics.
5. Admin can resolve disputes through Sessions. Notifications poll every 5 seconds.

## Architecture
Django templates, responsive custom CSS, JavaScript and Fetch API; Django ORM and auth; SQLite for local demonstration. PostgreSQL supported via DATABASE_URL for transactional row locks. Weighted mentor scoring is rule-based. One hour costs one credit; verified accounts receive three starter credits. Sessions can be 1–3 hours. The demo data includes historical sessions for analytics, not a reconstructed historical credit ledger.

## Tests
```powershell
python manage.py test exchange
```
Tests cover core flows, permissions, credits and conflicts. For concurrency validation run integration tests against PostgreSQL with separate connections; SQLite does not provide PostgreSQL row locking.

## PostgreSQL
Set DATABASE_URL to your PostgreSQL connection URL before running migrations. The configuration requires SSL for PostgreSQL. For a local PostgreSQL instance adjust sslmode if necessary. This starter uses syncdb for exchange models (MIGRATION_MODULES={'exchange': None}); before production remove that setting, generate and review migrations with `python manage.py makemigrations exchange`, and migrate a fresh database or plan a controlled migration of existing data.

## Deployment notes
This is a development starter, not a production security certification. Set a strong DJANGO_SECRET_KEY, DJANGO_DEBUG=0 and ALLOWED_HOSTS, configure HTTPS, CSRF_TRUSTED_ORIGINS and secure cookies, static file serving and a production WSGI server. Do not run seed_demo on a public deployment. Add email delivery and password-reset flow, rate limiting, monitoring and backups before public launch. Review the code and test on PostgreSQL before submitting as production-ready. Local execution of Django was not available in the generation environment; run the included tests after installation.
