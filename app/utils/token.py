"""Token generation / verification for password reset."""
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from flask import current_app


def _get_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(
        current_app.config["SECRET_KEY"],
        salt="password-reset-salt",
    )


def generate_reset_token(user_id: int) -> str:
    """Generate a time-limited password-reset token for a user."""
    s = _get_serializer()
    return s.dumps(str(user_id))


def verify_reset_token(token: str, max_age: int = 3600) -> int | None:
    """
    Verify a password-reset token.
    Returns the user_id (int) if valid, or None if expired/invalid.
    max_age is in seconds (default 1 hour).
    """
    s = _get_serializer()
    try:
        user_id_str = s.loads(token, max_age=max_age)
        return int(user_id_str)
    except (SignatureExpired, BadSignature, ValueError):
        return None
