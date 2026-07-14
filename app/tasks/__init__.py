"""Celery app for background tasks."""
from celery import Celery


celery_app = Celery(
    "gowesan",
    broker=None,  # set in config
    backend=None,
)

def init_celery(app):
    """Initialize Celery with Flask app context."""
    celery_app.conf.update(
        broker_url=app.config["CELERY_BROKER_URL"],
        result_backend=app.config["CELERY_RESULT_BACKEND"],
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="Asia/Jakarta",
        enable_utc=True,
        task_always_eager=app.config.get("TESTING", False),
    )

    class ContextTask(celery_app.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery_app.Task = ContextTask
    return celery_app
