"""Place & POI model — Tempat Bagus + Points of Interest."""
import uuid
from datetime import datetime, timezone
from app.extensions import db


class Place(db.Model):
    __tablename__ = "places"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.Text, nullable=False, default="Cafe & Resto",
                         index=True)
    lat = db.Column(db.Numeric(10, 7), nullable=True)
    lng = db.Column(db.Numeric(10, 7), nullable=True)
    google_maps_url = db.Column(db.String(500), nullable=True)
    province = db.Column(db.String(100), nullable=True)  # auto-deteksi dari GMaps
    city = db.Column(db.String(100), nullable=True)       # auto-deteksi dari GMaps
    address = db.Column(db.String(300), nullable=True)
    status = db.Column(db.String(20), default="draft")  # draft / published
    approval_status = db.Column(db.String(20), default="pending")  # pending / approved / rejected
    is_featured = db.Column(db.Boolean, default=False)
    is_poi = db.Column(db.Boolean, default=False)  # true = POI listing, false = Tempat Bagus
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    author = db.relationship("User", back_populates="places")
    photos = db.relationship("PlacePhoto", back_populates="place", cascade="all, delete-orphan",
                              order_by="PlacePhoto.is_primary.desc(), PlacePhoto.sort_order")
    likes = db.relationship("PlaceLike", back_populates="place", cascade="all, delete-orphan")
    reports = db.relationship("PlaceReport", back_populates="place", cascade="all, delete-orphan")
    reviews = db.relationship("PlaceReview", back_populates="place", cascade="all, delete-orphan")
    comments = db.relationship("PlaceComment", back_populates="place", cascade="all, delete-orphan", order_by="PlaceComment.created_at.desc()")

    @property
    def category_list(self):
        """Return categories as a list of strings."""
        if not self.category:
            return []
        return [c.strip() for c in self.category.split(",") if c.strip()]

    @property
    def like_count(self):
        return sum(1 for l in self.likes if l.type == "like")

    @property
    def dislike_count(self):
        return sum(1 for l in self.likes if l.type == "dislike")

    @property
    def user_vote(self):
        """Returns current user's vote ('like'/'dislike'/None) if logged in."""
        from flask_login import current_user
        if not current_user.is_authenticated:
            return None
        like = PlaceLike.query.filter_by(user_id=current_user.id, place_id=self.id).first()
        return like.type if like else None

    @property
    def avg_rating(self):
        if not self.reviews:
            return None
        ratings = [r.rating for r in self.reviews if r.rating]
        return round(sum(ratings) / len(ratings), 1) if ratings else None

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "category_list": self.category_list,
            "lat": float(self.lat) if self.lat else None,
            "lng": float(self.lng) if self.lng else None,
            "google_maps_url": self.google_maps_url,
            "province": self.province,
            "city": self.city,
            "address": self.address,
            "status": self.status,
            "is_featured": self.is_featured,
            "is_poi": self.is_poi,
            "photos": [p.photo_url for p in self.photos],
            "like_count": self.like_count,
            "dislike_count": self.dislike_count,
            "avg_rating": self.avg_rating,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class PlacePhoto(db.Model):
    __tablename__ = "place_photos"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    place_id = db.Column(db.String(36), db.ForeignKey("places.id"), nullable=False)
    photo_url = db.Column(db.String(500), nullable=False)
    sort_order = db.Column(db.Integer, default=0)
    is_primary = db.Column(db.Boolean, default=False)
    place = db.relationship("Place", back_populates="photos")


class PlaceLike(db.Model):
    __tablename__ = "place_likes"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    place_id = db.Column(db.String(36), db.ForeignKey("places.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # like / dislike
    place = db.relationship("Place", back_populates="likes")
    user = db.relationship("User")

    class Config:
        __table_args__ = (db.UniqueConstraint("user_id", "place_id", name="uq_place_like"),)


class PlaceReport(db.Model):
    __tablename__ = "place_reports"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    reporter_name = db.Column(db.String(100), nullable=False)
    contact = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    place_id = db.Column(db.String(36), db.ForeignKey("places.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    resolved = db.Column(db.Boolean, default=False)
    place = db.relationship("Place", back_populates="reports")


class PlaceReview(db.Model):
    __tablename__ = "place_reviews"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    place_id = db.Column(db.String(36), db.ForeignKey("places.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    place = db.relationship("Place", back_populates="reviews")
    user = db.relationship("User")


class PlaceComment(db.Model):
    __tablename__ = "place_comments"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    place_id = db.Column(db.String(36), db.ForeignKey("places.id"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    user = db.relationship("User")
    place = db.relationship("Place", back_populates="comments")

    class Config:
        __table_args__ = (db.UniqueConstraint("user_id", "place_id", name="uq_place_review"),)
