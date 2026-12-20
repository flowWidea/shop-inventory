# SmartStock

**Smarter Inventory. Better Decisions.**

An inventory and supplier management system for small shops in Nepal: grocery stores, pharmacies and hardware shops.

Supports **SDG 8, Decent Work and Economic Growth**, by helping small retailers lose less stock to stockouts and expiry, choose suppliers on evidence, and see their profit clearly.

## Features

| Area | What it does |
| --- | --- |
| Accounts and roles | Sign-up creates a shop. Owner (Admin), Manager and Staff roles. Each shop only sees its own data. Audit log of changes. |
| Inventory | Products with SKU, category, photo, prices and margin. Batches with batch number and expiry. Stock changes are always recorded in a movement ledger. CSV import. |
| Sales | Several products per sale, discount, VAT from Settings, cash or digital payment, numbered receipts (print or PDF), cancel with stock returned. First-expired, first-out selling. Overselling is blocked. |
| Suppliers and orders | Supplier profile (PAN/VAT, terms), prices and delivery times. Purchase orders with PDF. Partial deliveries with damaged goods. Supplier scores for price, on-time delivery, quantity and quality. |
| Forecasting | 7, 30 and 4-week demand forecasts with a back-test and accuracy. Safety stock, reorder point, stockout risk, overstock. What-if simulation. |
| AI | Order suggestions the owner approves, with saved reasons. Assistant and monthly report (English or Nepali) written by Gemini from verified figures. |
| Alerts | Alerts page, stored notifications (read or unread, preferences) and optional email alerts to a real inbox. |
| Reports | Stock valuation, inventory turnover, supplier performance, CSV and PDF export. |

## How the AI works

1. **Python does the arithmetic.** Forecasts use linear regression on weekly sales. Safety stock is `z x daily standard deviation x sqrt(lead time)`. Reorder point is `average daily demand x lead time + safety stock`. Supplier scores are weighted: price 30, on-time 25, quantity 15, quality 15, delivery time 15.
2. **Gemini only writes words.** The assistant and the monthly report receive a JSON of verified figures and are told not to invent numbers.
3. **Nothing is changed by AI.** Orders are created only when the owner clicks approve. Approved suggestions are saved with their reasons (Suggestion history).
4. **Safe fallbacks.** Without a key, on an error, or after the daily limit (`AI_DAILY_LIMIT`, default 50 per shop), built-in rule-based answers and report text are used.
5. With less than 14 days of sales, no forecast is shown. Demand is estimated from past sales only.

## Setup (Python 3.10 or newer)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1 # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env # macOS or Linux: cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` and use **Sign up** to create a shop.

Demo data (simulated sales for testing the AI features): `python manage.py seed_demo --username demo2`, which prints a password.

### Settings in `.env`

Never commit this file or share its contents.

| Name | Purpose |
| --- | --- |
| `SECRET_KEY` | Required. Create one with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG` | `True` for development |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Use PostgreSQL. Leave `DB_NAME` empty for SQLite. |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_DAILY_LIMIT` | Optional AI features |
| `EMAIL_HOST_USER` | Email account used to send notifications |
| `EMAIL_HOST_PASSWORD` | Email app password or SMTP credential |
| `EMAIL_HOST` | Optional SMTP server address, such as `smtp.gmail.com` |
| `EMAIL_PORT` | Optional SMTP port, usually `587` for Gmail with TLS |
| `EMAIL_USE_TLS` | Optional. Enable TLS for SMTP connections |
| `EMAIL_USE_SSL` | Optional. Enable SSL for SMTP connections |
| `DEFAULT_FROM_EMAIL` | Optional sender email address |
| `EMAIL_BACKEND` | Optional Django email backend |

## Email alerts

SmartStock supports optional email notifications for inventory alerts.

For Gmail, follow these steps:

1. Sign in to the Google account that will send notifications.
2. Enable 2-Step Verification.
3. Open the Google Account App Passwords page.
4. Generate an app password for SmartStock, if the account supports app passwords.
5. Copy the generated app password.
6. Open the SmartStock `.env` file.
7. Configure the email settings.

Example:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False

EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-gmail-app-password
DEFAULT_FROM_EMAIL=your-email@gmail.com
```

Replace the example email and password with your actual credentials.

Do not use your normal Gmail account password as the SMTP password.

Never commit email credentials to GitHub.

After configuring email:

1. Restart the Django server.
2. Open SmartStock Settings.
3. Enable **Also email new notices**.
4. Enter an alert email address, or leave it empty to use the shop owner's account email.
5. Save the settings.
6. Run:

```powershell
python manage.py check_alerts
```

The command generates notifications and attempts to email eligible new notices.

Email sending requires a working SMTP connection and valid credentials.

## Daily notifications

`python manage.py check_alerts` creates new notifications (and email alerts if enabled). It can run many times a day without creating duplicate notices.

On Windows, schedule it with Task Scheduler:

```powershell
schtasks /create /sc daily /st 07:00 /tn "SmartStock alerts" /tr "C:\path\to\shop-inventory\run_check_alerts.bat"
```

where the `.bat` file changes to the project folder and runs `.venv\Scripts\python.exe manage.py check_alerts`.

## Tests

```powershell
python manage.py test
```

Tests cover stock and sales rules, concurrent sales (on PostgreSQL), roles and data isolation, forecasting maths, deliveries, notifications, reports, photos, email and AI calls (with simulated responses).

## Known limitations

1. **Email alerts** have been tested against a local server but have not yet been verified with a live email provider.
2. Gemini is the only AI provider. The text of AI-written Nepali reports has not been reviewed by a native speaker.
3. Net profit is not calculated, because expenses are not recorded. Reports show gross profit.
4. Not included: multiple branches, product variants, barcode scanning, Bikram Sambat dates, a Nepali interface, password recovery, partial returns of single sale lines.
5. Product photos are stored in the `media` folder. Back it up with the database. Serving them in production needs web server setup (the project runs on Django's development server).
6. Passwords: users are created by sign-up or by the owner. There is no email-based reset.

## Background jobs (Celery + Redis)

1. Start Redis: `docker compose up -d redis`
2. Worker (new terminal): `celery -A config worker -l info --pool=solo`
3. Scheduler (new terminal): `celery -A config beat -l info`

`--pool=solo` is needed on Windows. This replaces `run_check_alerts.bat`, so remove it from Task Scheduler.

Test one job by hand:

```powershell
python manage.py shell -c "from inventory.tasks import check_all_alerts; check_all_alerts.delay()"
```