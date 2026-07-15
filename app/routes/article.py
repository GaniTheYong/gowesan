"""Article routes — Tips Bersepeda."""
import uuid
from datetime import datetime, timezone

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app.extensions import db, cache
from app.models.article import Article, ArticleLike, ArticleReport, ArticleComment
from app.models.user import User
from app.middleware import admin_required
from app.services.r2 import upload_to_r2, get_allowed_folder

article_bp = Blueprint("article", __name__)

ARTICLE_CATEGORIES = ["Tips", "Review", "Tutorial", "Event", "Berita", "Peralatan", "Rute", "Nutrisi", "Pemula", "Lainnya"]


@article_bp.route("")
def list_articles():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    category = request.args.get("category", "")
    sort_by = request.args.get("sort", "newest")
    q = request.args.get("q", "").strip()

    query = Article.query.filter_by(status="published")

    if category:
        query = query.filter_by(category=category)

    if q:
        query = query.filter(
            db.or_(
                Article.title.ilike(f"%{q}%"),
                Article.content.ilike(f"%{q}%"),
                Article.category.ilike(f"%{q}%"),
            )
        )

    if sort_by == "popular":
        query = query.order_by(db.desc("view_count"), db.desc("created_at"))
    else:
        query = query.order_by(db.desc("created_at"))

    articles = query.paginate(page=page, per_page=per_page, error_out=False)
    return render_template("article/browse.html", articles=articles, categories=ARTICLE_CATEGORIES)


@article_bp.route("/<article_id>")
def detail_article(article_id):
    article = Article.query.get_or_404(article_id)
    article.view_count = (article.view_count or 0) + 1
    db.session.commit()
    return render_template("article/detail.html", article=article)


@article_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_article():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        action = request.form.get("action", "save_draft")  # save_draft or publish

        if not title:
            flash("Judul wajib diisi.", "danger")
            return redirect(url_for("auth.profile", tab="articles"))

        article = Article(
            id=str(uuid.uuid4()),
            author_id=current_user.id,
            title=title,
            category=request.form.get("category", "Tips"),
            content=request.form.get("content", ""),
            youtube_embed=request.form.get("youtube_embed", "").strip(),
        )

        # "Terbitkan" → submitted for admin review; "Simpan Dulu" → draft (user workspace)
        if action == "publish":
            article.status = "submitted"
        # else: stays default "draft"

        # Auto-publish if user has auto-approve flag set by admin
        if current_user.auto_approve_articles and action == "publish":
            article.status = "published"
            article.auto_approved = True

        db.session.add(article)
        db.session.flush()

        # Upload images
        images = request.files.getlist("images")
        images = [f for f in images if f and f.filename]
        if images:
            for idx, img in enumerate(images[:3]):
                url = upload_to_r2(img, get_allowed_folder("article"))
                setattr(article, f"image_{idx + 1}", url)
        else:
            for field_name in ["image_1", "image_2", "image_3"]:
                img = request.files.get(field_name)
                if img and img.filename:
                    url = upload_to_r2(img, get_allowed_folder("article"))
                    setattr(article, field_name, url)

        db.session.commit()

        if action == "publish":
            flash("Artikel dikirim dan menunggu approval admin.", "success")
        else:
            flash("Artikel disimpan sebagai draft.", "success")

        return redirect(url_for("auth.profile", tab="articles"))

    return render_template("article/create.html", categories=ARTICLE_CATEGORIES)


@article_bp.route("/edit/<article_id>", methods=["GET", "POST"])
@login_required
def edit_article(article_id):
    article = Article.query.get_or_404(article_id)
    if article.author_id != current_user.id:
        flash("Anda tidak bisa mengedit artikel orang lain.", "danger")
        return redirect(url_for("auth.profile", tab="articles"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        action = request.form.get("action", "save_draft")

        if not title:
            flash("Judul wajib diisi.", "danger")
            return redirect(url_for("auth.profile", tab="articles"))

        article.title = title
        article.category = request.form.get("category", "Tips")
        article.content = request.form.get("content", "")
        article.youtube_embed = request.form.get("youtube_embed", "").strip()

        if action == "publish":
            article.status = "submitted"
        # else keep current status (draft stays draft)

        if current_user.auto_approve_articles and action == "publish":
            article.status = "published"
            article.auto_approved = True

        images = request.files.getlist("images")
        images = [f for f in images if f and f.filename]
        if images:
            for idx, img in enumerate(images[:3]):
                url = upload_to_r2(img, get_allowed_folder("article"))
                setattr(article, f"image_{idx + 1}", url)

        article.updated_at = datetime.now(timezone.utc)
        db.session.commit()

        if action == "publish":
            flash("Artikel dikirim dan menunggu approval admin.", "success")
        else:
            flash("Artikel draft diperbarui.", "success")

        return redirect(url_for("auth.profile", tab="articles"))

    return render_template("article/edit.html", article=article)


@article_bp.route("/delete/<article_id>", methods=["POST"])
@login_required
def delete_article(article_id):
    article = Article.query.get_or_404(article_id)
    if article.author_id != current_user.id and not current_user.is_admin:
        flash("Tidak diizinkan.", "danger")
        return redirect(url_for("auth.profile", tab="articles"))
    db.session.delete(article)
    db.session.commit()
    flash("Artikel dihapus.", "success")
    return redirect(url_for("auth.profile", tab="articles"))


@article_bp.route("/submit/<article_id>", methods=["POST"])
@login_required
def submit_draft_article(article_id):
    article = Article.query.get_or_404(article_id)
    if article.author_id != current_user.id:
        flash("Tidak diizinkan.", "danger")
        return redirect(url_for("auth.profile", tab="articles"))
    if article.status != "draft":
        flash("Hanya draft yang bisa dikirim untuk approval.", "warning")
        return redirect(url_for("auth.profile", tab="articles"))

    if current_user.auto_approve_articles:
        article.status = "published"
        article.auto_approved = True
        flash("Artikel langsung dipublikasikan (auto-approve).", "success")
    else:
        article.status = "submitted"
        flash("Artikel dikirim dan menunggu approval admin.", "success")

    db.session.commit()
    return redirect(url_for("auth.profile", tab="articles"))


# ── API ──

@article_bp.route("/api/articles")
def api_list_articles():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    category = request.args.get("category")

    query = Article.query.filter_by(status="published")
    if category:
        query = query.filter_by(category=category)

    pagination = query.order_by(db.desc("created_at")).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "articles": [a.to_dict() for a in pagination.items],
        "page": page, "pages": pagination.pages, "total": pagination.total,
    })


@article_bp.route("/api/articles/<article_id>")
def api_detail_article(article_id):
    article = Article.query.get_or_404(article_id)
    article.view_count = (article.view_count or 0) + 1
    db.session.commit()
    return jsonify({"article": article.to_dict()})


@article_bp.route("/api/articles", methods=["POST"])
@login_required
def api_create_article():
    data = request.get_json() or {}
    title = data.get("title", "").strip()
    if not title:
        return jsonify({"error": "Judul wajib diisi"}), 400

    article = Article(
        id=str(uuid.uuid4()), author_id=current_user.id,
        title=title, category=data.get("category", "Road Bike"),
        content=data.get("content", ""),
        youtube_embed=data.get("youtube_embed"),
        image_1=data.get("image_1"), image_2=data.get("image_2"), image_3=data.get("image_3"),
    )

    # Auto-publish if user has auto-approve flag
    if current_user.auto_approve_articles:
        article.status = "published"
        article.auto_approved = True

    db.session.add(article)
    db.session.commit()
    return jsonify({"success": True, "article": article.to_dict()}), 201


@article_bp.route("/api/articles/<article_id>", methods=["PUT"])
@login_required
def api_edit_article(article_id):
    article = Article.query.get_or_404(article_id)
    if article.author_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    data = request.get_json() or {}
    for field in ["title", "category", "content", "youtube_embed"]:
        if field in data:
            setattr(article, field, data[field])
    db.session.commit()
    return jsonify({"success": True})


@article_bp.route("/api/articles/<article_id>", methods=["DELETE"])
@login_required
def api_delete_article(article_id):
    article = Article.query.get_or_404(article_id)
    if article.author_id != current_user.id and not current_user.is_admin:
        return jsonify({"error": "Akses ditolak"}), 403
    db.session.delete(article)
    db.session.commit()
    return jsonify({"success": True})


@article_bp.route("/api/articles/<article_id>/like", methods=["POST"])
@login_required
def api_toggle_article_like(article_id):
    Article.query.get_or_404(article_id)
    data = request.get_json() or {}
    like_type = data.get("type", "like")
    existing = ArticleLike.query.filter_by(user_id=current_user.id, article_id=article_id).first()
    if existing:
        if existing.type == like_type:
            db.session.delete(existing)
        else:
            existing.type = like_type
    else:
        db.session.add(ArticleLike(user_id=current_user.id, article_id=article_id, type=like_type))
    db.session.commit()
    return jsonify({"success": True})


@article_bp.route("/api/articles/<article_id>/report", methods=["POST"])
def api_report_article(article_id):
    Article.query.get_or_404(article_id)
    data = request.get_json() or {}
    db.session.add(ArticleReport(
        reporter_name=data.get("reporter_name", "Anonim"),
        contact=data.get("contact", ""),
        description=data.get("description", ""),
        article_id=article_id,
    ))
    db.session.commit()
    return jsonify({"success": True})


@article_bp.route("/api/articles/<article_id>/comment", methods=["POST"])
@login_required
def api_comment_article(article_id):
    Article.query.get_or_404(article_id)
    data = request.get_json() or {}
    body = (data.get("body") or "").strip()
    if not body:
        return jsonify({"error": "Komentar tidak boleh kosong."}), 400

    comment = ArticleComment(user_id=current_user.id, article_id=article_id, body=body)
    db.session.add(comment)
    db.session.commit()

    return jsonify({
        "success": True,
        "comment": {
            "id": comment.id,
            "body": comment.body,
            "user_name": current_user.display_name,
            "user_avatar": current_user.avatar_url or "",
            "created_at": comment.created_at.strftime("%d %b %Y, %H:%M"),
        },
    })


@article_bp.route("/api/articles/my")
@login_required
def api_my_articles():
    articles = current_user.articles.order_by(db.desc("created_at")).all()
    return jsonify({"articles": [a.to_dict() for a in articles]})


@article_bp.route("/api/articles/apply-contributor", methods=["POST"])
@login_required
def api_apply_contributor():
    current_user.is_contributor = True
    db.session.commit()
    return jsonify({"success": True, "message": "Anda sekarang terdaftar sebagai kontributor!"})


@article_bp.route("/api/admin/articles/<article_id>/approve", methods=["PUT"])
@admin_required
def api_approve_article(article_id):
    article = Article.query.get_or_404(article_id)
    data = request.get_json() or {}
    action = data.get("action", "approve")
    if action == "approve":
        article.status = "published"
    elif action == "reject":
        article.status = "rejected"
    db.session.commit()
    return jsonify({"success": True})


@article_bp.route("/api/admin/articles/pending")
@admin_required
def api_pending_articles():
    articles = Article.query.filter_by(status="submitted").order_by(db.desc("created_at")).all()
    return jsonify({
        "articles": [
            {
                "id": a.id,
                "title": a.title,
                "category": a.category,
                "author_id": a.author_id,
                "author_name": a.author.display_name if a.author else None,
                "auto_approve": a.author.auto_approve_articles if a.author else False,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in articles
        ]
    })


@article_bp.route("/api/admin/users/<user_id>/auto-approve", methods=["POST"])
@admin_required
def api_toggle_auto_approve(user_id):
    user = User.query.get_or_404(user_id)
    user.auto_approve_articles = not user.auto_approve_articles
    db.session.commit()
    return jsonify({"success": True, "auto_approve_articles": user.auto_approve_articles})
