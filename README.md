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
| Alerts | Alerts page, stored notifications (read or unread, preferences) and optional SMS through Sparrow SMS. |
| Reports | Stock valuation, inventory turnover, supplier performance, CSV and PDF export. |

## How the AI works

- **Python does the arithmetic.** Forecasts use linear regression on weekly sales. Safety stock is `z x daily standard deviation x sqrt(lead time)`. Reorder point is `average daily demand x lead time + safety stock`. Supplier scores are weighted: price 30, on-time 25, quantity 15, quality 15, delivery time 15.
- **Gemini only writes words.** The assistant and the monthly report receive a JSON of verified figures and are told not to invent numbers.
- **Nothing is changed by AI.** Orders are created only when the owner clicks approve. Approved suggestions are saved with their reasons (Suggestion history).
- **Safe fallbacks.** Without a key, on an error, or after the daily limit (`AI_DAILY_LIMIT`, default 50 per shop), built-in rule-based answers and report text are used.
- With less than 14 days of sales, no forecast is shown. Demand is estimated from past sales only.

## Setup (Python 3.10 or newer)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env              # macOS or Linux: cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` and use **Sign up** to create a shop. Demo data (simulated sales for testing the AI features): `python manage.py seed_demo --username demo2`, which prints a password.

### Settings in `.env`

Never commit this file or share its contents.

| Name | Purpose |
| --- | --- |
| `SECRET_KEY` | Required. Create one with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG` | `True` for development |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Use PostgreSQL. Leave `DB_NAME` empty for SQLite. |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_DAILY_LIMIT` | Optional AI features |
| `SPARROW_TOKEN`, `SPARROW_FROM` | Optional SMS notices |

## Daily notifications

`python manage.py check_alerts` creates new notifications (and SMS if enabled). It can run many times a day without creating duplicates. On Windows, schedule it with Task Scheduler:

```powershell
schtasks /create /sc daily /st 07:00 /tn "SmartStock alerts" /tr "C:\path\to\shop-inventory\run_check_alerts.bat"
```

where the `.bat` file changes to the project folder and runs `.venv\Scripts\python.exe manage.py check_alerts`.

## Tests

```powershell
python manage.py test
```

Tests cover stock and sales rules, concurrent sales (on PostgreSQL), roles and data isolation, forecasting maths, deliveries, notifications, reports, photos, SMS and AI calls (with simulated responses).

## Known limitations

- **Celery and Redis are not used.** Celery needs Redis. The daily scheduled command (`check_alerts`) does the same job without it.
- **Email notifications are not included.**
- **SMS** is built for Sparrow SMS but has not been verified against the live service, because it needs an account and token.
- Gemini is the only AI provider. The text of AI-written Nepali reports has not been reviewed by a native speaker.
- Net profit is not calculated, because expenses are not recorded. Reports show gross profit.
- Not included: multiple branches, product variants, barcode scanning, Bikram Sambat dates, a Nepali interface, password recovery, partial returns of single sale lines.
- Product photos are stored in the `media` folder. Back it up with the database. Serving them in production needs web server setup (the project runs on Django's development server).
- Passwords: users are created by sign-up or by the owner. There is no email-based reset.

## Background jobs (Celery + Redis)
1. Start Redis: `docker compose up -d redis`
2. Worker (new terminal): `celery -A config worker -l info --pool=solo`
3. Scheduler (new terminal): `celery -A config beat -l info`

`--pool=solo` is needed on Windows. This replaces `run_check_alerts.bat`, so remove it from Task Scheduler.
Test one job by hand: `python manage.py shell -c "from inventory.tasks import check_all_alerts; check_all_alerts.delay()"`