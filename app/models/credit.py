"""Credit models — credit packages and transactions."""
import uuid
from datetime import datetime, timezone
from app.extensions import db


class CreditPackage(db.Model):
    __tablename__ = "credit_packages"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(100), nullable=False)  # e.g., "Paket A"
    days = db.Column(db.Integer, nullable=False)  # jumlah hari/credit
    price = db.Column(db.Numeric(12, 0), nullable=False)  # harga dalam Rupiah
    is_active = db.Column(db.Boolean, default=True)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "days": self.days,
            "price": int(self.price),
            "is_active": self.is_active,
            "sort_order": self.sort_order,
        }


class CreditTransaction(db.Model):
    __tablename__ = "credit_transactions"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False, index=True)
    type = db.Column(db.String(20), nullable=False)  # "purchase" or "deduction"
    amount = db.Column(db.Integer, nullable=False)  # positive number
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=True)
    description = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User")
    listing = db.relationship("Listing")
