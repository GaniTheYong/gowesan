"""Admin dashboard routes."""
import subprocess
import re
import os
import ipaddress
from datetime import datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app.extensions import db
from app.models.user import User
from app.models.listing import Listing, ListingReport
from app.models.event import Event
from app.models.place import Place, PlaceReport
from app.models.article import Article, ArticleReport
from app.models.credit import CreditPackage
from app.models.suggestion import Suggestion
from app.middleware import admin_required

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("")
@admin_required
def dashboard():
    """Admin dashboard overview."""
    pending_listings = Listing.query.filter(Listing.status.in_(["draft", "waiting_payment", "waiting_approval"])).count()
    pending_articles = Article.query.filter(Article.status.in_(["draft", "submitted"])).count()
    pending_events = Event.query.filter_by(approval_status="pending").count()
    approved_events = Event.query.filter_by(approval_status="approved").count()
    pending_places = Place.query.filter(Place.approval_status.in_(["pending", "submitted"])).count()

    total_reports = (
        ListingReport.query.filter_by(resolved=False).count()
        + ArticleReport.query.filter_by(resolved=False).count()
        + PlaceReport.query.filter_by(resolved=False).count()
    )

    total_users = User.query.count()
    total_listings = Listing.query.count()
    total_articles = Article.query.count()
    total_places = Place.query.count()
    total_suggestions = Suggestion.query.count()
    new_suggestions = Suggestion.query.filter_by(status="baru").count()
    recent_users = User.query.order_by(db.desc("created_at")).limit(5).all()

    return render_template(
        "admin/dashboard.html",
        pending_listings=pending_listings,
        pending_articles=pending_articles,
        pending_events=pending_events,
        approved_events=approved_events,
        pending_places=pending_places,
        total_users=total_users,
        total_listings=total_listings,
        total_articles=total_articles,
        total_places=total_places,
        total_reports=total_reports,
        total_suggestions=total_suggestions,
        new_suggestions=new_suggestions,
        recent_users=recent_users,
        stats={
            "pending_listings": pending_listings,
            "pending_articles": pending_articles,
            "pending_events": pending_events,
            "approved_events": approved_events,
            "pending_places": pending_places,
            "total_reports": total_reports,
            "total_users": total_users,
            "total_listings": total_listings,
            "total_articles": total_articles,
            "total_places": total_places,
            "total_suggestions": total_suggestions,
            "new_suggestions": new_suggestions,
        },
    )


@admin_bp.route("/events")
@admin_required
def events():
    """Admin page: list all events (approved first, then others)."""
    status_filter = request.args.get("status", "approved")
    page = request.args.get("page", 1, type=int)
    
    query = Event.query
    if status_filter != "all":
        query = query.filter_by(approval_status=status_filter)
    
    events = query.order_by(db.desc("created_at")).paginate(page=page, per_page=30, error_out=False)
    
    # Stats for the header
    total_all = Event.query.count()
    total_approved = Event.query.filter_by(approval_status="approved").count()
    total_pending = Event.query.filter_by(approval_status="pending").count()
    
    return render_template(
        "admin/events.html",
        events=events,
        status_filter=status_filter,
        total_all=total_all,
        total_approved=total_approved,
        total_pending=total_pending,
    )


@admin_bp.route("/articles")
@admin_required
def articles():
    """Admin page: list all articles."""
    status_filter = request.args.get("status", "all")
    page = request.args.get("page", 1, type=int)

    query = Article.query
    if status_filter != "all":
        query = query.filter_by(status=status_filter)

    articles = query.order_by(db.desc("created_at")).paginate(page=page, per_page=30, error_out=False)

    total_all = Article.query.count()
    total_published = Article.query.filter_by(status="published").count()
    total_pending = Article.query.filter(Article.status.in_(["draft", "submitted"])).count()

    return render_template(
        "admin/articles.html",
        articles=articles,
        status_filter=status_filter,
        total_all=total_all,
        total_published=total_published,
        total_pending=total_pending,
    )


@admin_bp.route("/articles/<article_id>/delete", methods=["POST"])
@admin_required
def delete_article_api(article_id):
    """Admin API: delete an article."""
    article = Article.query.get_or_404(article_id)
    db.session.delete(article)
    db.session.commit()
    flash("Artikel dihapus.", "info")
    return redirect(url_for("admin.articles"))


@admin_bp.route("/places")
@admin_required
def places():
    """Admin page: list all places."""
    status_filter = request.args.get("status", "all")
    locations = request.args.get("locations", "").strip()
    category = request.args.get("category", "").strip()
    page = request.args.get("page", 1, type=int)

    selected_locations = [l.strip() for l in locations.split(",") if l.strip()] if locations else []

    query = Place.query
    if status_filter != "all":
        if status_filter in ("pending", "submitted"):
            query = query.filter(Place.approval_status.in_(["pending", "submitted"]))
        else:
            query = query.filter_by(approval_status=status_filter)

    if selected_locations:
        query = query.filter(Place.city.in_(selected_locations))

    if category:
        query = query.filter(Place.category.ilike(f"%{category}%"))

    places = query.order_by(db.desc("created_at")).paginate(page=page, per_page=30, error_out=False)

    total_all = Place.query.count()
    total_approved = Place.query.filter_by(approval_status="approved").count()
    total_pending = Place.query.filter(Place.approval_status.in_(["pending", "submitted"])).count()

    # City list for filters
    city_rows = db.session.query(Place.city).filter(
        Place.city.isnot(None), Place.city != ""
    ).distinct().order_by(Place.city).all()
    city_list = sorted(set(r[0].strip() for r in city_rows if r[0] and r[0].strip()))

    # Category labels
    place_categories = [
        ("spotted", "Spotted / Titik Kumpul"),
        ("cafe", "Cafe & Kuliner"),
        ("bengkel", "Bengkel & Servis"),
        ("homestay", "Homestay"),
    ]

    return render_template(
        "admin/places.html",
        places=places,
        status_filter=status_filter,
        current_locations=locations,
        current_category=category,
        city_list=city_list,
        place_categories=place_categories,
        total_all=total_all,
        total_approved=total_approved,
        total_pending=total_pending,
    )


@admin_bp.route("/listings")
@admin_required
def listings():
    """Admin page: list all listings."""
    status_filter = request.args.get("status", "all")
    locations = request.args.get("locations", "").strip()
    category = request.args.get("category", "").strip()
    month = request.args.get("month", "")
    page = request.args.get("page", 1, type=int)

    selected_locations = [l.strip() for l in locations.split(",") if l.strip()] if locations else []

    query = Listing.query
    if status_filter != "all":
        if status_filter == "pending":
            query = query.filter(Listing.status.in_(["draft", "waiting_payment", "waiting_approval"]))
        elif status_filter == "sold":
            query = query.filter(Listing.status.in_(["sold", "habis"]))
        else:
            query = query.filter_by(status=status_filter)

    if selected_locations:
        query = query.filter(Listing.location.in_(selected_locations))

    if category:
        query = query.filter_by(category=category)

    if month:
        try:
            parts = month.split("-")
            yr, mo = int(parts[0]), int(parts[1])
            query = query.filter(
                db.extract("year", Listing.created_at) == yr,
                db.extract("month", Listing.created_at) == mo,
            )
        except (ValueError, IndexError):
            pass

    listings = query.order_by(db.desc("created_at")).paginate(page=page, per_page=30, error_out=False)

    total_all = Listing.query.count()
    total_published = Listing.query.filter_by(status="published").count()
    total_pending = Listing.query.filter(Listing.status.in_(["draft", "waiting_payment", "waiting_approval"])).count()

    # Generate month options from 2026-01 to current month
    from datetime import date
    months_list = []
    for y in range(2026, date.today().year + 1):
        for m in range(1, 13):
            if y == date.today().year and m > date.today().month:
                break
            months_list.append((f"{y}-{m:02d}", f"{date(y, m, 1).strftime('%B %Y')}"))

    # City list for filters
    city_rows = db.session.query(Listing.location).filter(
        Listing.location.isnot(None), Listing.location != ""
    ).distinct().order_by(Listing.location).all()
    city_list = sorted(set(r[0].strip() for r in city_rows if r[0] and r[0].strip()))

    from app.routes.listing import CATEGORIES

    return render_template(
        "admin/listings.html",
        listings=listings,
        status_filter=status_filter,
        current_locations=locations,
        current_category=category,
        current_month=month,
        months_list=months_list,
        city_list=city_list,
        categories=CATEGORIES,
        total_all=total_all,
        total_published=total_published,
        total_pending=total_pending,
    )


@admin_bp.route("/listings/<listing_id>/delete", methods=["POST"])
@admin_required
def delete_listing_api(listing_id):
    """Admin API: delete a listing."""
    from app.models.credit import CreditTransaction

    listing = Listing.query.get_or_404(listing_id)
    # Null out listing_id references in credit_transactions (FK constraint)
    CreditTransaction.query.filter_by(listing_id=listing_id).update(
        {"listing_id": None}, synchronize_session=False
    )
    db.session.delete(listing)
    db.session.commit()
    flash("Listing dihapus.", "info")
    return redirect(url_for("admin.listings"))


@admin_bp.route("/member-analytics")
@admin_required
def member_analytics():
    """Member analytics: per city and per bike type."""
    users = User.query.all()
    total_users = len(users)
    
    # Group by city, then by bike type within each city
    city_map = {}
    all_bike_counts = {}
    
    for user in users:
        city = user.city or "Tidak diisi"
        bike = user.bike_type or "Tidak diisi"
        
        if city not in city_map:
            city_map[city] = {"count": 0, "bikes": {}}
        city_map[city]["count"] += 1
        city_map[city]["bikes"][bike] = city_map[city]["bikes"].get(bike, 0) + 1
        
        all_bike_counts[bike] = all_bike_counts.get(bike, 0) + 1
    
    city_data = []
    for city, data in sorted(city_map.items(), key=lambda x: x[1]["count"], reverse=True):
        city_data.append({
            "city": city,
            "count": data["count"],
            "bikes": dict(sorted(data["bikes"].items(), key=lambda x: x[1], reverse=True)),
        })
    
    all_bikes = sorted(all_bike_counts.items(), key=lambda x: x[1], reverse=True)
    
    return render_template(
        "admin/member_analytics.html",
        total_users=total_users,
        total_cities=len(city_map),
        total_bike_types=len(all_bike_counts),
        city_data=city_data,
        all_bikes=all_bikes,
    )


@admin_bp.route("/reports")
@admin_required
def reports():
    """View all reports."""
    listing_reports = ListingReport.query.order_by(db.desc("created_at")).all()
    article_reports = ArticleReport.query.order_by(db.desc("created_at")).all()
    place_reports = PlaceReport.query.order_by(db.desc("created_at")).all()
    return render_template(
        "admin/reports.html",
        listing_reports=listing_reports,
        article_reports=article_reports,
        place_reports=place_reports,
    )


@admin_bp.route("/suggestions")
@admin_required
def suggestions():
    """Admin suggestion review page — list sorted newest first with checkboxes."""
    suggestions = Suggestion.query.order_by(db.desc("created_at")).all()
    total = len(suggestions)
    baru = sum(1 for s in suggestions if s.status == "baru")
    return render_template(
        "admin/suggestions.html",
        suggestions=suggestions,
        total=total,
        baru=baru,
    )


@admin_bp.route("/users")
@admin_required
def users():
    """User management."""
    page = request.args.get("page", 1, type=int)
    search = request.args.get("q", "").strip()
    city = request.args.get("city", "").strip()
    bike_types_param = request.args.getlist("bike_type")

    all_bike_types = ['Road Bike', 'MTB', 'Touring/Gravel', 'Ebike', 'Sepeda Lipat', 'Fixie']

    query = User.query.filter(User.is_admin == False)

    if search:
        like = f"%{search}%"
        query = query.filter(
            db.or_(
                User.display_name.ilike(like),
                User.username.ilike(like),
                User.email.ilike(like),
            )
        )

    if city:
        query = query.filter(User.city.ilike(f"%{city}%"))

    if bike_types_param:
        filters = []
        for bt in bike_types_param:
            filters.append(User.bike_type.ilike(f"%{bt}%"))
        query = query.filter(db.or_(*filters))

    users = query.order_by(db.desc("created_at")).paginate(page=page, per_page=50, error_out=False)
    return render_template(
        "admin/users.html",
        users=users,
        search=search,
        current_city=city,
        all_bike_types=all_bike_types,
        checked_bike_types=bike_types_param,
    )


@admin_bp.route("/users/<user_id>/toggle-admin", methods=["POST"])
@admin_required
def toggle_admin(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("Tidak bisa mengubah role sendiri.", "warning")
        return redirect(url_for("admin.users"))
    user.is_admin = not user.is_admin
    db.session.commit()
    flash(f"Role {user.display_name} diubah: admin={user.is_admin}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<user_id>")
@admin_required
def user_detail(user_id):
    """Admin view of a user's profile."""
    user = User.query.get_or_404(user_id)
    return render_template("admin/user_detail.html", user=user)


@admin_bp.route("/credits")
@admin_required
def credits():
    """Admin: credit package settings."""
    from app.models.setting import SiteSetting
    packages = CreditPackage.query.order_by(CreditPackage.sort_order).all()
    new_member_credit = SiteSetting.get_int("new_member_credit", 75)
    referral_bonus = SiteSetting.get_int("referral_bonus", 0)
    article_publish_credit = SiteSetting.get_int("article_publish_credit", 10)
    place_publish_credit = SiteSetting.get_int("place_publish_credit", 12)
    event_publish_credit = SiteSetting.get_int("event_publish_credit", 40)
    community_publish_credit = SiteSetting.get_int("community_publish_credit", 40)
    return render_template(
        "admin/credits.html",
        packages=packages,
        new_member_credit=new_member_credit,
        referral_bonus=referral_bonus,
        article_publish_credit=article_publish_credit,
        place_publish_credit=place_publish_credit,
        event_publish_credit=event_publish_credit,
        community_publish_credit=community_publish_credit,
    )


@admin_bp.route("/api/credits/packages", methods=["POST"])
@admin_required
def api_add_package():
    data = request.get_json() or {}
    pkg = CreditPackage(
        name=data.get("name", "").strip(),
        days=int(data.get("days", 0)),
        price=int(data.get("price", 0)),
        sort_order=int(data.get("sort_order", 0)),
    )
    db.session.add(pkg)
    db.session.commit()
    return jsonify({"success": True, "package": pkg.to_dict()})


@admin_bp.route("/api/credits/packages/<package_id>", methods=["PUT", "DELETE"])
@admin_required
def api_edit_package(package_id):
    pkg = CreditPackage.query.get_or_404(package_id)
    if request.method == "DELETE":
        db.session.delete(pkg)
        db.session.commit()
        return jsonify({"success": True})
    data = request.get_json() or {}
    pkg.name = data.get("name", pkg.name)
    pkg.days = data.get("days", pkg.days)
    pkg.price = data.get("price", pkg.price)
    pkg.is_active = data.get("is_active", pkg.is_active)
    pkg.sort_order = data.get("sort_order", pkg.sort_order)
    db.session.commit()
    return jsonify({"success": True, "package": pkg.to_dict()})


# ── API ──

@admin_bp.route("/api/stats")
@admin_required
def api_stats():
    return jsonify({
        "users": User.query.count(),
        "listings": Listing.query.count(),
        "listings_draft": Listing.query.filter_by(status="draft").count(),
        "listings_waiting": Listing.query.filter_by(status="waiting_payment").count(),
        "listings_published": Listing.query.filter_by(status="published").count(),
        "events": Event.query.count(),
        "articles": Article.query.count(),
        "articles_draft": Article.query.filter_by(status="submitted").count(),
        "articles_published": Article.query.filter_by(status="published").count(),
        "places": Place.query.count(),
        "reports": (
            ListingReport.query.filter_by(resolved=False).count()
            + ArticleReport.query.filter_by(resolved=False).count()
            + PlaceReport.query.filter_by(resolved=False).count()
        ),
    })


@admin_bp.route("/api/reports")
@admin_required
def api_reports():
    return jsonify({
        "listing_reports": [{"id": r.id, "reporter": r.reporter_name, "contact": r.contact, "description": r.description, "listing_title": r.listing.title if r.listing else None, "resolved": r.resolved, "created_at": r.created_at.isoformat() if r.created_at else None} for r in ListingReport.query.order_by(db.desc("created_at")).all()],
        "article_reports": [{"id": r.id, "reporter": r.reporter_name, "contact": r.contact, "description": r.description, "article_title": r.article.title if r.article else None, "resolved": r.resolved, "created_at": r.created_at.isoformat() if r.created_at else None} for r in ArticleReport.query.order_by(db.desc("created_at")).all()],
        "place_reports": [{"id": r.id, "reporter": r.reporter_name, "contact": r.contact, "description": r.description, "place_title": r.place.title if r.place else None, "resolved": r.resolved, "created_at": r.created_at.isoformat() if r.created_at else None} for r in PlaceReport.query.order_by(db.desc("created_at")).all()],
    })


@admin_bp.route("/api/reports/<report_type>/<report_id>/resolve", methods=["POST"])
@admin_required
def api_resolve_report(report_type, report_id):
    models = {"listing": ListingReport, "article": ArticleReport, "place": PlaceReport}
    model = models.get(report_type)
    if not model:
        return jsonify({"error": "Invalid report type"}), 400
    report = model.query.get_or_404(report_id)
    report.resolved = True
    db.session.commit()
    return jsonify({"success": True})


@admin_bp.route("/api/users")
@admin_required
def api_users():
    users = User.query.order_by(db.desc("created_at")).all()
    return jsonify({"users": [u.to_dict() for u in users]})


@admin_bp.route("/api/users/<user_id>/toggle-admin", methods=["POST"])
@admin_required
def api_toggle_admin(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({"error": "Tidak bisa mengubah role sendiri"}), 400
    user.is_admin = not user.is_admin
    db.session.commit()
    return jsonify({"success": True, "is_admin": user.is_admin})


@admin_bp.route("/api/fees/set", methods=["PUT"])
@admin_required
def api_set_fee():
    data = request.get_json() or {}
    fee = data.get("fee")
    if fee is None or fee < 0:
        return jsonify({"error": "Fee tidak valid"}), 400
    from flask import current_app
    current_app.config["MARKETPLACE_FEE_PER_LISTING"] = int(fee)
    return jsonify({"success": True, "fee": int(fee)})


@admin_bp.route("/api/events/pending")
@admin_required
def api_pending_events():
    events = Event.query.filter_by(approval_status="pending").order_by(db.desc("created_at")).all()
    return jsonify({"events": [e.to_dict() for e in events]})


@admin_bp.route("/api/events/<event_id>/approve", methods=["PUT"])
@admin_required
def api_approve_event(event_id):
    event = Event.query.get_or_404(event_id)
    data = request.get_json() or {}
    action = data.get("action", "approve")
    was_approved = event.approval_status == "approved"
    event.approval_status = "approved" if action == "approve" else "rejected"
    if action == "approve":
        event.status = "open"
        # Award credits on first approve
        if not was_approved:
            from app.models.setting import SiteSetting
            from app.models.credit import CreditTransaction
            credit_amount = SiteSetting.get_int("event_publish_credit", 40)
            if credit_amount > 0 and event.creator:
                event.creator.credits = (event.creator.credits or 0) + credit_amount
                db.session.add(CreditTransaction(
                    user_id=event.creator_id,
                    type="purchase",
                    amount=credit_amount,
                    description=f"Credit Event published: {event.title}"
                ))
    db.session.commit()
    return jsonify({"success": True})


@admin_bp.route("/api/events/<event_id>/delete", methods=["DELETE"])
@admin_required
def api_delete_event(event_id):
    event = Event.query.get_or_404(event_id)
    db.session.delete(event)
    db.session.commit()
    return jsonify({"success": True})


@admin_bp.route("/api/places/<place_id>/approve", methods=["PUT"])
@admin_required
def api_approve_place(place_id):
    place = Place.query.get_or_404(place_id)
    data = request.get_json() or {}
    action = data.get("action", "approve")
    place.approval_status = "approved" if action == "approve" else "rejected"
    if action == "approve":
        place.status = "published"
    db.session.commit()
    return jsonify({"success": True})


@admin_bp.route("/api/places/<place_id>/feature", methods=["PUT"])
@admin_required
def api_feature_place(place_id):
    place = Place.query.get_or_404(place_id)
    place.is_featured = not place.is_featured
    db.session.commit()
    return jsonify({"success": True, "is_featured": place.is_featured})


@admin_bp.route("/api/users/<user_id>/auto-approve/<feature>", methods=["POST"])
@admin_required
def api_toggle_auto_approve(user_id, feature):
    """Toggle auto-approve for a specific feature (articles, places, listings, events)."""
    user = User.query.get_or_404(user_id)
    feature_map = {
        "articles": "auto_approve_articles",
        "places": "auto_approve_places",
        "listings": "auto_approve_listings",
        "events": "auto_approve_events",
    }
    col = feature_map.get(feature)
    if not col:
        return jsonify({"success": False, "message": "Fitur tidak dikenal."}), 400
    setattr(user, col, not getattr(user, col))
    db.session.commit()
    return jsonify({"success": True, "auto_approve": getattr(user, col)})


@admin_bp.route("/api/users/<user_id>/toggle-ban", methods=["POST"])
@admin_required
def api_toggle_ban(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({"success": False, "message": "Tidak bisa ban diri sendiri."}), 400
    user.is_banned = not user.is_banned
    db.session.commit()
    return jsonify({"success": True, "is_banned": user.is_banned})


@admin_bp.route("/api/suggestions/<suggestion_id>/review", methods=["POST"])
@admin_required
def api_toggle_suggestion_review(suggestion_id):
    """Toggle the is_reviewed checkbox on a suggestion."""
    suggestion = Suggestion.query.get_or_404(suggestion_id)
    suggestion.is_reviewed = not suggestion.is_reviewed
    db.session.commit()
    return jsonify({"success": True, "is_reviewed": suggestion.is_reviewed})


@admin_bp.route("/api/suggestions/<suggestion_id>/delete", methods=["POST"])
@admin_required
def api_delete_suggestion(suggestion_id):
    """Delete a suggestion."""
    suggestion = Suggestion.query.get_or_404(suggestion_id)
    db.session.delete(suggestion)
    db.session.commit()
    return jsonify({"success": True})


@admin_bp.route("/api/users/<user_id>/credits", methods=["POST"])
@admin_required
def api_user_credits(user_id):
    """Update a user's credit balance."""
    user = User.query.get_or_404(user_id)
    try:
        new_credits = int(request.json.get("credits", 0))
    except (ValueError, TypeError):
        return jsonify({"success": False, "message": "Credit harus angka."}), 400
    if new_credits < 0:
        new_credits = 0
    user.credits = new_credits
    db.session.commit()
    return jsonify({"success": True, "credits": user.credits})


@admin_bp.route("/api/credits/settings", methods=["PUT"])
@admin_required
def api_save_credit_settings():
    """Save referral/credit settings."""
    from app.models.setting import SiteSetting
    data = request.get_json() or {}
    if "new_member_credit" in data:
        SiteSetting.set("new_member_credit", int(data["new_member_credit"]))
    if "referral_bonus" in data:
        SiteSetting.set("referral_bonus", int(data["referral_bonus"]))
    if "article_publish_credit" in data:
        SiteSetting.set("article_publish_credit", int(data["article_publish_credit"]))
    if "place_publish_credit" in data:
        SiteSetting.set("place_publish_credit", int(data["place_publish_credit"]))
    if "event_publish_credit" in data:
        SiteSetting.set("event_publish_credit", int(data["event_publish_credit"]))
    if "community_publish_credit" in data:
        SiteSetting.set("community_publish_credit", int(data["community_publish_credit"]))
    return jsonify({"success": True})


@admin_bp.route("/traffic")
@admin_required
def traffic():
    """Traffic analytics from nginx logs."""
    stats = {
        "today_views": 0,
        "today_unique": set(),
        "yesterday_views": 0,
        "yesterday_unique": set(),
        "current_online": set(),
        "monthly_views": 0,
        "monthly_unique": set(),
        "top_pages": {},
        "top_bots": {},
        "daily_views": {},
    }

    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    fifteen_min_ago = now - timedelta(minutes=15)

    log_files = ["/var/log/nginx/access.log"]
    try:
        if os.path.exists("/var/log/nginx/access.log.1"):
            log_files.append("/var/log/nginx/access.log.1")
        log_dir = "/var/log/nginx/"
        if os.path.isdir(log_dir):
            for gz in sorted(os.listdir(log_dir), reverse=True):
                if gz.startswith("access.log.") and gz.endswith(".gz"):
                    log_files.append(f"/var/log/nginx/{gz}")
                if len(log_files) >= 5:
                    break
    except (FileNotFoundError, PermissionError, OSError):
        log_files = [f for f in log_files if os.path.exists(f)]

    log_pattern = re.compile(
        r'(\S+) \S+ \S+ \[([^\]]+)\] "\w+ (\S+) [^"]*" \d+ \d+ "[^"]*" "([^"]*)"'
    )

    month_names = {"Jan":1,"Feb":2,"Mar":3,"Apr":4,"May":5,"Jun":6,
                   "Jul":7,"Aug":8,"Sep":9,"Oct":10,"Nov":11,"Dec":12}

    for log_file in log_files:
        try:
            if log_file.endswith(".gz"):
                import gzip
                f = gzip.open(log_file, "rt", encoding="utf-8", errors="ignore")
            else:
                f = open(log_file, "r", encoding="utf-8", errors="ignore")
        except:
            continue

        with f:
            for line in f:
                m = log_pattern.search(line)
                if not m:
                    continue
                ip = m.group(1)
                ts = m.group(2)
                path = m.group(3)
                ua = m.group(4)

                # Skip internal / private IPs
                try:
                    ip_obj = ipaddress.ip_address(ip)
                    if ip_obj.is_private or ip_obj.is_loopback:
                        continue
                except ValueError:
                    continue
                internal_ips = current_app.config.get("INTERNAL_IPS", [])
                # Also skip VPS public IP (Lisa's own curl/web_fetch tests)
                skip_ips = set(internal_ips) | {"103.93.129.159"}
                if ip in skip_ips:
                    continue

                # Skip non-HTML/assets
                if any(path.startswith(x) for x in ["/static/", "/_next/", "/robots.txt", "/favicon.ico", "/sitemap.xml", "/health"]):
                    continue

                # --- User-Agent Filtering ---
                ua_lower = ua.lower()
                
                # Skip empty or dash user agents (scanners)
                if not ua or ua == "-":
                    continue
                
                # Bot & scanner patterns to skip
                bot_patterns = [
                    "bot", "crawler", "spider", "scout", "scanner",
                    "curl", "wget", "python", "aiohttp", "zgrab",
                    "go-http", "securityresearch", "censys", "infrawat",
                    "modat", "flowiq", "nokia", "cyberconvoy", "palo alto",
                    "hello from", "visionheight", "ahrefs", "semrush",
                ]
                is_bot = any(p in ua_lower for p in bot_patterns)
                
                # Only count real human traffic: Mozilla UA + not a known bot
                is_real = ua_lower.startswith("mozilla") and not is_bot

                # Track bots separately (for top_bots chart)
                if is_bot:
                    bot_name = ua.split("/")[0] if "/" in ua else ua[:30]
                    stats["top_bots"][bot_name] = stats["top_bots"].get(bot_name, 0) + 1

                # Skip non-real traffic for human stats
                if not is_real:
                    continue

                # Parse timestamp
                try:
                    parts = ts.split("/")
                    day = int(parts[0])
                    month = month_names.get(parts[1], 1)
                    rest = parts[2]
                    year = int(rest[:4])
                    time_parts = rest[5:].split(":")
                    hour, minute, second = int(time_parts[0]), int(time_parts[1]), int(time_parts[2].split()[0])
                    log_dt = datetime(year, month, day, hour, minute, second)
                except:
                    continue

                if log_dt >= month_start:
                    stats["monthly_views"] += 1
                    stats["monthly_unique"].add(ip)

                if log_dt >= today_start:
                    stats["today_views"] += 1
                    stats["today_unique"].add(ip)
                    key = f"{year}-{month:02d}-{day:02d}"
                    stats["daily_views"][key] = stats["daily_views"].get(key, 0) + 1

                if yesterday_start <= log_dt < today_start:
                    stats["yesterday_views"] += 1
                    stats["yesterday_unique"].add(ip)

                if log_dt >= fifteen_min_ago:
                    stats["current_online"].add(ip)

                simple_path = path.split("?")[0] if "?" in path else path
                stats["top_pages"][simple_path] = stats["top_pages"].get(simple_path, 0) + 1

    return render_template("admin/traffic.html",
        today_views=stats["today_views"],
        today_unique=len(stats["today_unique"]),
        yesterday_views=stats["yesterday_views"],
        yesterday_unique=len(stats["yesterday_unique"]),
        current_online=len(stats["current_online"]),
        monthly_views=stats["monthly_views"],
        monthly_unique=len(stats["monthly_unique"]),
        top_pages=sorted(stats["top_pages"].items(), key=lambda x: -x[1])[:15],
        top_bots=sorted(stats["top_bots"].items(), key=lambda x: -x[1])[:10],
        daily_views=sorted(stats["daily_views"].items()),
        total_users=User.query.count(),
        total_listings=Listing.query.count(),
    )
