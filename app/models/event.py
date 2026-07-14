"""Event & Ride model."""
import uuid
from datetime import datetime, timezone
from app.extensions import db


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    creator_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    community_id = db.Column(db.String(36), db.ForeignKey("communities.id"), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    event_type = db.Column(db.String(20), nullable=False, default="public")  # public / private
    poster_url = db.Column(db.String(500), nullable=True)
    route_gpx = db.Column(db.Text, nullable=True)  # GPX file content or URL
    route_name = db.Column(db.String(200), nullable=True)
    distance_km = db.Column(db.Numeric(6, 1), nullable=True)
    pace = db.Column(db.String(20), nullable=True)  # easy / moderate / hard / race
    start_date = db.Column(db.DateTime, nullable=False)
    end_date = db.Column(db.DateTime, nullable=True)
    start_location = db.Column(db.String(200), nullable=True)
    finish_location = db.Column(db.String(200), nullable=True)
    gmaps_start = db.Column(db.String(500), nullable=True)
    gmaps_end = db.Column(db.String(500), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    finish_coordinate = db.Column(db.String(50), nullable=True)  # "lat,lng" (legacy)
    max_participants = db.Column(db.Integer, nullable=True)
    ticket_price = db.Column(db.Numeric(12, 0), nullable=True, default=0)
    status = db.Column(db.String(20), nullable=False, default="draft",
                       index=True)  # draft / open / full / ongoing / completed / cancelled
    approval_status = db.Column(db.String(20), default="pending")  # pending / approved / rejected
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    creator = db.relationship("User", back_populates="events_created")
    community = db.relationship("Community", foreign_keys=[community_id])
    photos = db.relationship("EventPhoto", back_populates="event", cascade="all, delete-orphan")
    videos = db.relationship("EventVideo", back_populates="event", cascade="all, delete-orphan")
    participants = db.relationship("EventParticipant", back_populates="event", cascade="all, delete-orphan")
    checkpoints = db.relationship("EventCheckpoint", back_populates="event", cascade="all, delete-orphan",
                                  order_by="EventCheckpoint.sort_order")
    ratings = db.relationship("EventRating", back_populates="event", cascade="all, delete-orphan")

    @property
    def participant_count(self):
        return len([p for p in self.participants if p.status == "approved"])

    @property
    def pending_count(self):
        return len([p for p in self.participants if p.status == "pending"])

    @property
    def is_full(self):
        return self.max_participants and self.participant_count >= self.max_participants

    def is_participant(self, user_id):
        return any(p.user_id == str(user_id) and p.status == "approved" for p in self.participants)

    def get_participation(self, user_id):
        """Get participant record for user, regardless of status."""
        for p in self.participants:
            if p.user_id == str(user_id):
                return p
        return None

    def is_admin_of(self, user_id):
        """Creator is the only admin of the event."""
        return self.creator_id == str(user_id)

    @property
    def user_vote(self):
        """Returns None — Events use ratings, not like/dislike."""
        return None

    @property
    def like_count(self):
        return 0

    @property
    def dislike_count(self):
        return 0

    def to_dict(self):
        return {
            "id": self.id,
            "creator_id": self.creator_id,
            "community_id": self.community_id,
            "title": self.title,
            "description": self.description,
            "event_type": self.event_type,
            "poster_url": self.poster_url,
            "route_name": self.route_name,
            "distance_km": float(self.distance_km) if self.distance_km else None,
            "pace": self.pace,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "start_location": self.start_location,
            "finish_location": self.finish_location,
            "gmaps_start": self.gmaps_start,
            "gmaps_end": self.gmaps_end,
            "finish_coordinate": self.finish_coordinate,
            "max_participants": self.max_participants,
            "ticket_price": int(self.ticket_price) if self.ticket_price else 0,
            "status": self.status,
            "approval_status": self.approval_status,
            "participant_count": self.participant_count,
            "is_full": self.is_full,
            "photos": [p.photo_url for p in self.photos],
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class EventPhoto(db.Model):
    __tablename__ = "event_photos"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id = db.Column(db.String(36), db.ForeignKey("events.id"), nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    photo_url = db.Column(db.String(500), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    event = db.relationship("Event", back_populates="photos")


class EventVideo(db.Model):
    __tablename__ = "event_videos"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id = db.Column(db.String(36), db.ForeignKey("events.id"), nullable=False)
    video_url = db.Column(db.String(500), nullable=False)
    event = db.relationship("Event", back_populates="videos")


class EventParticipant(db.Model):
    __tablename__ = "event_participants"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id = db.Column(db.String(36), db.ForeignKey("events.id"), nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")  # pending / approved / rejected
    registered_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    reviewed_at = db.Column(db.DateTime, nullable=True)
    event = db.relationship("Event", back_populates="participants")
    user = db.relationship("User")

    class Config:
        __table_args__ = (db.UniqueConstraint("event_id", "user_id", name="uq_event_participant"),)


class EventCheckpoint(db.Model):
    __tablename__ = "event_checkpoints"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id = db.Column(db.String(36), db.ForeignKey("events.id"), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    lat = db.Column(db.Numeric(10, 7), nullable=False)
    lng = db.Column(db.Numeric(10, 7), nullable=False)
    sort_order = db.Column(db.Integer, default=0)
    event = db.relationship("Event", back_populates="checkpoints")


class EventCheckin(db.Model):
    __tablename__ = "event_checkins"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    checkpoint_id = db.Column(db.String(36), db.ForeignKey("event_checkpoints.id"), nullable=False)
    gps_lat = db.Column(db.Numeric(10, 7), nullable=True)
    gps_lng = db.Column(db.Numeric(10, 7), nullable=True)
    checkin_time = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    verified = db.Column(db.Boolean, default=False)
    user = db.relationship("User")
    checkpoint = db.relationship("EventCheckpoint")


class EventRating(db.Model):
    __tablename__ = "event_ratings"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    event_id = db.Column(db.String(36), db.ForeignKey("events.id"), nullable=False)
    safety = db.Column(db.Integer, nullable=True)  # 1-5
    scenery = db.Column(db.Integer, nullable=True)
    traffic = db.Column(db.Integer, nullable=True)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    event = db.relationship("Event", back_populates="ratings")
    user = db.relationship("User")
