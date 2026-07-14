"""Marketplace Listing model."""
import uuid
import random
from datetime import datetime, timezone
from app.extensions import db


class Listing(db.Model):
    __tablename__ = "listings"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Numeric(12, 0), nullable=True)
    category = db.Column(db.String(50), nullable=False, default="Lainnya")
    condition = db.Column(db.String(20), nullable=False, default="Bekas")
    location = db.Column(db.String(100), nullable=True)
    online_store_url = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(30), nullable=False, default="draft",
                       index=True)  # draft / waiting_payment / published / sold / archived / rejected
    is_featured = db.Column(db.Boolean, default=False)
    listing_fee = db.Column(db.Numeric(12, 0), default=0)
    payment_code = db.Column(db.String(10), nullable=True)  # kode unik untuk verifikasi
    payment_confirmed = db.Column(db.Boolean, default=False)
    payment_confirmed_at = db.Column(db.DateTime, nullable=True)
    listing_days = db.Column(db.Integer, nullable=True)
    credits_deducted = db.Column(db.Integer, nullable=True)
    start_date = db.Column(db.DateTime, nullable=True)
    expiry_date = db.Column(db.DateTime, nullable=True)
    published_at = db.Column(db.DateTime, nullable=True)
    sold_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    owner = db.relationship("User", back_populates="listings")
    photos = db.relationship("ListingPhoto", back_populates="listing", cascade="all, delete-orphan",
                             order_by="ListingPhoto.is_primary.desc(), ListingPhoto.sort_order")
    videos = db.relationship("ListingVideo", back_populates="listing", cascade="all, delete-orphan")
    likes = db.relationship("ListingLike", back_populates="listing", cascade="all, delete-orphan")
    reports = db.relationship("ListingReport", back_populates="listing", cascade="all, delete-orphan")
    seller_ratings = db.relationship("SellerRating", back_populates="listing", cascade="all, delete-orphan")
    payment_receipts = db.relationship("PaymentReceipt", back_populates="listing", cascade="all, delete-orphan")

    def generate_payment_code(self):
        """Generate unique 3-digit payment code for invoice verification."""
        self.payment_code = str(random.randint(100, 999))
        return self.payment_code

    @property
    def total_with_code(self):
        fee = int(self.listing_fee) if self.listing_fee else 0
        code = int(self.payment_code) if self.payment_code else 0
        return fee + code

    @property
    def receipt_url(self):
        if self.payment_receipts:
            return self.payment_receipts[-1].receipt_url
        return None

    @property
    def primary_photo(self):
        if self.photos:
            return self.photos[0].photo_url
        return None

    @property
    def like_count(self):
        return sum(1 for l in self.likes if l.type == "like")

    @property
    def dislike_count(self):
        return sum(1 for l in self.likes if l.type == "dislike")

    @property
    def avg_rating(self):
        ratings = [r.rating for r in self.seller_ratings if r.rating]
        return round(sum(ratings) / len(ratings), 1) if ratings else None

    def to_dict(self, include_owner=False):
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "description": self.description,
            "price": int(self.price) if self.price else None,
            "category": self.category,
            "condition": self.condition,
            "location": self.location,
            "online_store_url": self.online_store_url,
            "status": self.status,
            "is_featured": self.is_featured,
            "primary_photo": self.primary_photo,
            "photos": [p.photo_url for p in self.photos],
            "videos": [v.video_url for v in self.videos],
            "like_count": self.like_count,
            "dislike_count": self.dislike_count,
            "avg_rating": self.avg_rating,
            "listing_fee": int(self.listing_fee) if self.listing_fee else 0,
            "payment_code": self.payment_code,
            "payment_confirmed": self.payment_confirmed,
            "total_with_code": self.total_with_code,
            "receipt_url": self.receipt_url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_owner and self.owner:
            data["owner"] = self.owner.to_dict()
            data["owner_name"] = self.owner.display_name
            data["owner_phone"] = self.owner.phone
        return data


class ListingPhoto(db.Model):
    __tablename__ = "listing_photos"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=False, index=True)
    photo_url = db.Column(db.String(500), nullable=False)
    sort_order = db.Column(db.Integer, default=0)
    is_primary = db.Column(db.Boolean, default=False)

    listing = db.relationship("Listing", back_populates="photos")


class ListingVideo(db.Model):
    __tablename__ = "listing_videos"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=False)
    video_url = db.Column(db.String(500), nullable=False)

    listing = db.relationship("Listing", back_populates="videos")


class ListingLike(db.Model):
    __tablename__ = "listing_likes"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # like / dislike

    listing = db.relationship("Listing", back_populates="likes")
    user = db.relationship("User")

    class Config:
        __table_args__ = (
            db.UniqueConstraint("user_id", "listing_id", name="uq_listing_like"),
        )


class ListingReport(db.Model):
    __tablename__ = "listing_reports"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    reporter_name = db.Column(db.String(100), nullable=False)
    contact = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    resolved = db.Column(db.Boolean, default=False)

    listing = db.relationship("Listing", back_populates="reports")


class SellerRating(db.Model):
    __tablename__ = "seller_ratings"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    rater_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    seller_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=True)
    rating = db.Column(db.Integer, nullable=False)  # 1-5
    testimoni = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    listing = db.relationship("Listing", back_populates="seller_ratings")
    rater = db.relationship("User", foreign_keys=[rater_id])
    seller = db.relationship("User", foreign_keys=[seller_id])


class PaymentReceipt(db.Model):
    """Bukti pembayaran yang diupload user."""
    __tablename__ = "payment_receipts"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    listing_id = db.Column(db.String(36), db.ForeignKey("listings.id"), nullable=False)
    receipt_url = db.Column(db.String(500), nullable=False)
    ai_verified = db.Column(db.Boolean, default=False)
    ai_confidence = db.Column(db.Float, nullable=True)
    ai_notes = db.Column(db.Text, nullable=True)
    uploaded_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    listing = db.relationship("Listing", back_populates="payment_receipts")
