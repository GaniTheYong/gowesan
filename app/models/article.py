"""Article model — Tips Bersepeda."""
import uuid
from datetime import datetime, timezone
from app.extensions import db


class Article(db.Model):
    __tablename__ = "articles"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    author_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(30), nullable=False, index=True)  # Road Bike / Touring / MTB / Ebike / Sepeda Lipat
    content = db.Column(db.Text, nullable=True)  # HTML content
    youtube_embed = db.Column(db.String(500), nullable=True)  # YouTube embed URL
    image_1 = db.Column(db.String(500), nullable=True)
    image_2 = db.Column(db.String(500), nullable=True)
    image_3 = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="draft", index=True)  # draft / published / rejected
    auto_approved = db.Column(db.Boolean, default=False)
    view_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    author = db.relationship("User", back_populates="articles")
    likes = db.relationship("ArticleLike", back_populates="article", cascade="all, delete-orphan")
    reports = db.relationship("ArticleReport", back_populates="article", cascade="all, delete-orphan")
    comments = db.relationship("ArticleComment", back_populates="article", cascade="all, delete-orphan", order_by="ArticleComment.created_at.desc()")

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
        like = ArticleLike.query.filter_by(user_id=current_user.id, article_id=self.id).first()
        return like.type if like else None

    def to_dict(self):
        return {
            "id": self.id,
            "author_id": self.author_id,
            "title": self.title,
            "category": self.category,
            "content": self.content,
            "youtube_embed": self.youtube_embed,
            "image_1": self.image_1,
            "image_2": self.image_2,
            "image_3": self.image_3,
            "status": self.status,
            "view_count": self.view_count,
            "like_count": self.like_count,
            "dislike_count": self.dislike_count,
            "author_name": self.author.display_name if self.author else None,
            "author_avatar": self.author.avatar_url if self.author else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ArticleLike(db.Model):
    __tablename__ = "article_likes"
    __table_args__ = (db.UniqueConstraint("user_id", "article_id", name="uq_article_like"),)
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    article_id = db.Column(db.String(36), db.ForeignKey("articles.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # like / dislike
    article = db.relationship("Article", back_populates="likes")
    user = db.relationship("User")


class ArticleReport(db.Model):
    __tablename__ = "article_reports"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    reporter_name = db.Column(db.String(100), nullable=False)
    contact = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    article_id = db.Column(db.String(36), db.ForeignKey("articles.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    resolved = db.Column(db.Boolean, default=False)
    article = db.relationship("Article", back_populates="reports")


class ArticleComment(db.Model):
    __tablename__ = "article_comments"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    article_id = db.Column(db.String(36), db.ForeignKey("articles.id"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    user = db.relationship("User")
    article = db.relationship("Article", back_populates="comments")
