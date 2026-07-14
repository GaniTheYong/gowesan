"""Site-wide key-value settings."""
from app.extensions import db


class SiteSetting(db.Model):
    __tablename__ = "site_settings"

    key = db.Column(db.String(100), primary_key=True)
    value = db.Column(db.String(500), nullable=False)

    @staticmethod
    def get(key, default=None):
        """Get a setting value by key."""
        s = SiteSetting.query.get(key)
        return s.value if s else default

    @staticmethod
    def set(key, value, commit=True):
        """Set (upsert) a setting value."""
        s = SiteSetting.query.get(key)
        if s:
            s.value = str(value)
        else:
            s = SiteSetting(key=key, value=str(value))
            db.session.add(s)
        if commit:
            db.session.commit()
        return s

    @staticmethod
    def get_int(key, default=0):
        """Get integer setting."""
        try:
            return int(SiteSetting.get(key, str(default)))
        except (ValueError, TypeError):
            return default
