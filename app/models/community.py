"""Community model — cycling groups."""
import uuid
import re
from datetime import datetime, timezone
from app.extensions import db

COMMUNITY_DEFAULT_RULES = """Aturan Komunitas:

1. Hormati sesama anggota — tidak ada ucapan kasar atau pelecehan
2. Jaga keselamatan saat gowes bersama — patuhi lalu lintas
3. Tidak ada spam atau promosi tanpa izin admin
4. Foto/video anggota hanya boleh dibagikan dengan izin
5. Laporkan pelanggaran ke admin komunitas
6. Bersenang-senang dan nikmati gowes! 🚴"""


def generate_slug(name):
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    return slug or 'komunitas'


class Community(db.Model):
    __tablename__ = "communities"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    creator_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    city = db.Column(db.String(100), nullable=True)
    logo_url = db.Column(db.String(500), nullable=True)
    bike_types = db.Column(db.JSON, nullable=True, default=list)  # ["Road Bike","MTB",...]
    social_media = db.Column(db.JSON, nullable=True)  # {instagram, whatsapp_group, strava_club}
    schedule = db.Column(db.Text, nullable=True)  # jadwal gowes rutin
    estimated_members = db.Column(db.Integer, nullable=True)
    contact_person_name = db.Column(db.String(100), nullable=True)
    contact_person_phone = db.Column(db.String(20), nullable=True)
    rules = db.Column(db.Text, nullable=True, default=COMMUNITY_DEFAULT_RULES)
    is_public = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    creator = db.relationship("User", back_populates="communities_owned")
    photos = db.relationship("CommunityPhoto", back_populates="community", cascade="all, delete-orphan")
    members = db.relationship("CommunityMember", back_populates="community", cascade="all, delete-orphan", lazy="dynamic")

    @property
    def approved_member_count(self):
        return CommunityMember.query.filter_by(community_id=self.id, status="approved").count()

    @property
    def photo_urls(self):
        return [p.photo_url for p in self.photos]

    def is_member(self, user_id):
        return CommunityMember.query.filter_by(community_id=self.id, user_id=str(user_id), status="approved").first() is not None

    def is_admin_of(self, user_id):
        m = CommunityMember.query.filter_by(community_id=self.id, user_id=str(user_id)).first()
        return m and m.role in ("creator", "admin")

    def is_creator(self, user_id):
        m = CommunityMember.query.filter_by(community_id=self.id, user_id=str(user_id)).first()
        return m and m.role == "creator"

    @property
    def admin_count(self):
        return CommunityMember.query.filter_by(community_id=self.id).filter(
            CommunityMember.role.in_(["creator", "admin"])
        ).count()

    def to_dict(self):
        return {
            "id": self.id,
            "creator_id": self.creator_id,
            "name": self.name,
            "slug": self.slug,
            "description": self.description,
            "city": self.city,
            "logo_url": self.logo_url,
            "bike_types": self.bike_types or [],
            "social_media": self.social_media,
            "schedule": self.schedule,
            "estimated_members": self.estimated_members,
            "contact_person_name": self.contact_person_name,
            "contact_person_phone": self.contact_person_phone,
            "rules": self.rules,
            "is_public": self.is_public,
            "member_count": self.approved_member_count,
            "photos": self.photo_urls,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class CommunityPhoto(db.Model):
    __tablename__ = "community_photos"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    community_id = db.Column(db.String(36), db.ForeignKey("communities.id"), nullable=False)
    photo_url = db.Column(db.String(500), nullable=False)
    sort_order = db.Column(db.Integer, default=0)

    community = db.relationship("Community", back_populates="photos")


class CommunityMember(db.Model):
    __tablename__ = "community_members"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    community_id = db.Column(db.String(36), db.ForeignKey("communities.id"), nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="member")  # creator / admin / member
    reason = db.Column(db.Text, nullable=True)  # alasan bergabung
    status = db.Column(db.String(10), nullable=False, default="approved")  # pending / approved / rejected
    joined_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    community = db.relationship("Community", back_populates="members")
    user = db.relationship("User", back_populates="community_memberships")

    class Config:
        __table_args__ = (
            db.UniqueConstraint("community_id", "user_id", name="uq_community_member"),
        )
