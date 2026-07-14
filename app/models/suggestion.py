"""Community suggestions / feedback."""
import uuid
from datetime import datetime, timezone
from app.extensions import db


class Suggestion(db.Model):
    __tablename__ = "suggestions"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=True, index=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    photo = db.Column(db.String(500), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    wa_number = db.Column(db.String(30), nullable=True)
    status = db.Column(db.String(20), default="baru", index=True)  # baru / dibaca / ditindaklanjuti
    is_reviewed = db.Column(db.Boolean, default=False)  # checkbox admin
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", backref="suggestions")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "description": self.description,
            "photo": self.photo,
            "city": self.city,
            "wa_number": self.wa_number,
            "status": self.status,
            "is_reviewed": self.is_reviewed,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
