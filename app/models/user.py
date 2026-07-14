"""User model — authentication, profile, and roles."""
import random
import string
import uuid
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

from app.extensions import db, login_manager


def generate_referral_code(length=8):
    """Generate a unique readable referral code."""
    chars = string.ascii_uppercase + string.digits
    while True:
        code = ''.join(random.choices(chars, k=length))
        if not User.query.filter_by(referral_code=code).first():
            return code


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(100), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)
    google_id = db.Column(db.String(100), unique=True, nullable=True)
    bio = db.Column(db.Text, nullable=True)
    avatar_url = db.Column(db.String(500), nullable=True)
    phone = db.Column(db.String(20), unique=True, nullable=True)
    phone_verified = db.Column(db.Boolean, default=False)
    emergency_contact = db.Column(db.String(20), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    bike_type = db.Column(db.String(200), nullable=True)  # comma-separated: Road,MTB,Touring

    # Referral
    referral_code = db.Column(db.String(20), unique=True, nullable=True, index=True)
    referred_by = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=True)

    # Roles
    is_contributor = db.Column(db.Boolean, default=False)
    is_admin = db.Column(db.Boolean, default=False)
    is_banned = db.Column(db.Boolean, default=False)
    credits = db.Column(db.Integer, default=0)
    credits_expiry = db.Column(db.DateTime, nullable=True)
    auto_approve_articles = db.Column(db.Boolean, default=False)
    auto_approve_places = db.Column(db.Boolean, default=False)
    auto_approve_listings = db.Column(db.Boolean, default=False)
    auto_approve_events = db.Column(db.Boolean, default=False)

    # Notification preferences
    notify_event_national = db.Column(db.Boolean, default=True)
    notify_event_local = db.Column(db.Boolean, default=True)
    notify_product_national = db.Column(db.Boolean, default=True)
    notify_product_local = db.Column(db.Boolean, default=True)
    notify_keywords = db.Column(db.String(300), nullable=True)

    # FCM
    fcm_token = db.Column(db.String(500), nullable=True)

    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    last_login = db.Column(db.DateTime, nullable=True)

    # ── Relationships ──
    listings = db.relationship("Listing", back_populates="owner", lazy="dynamic")
    events_created = db.relationship("Event", back_populates="creator", lazy="dynamic")
    places = db.relationship("Place", back_populates="author", lazy="dynamic")
    articles = db.relationship("Article", back_populates="author", lazy="dynamic")
    communities_owned = db.relationship("Community", back_populates="creator", lazy="dynamic")
    community_memberships = db.relationship("CommunityMember", back_populates="user", lazy="dynamic")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def get_id(self):
        return self.id

    def can_create_listing(self):
        """Only WhatsApp-verified users can create marketplace listings."""
        return self.phone_verified

    @property
    def bike_types(self):
        """Parse comma-separated bike_type into list."""
        if not self.bike_type:
            return []
        return [t.strip() for t in self.bike_type.split(",") if t.strip()]

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "bio": self.bio,
            "avatar_url": self.avatar_url,
            "phone": self.phone if self.phone_verified else None,
            "phone_verified": self.phone_verified,
            "city": self.city,
            "bike_type": self.bike_type,
            "bike_types": self.bike_types,
            "is_contributor": self.is_contributor,
            "is_admin": self.is_admin,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(str(user_id))
