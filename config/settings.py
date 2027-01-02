from celery.schedules import crontab
from pathlib import Path

from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config("SECRET_KEY")
DEBUG = config("DEBUG", default=False, cast=bool)
GEMINI_API_KEY = config("GEMINI_API_KEY", default="")
GEMINI_MODEL = config("GEMINI_MODEL", default="gemini-3.5-flash-lite")
AI_DAILY_LIMIT = config("AI_DAILY_LIMIT", default=50, cast=int)
AI_PROVIDER = config("AI_PROVIDER", default="gemini")

# Email alerts go out through any SMTP account (Gmail, Outlook, SendGrid, your host...).
# Set the EMAIL_* values in .env. For Gmail, EMAIL_HOST_PASSWORD must be an App Password.
EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_SSL = config("EMAIL_USE_SSL", default=False, cast=bool)  # for port 465
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=not EMAIL_USE_SSL, cast=bool)  # for port 587
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
EMAIL_TIMEOUT = 15
# Set REQUIRE_EMAIL_VERIFICATION=True in .env to make new users confirm their email
# address before they can log in. Email sending must be set up first.
REQUIRE_EMAIL_VERIFICATION = config("REQUIRE_EMAIL_VERIFICATION", default=False, cast=bool)
EMAIL_VERIFICATION_MAX_AGE = 60 * 60 * 24 * 3  # a verification link works for 3 days
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="") or (
    f"SmartStock <{EMAIL_HOST_USER}>" if EMAIL_HOST_USER else "SmartStock <noreply@localhost>"
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "inventory",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "inventory.roles.RoleMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "inventory.context_processors.contact",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if config("DB_NAME", default=""):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER"),
            "PASSWORD": config("DB_PASSWORD"),
            "HOST": config("DB_HOST", default="localhost"),
            "PORT": config("DB_PORT", default="5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kathmandu"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "product_list"
LOGOUT_REDIRECT_URL = "login"

# Contact details shown in the footer of the login page. Edit these.
CONTACT = {
    "address": "Your address, City, Nepal",
    "address_ne": "तपाईंको ठेगाना, शहर, नेपाल",  # shown when Nepali is selected; leave "" to reuse the address above
    "phone": "+977-98XXXXXXXX",
    "email": "support@yourdomain.com",
    "whatsapp": "+977-98XXXXXXXX",
}


# Celery + Redis: background jobs. Start Redis, then run a worker and beat (see README).
CELERY_BROKER_URL = config("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TIME_LIMIT = 300
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BEAT_SCHEDULE = {
    "check-alerts-every-morning": {
        "task": "inventory.tasks.check_all_alerts",
        "schedule": crontab(hour=8, minute=0),
    },
    "retry-email-through-the-day": {  # failed emails are retried; this is safe to repeat
        "task": "inventory.tasks.check_all_alerts",
        "schedule": crontab(hour="12,16,20", minute=0),
    },
        "daily-stock-summary": {  # sent once a day; later runs only retry a failed send
        "task": "inventory.tasks.send_daily_summaries",
        "schedule": crontab(hour="8,12,16,20", minute=15),
    },
    "weekly-valuation-report": {  # Mondays; later runs only retry a failed send
        "task": "inventory.tasks.send_weekly_valuations",
        "schedule": crontab(day_of_week=1, hour="8,12,16,20", minute=30),
    },
}