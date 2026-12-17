import os
from datetime import timedelta


class Config:
    """Base configuration."""
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-key-change-in-production")
    SQLALCHEMY_DATABASE_URI = (
        f"postgresql://{os.getenv('DB_USER', 'gowesan')}:"
        f"{os.getenv('DB_PASSWORD', 'gowesan_password')}@"
        f"{os.getenv('DB_HOST', 'postgres')}:"
        f"{os.getenv('DB_PORT', '5432')}/"
        f"{os.getenv('DB_NAME', 'gowesan')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_size": 10,
        "pool_recycle": 300,
        "pool_pre_ping": True,
        "max_overflow": 20,
    }

    # Redis
    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/1")
    CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/2")

    # Session
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_TYPE = "redis"
    SESSION_REDIS = None  # will be set in app factory

    # R2
    R2_ACCESS_KEY = os.getenv("R2_ACCESS_KEY", "")
    R2_SECRET_KEY = os.getenv("R2_SECRET_KEY", "")
    R2_ENDPOINT = os.getenv("R2_ENDPOINT", "")
    R2_BUCKET = os.getenv("R2_BUCKET", "gowesamedia")
    R2_PUBLIC_URL = os.getenv("R2_PUBLIC_URL", "https://media.gowesan.com")

    # App
    APP_URL = os.getenv("APP_URL", "https://gowesan.com")
    APP_NAME = os.getenv("APP_NAME", "Gowesan")

    # Marketplace
    MARKETPLACE_FEE_PER_LISTING = int(os.getenv("MARKETPLACE_FEE_PER_LISTING", "5000"))

    # Upload limits
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
    ALLOWED_GPX_EXTENSIONS = {"gpx", "xml"}

    # Pagination
    ITEMS_PER_PAGE = 20

    # Telegram
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

    # FCM
    FCM_SERVER_KEY = os.getenv("FCM_SERVER_KEY", "")

    # Google OAuth
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "https://gowesan.com/auth/google/callback")

    # Email / SMTP (for password reset etc.)
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "noreply@gowesan.com")

    # Rate limiting
    RATELIMIT_STORAGE_URL = os.getenv("REDIS_URL", "redis://redis:6379/3")
    RATELIMIT_DEFAULT = "200 per day;50 per hour"

    # Internal IPs to exclude from traffic analytics (comma-separated)
    INTERNAL_IPS = os.getenv("INTERNAL_IPS", "").split(",") if os.getenv("INTERNAL_IPS") else []


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = False


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_ECHO = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    RATELIMIT_DEFAULT = "500 per day;100 per hour"


config_map = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
