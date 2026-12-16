# SmartStock

AI-Powered Inventory & Supplier Management System for small shops in Nepal.

## Setup (Python 3.10 or newer)
1. `python -m venv .venv`
2. Activate it: `source .venv/bin/activate` (Windows PowerShell: `.venv\Scripts\Activate.ps1`)
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set `SECRET_KEY`.
5. `python manage.py migrate`
6. `python manage.py createsuperuser`
7. `python manage.py runserver`

Add a Business (owner = your user) at /admin/, then open /.
