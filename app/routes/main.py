"""Main routes — homepage, search, static pages, PWA/TWA."""
from flask import Blueprint, render_template, request, jsonify, current_app, url_for, send_from_directory
from sqlalchemy import or_

from app.extensions import db, cache
from app.models.listing import Listing
from app.models.event import Event
from app.models.place import Place
from app.models.article import Article
from app.models.community import Community

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Landing page with recent listings, events, places."""
    recent_listings = (
        Listing.query.filter_by(status="published")
        .order_by(db.desc("published_at"))
        .limit(4)
        .all()
    )
    upcoming_events = (
        Event.query.filter(Event.status.in_(["open", "full"]))
        .order_by(Event.start_date.asc())
        .limit(4)
        .all()
    )
    recent_places = (
        Place.query.filter_by(status="published", approval_status="approved")
        .order_by(db.desc("created_at"))
        .limit(4)
        .all()
    )
    recent_articles = (
        Article.query.filter_by(status="published")
        .order_by(db.desc("created_at"))
        .limit(4)
        .all()
    )
    recent_communities = (
        Community.query.filter_by(is_public=True)
        .order_by(db.desc("created_at"))
        .limit(4)
        .all()
    )

    return render_template(
        "index.html",
        listings=recent_listings,
        events=upcoming_events,
        places=recent_places,
        articles=recent_articles,
        communities=recent_communities,
    )


@main_bp.route("/search")
@cache.cached(timeout=120, query_string=True)
def search():
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]

    if not q:
        return render_template("search.html", results=None, query="")

    listings = Listing.query.filter(
        Listing.status == "published",
        or_(
            Listing.title.ilike(f"%{q}%"),
            Listing.description.ilike(f"%{q}%"),
        ),
    ).order_by(db.desc("published_at")).paginate(page=page, per_page=per_page, error_out=False)

    places = Place.query.filter(
        Place.status == "published",
        Place.approval_status == "approved",
        or_(
            Place.title.ilike(f"%{q}%"),
            Place.description.ilike(f"%{q}%"),
        ),
    ).order_by(db.desc("created_at")).paginate(page=page, per_page=per_page, error_out=False)

    articles = Article.query.filter(
        Article.status == "published",
        or_(
            Article.title.ilike(f"%{q}%"),
            Article.content.ilike(f"%{q}%"),
        ),
    ).order_by(db.desc("created_at")).paginate(page=page, per_page=per_page, error_out=False)

    events = Event.query.filter(
        Event.status == "open",
        or_(
            Event.title.ilike(f"%{q}%"),
            Event.city.ilike(f"%{q}%"),
            Event.description.ilike(f"%{q}%"),
        ),
    ).order_by(Event.start_date.desc()).all()

    tab = request.args.get("tab", "listings")

    listing_results = listings.items
    place_results = places.items
    article_results = articles.items
    event_results = events
    total_results = listings.total + places.total + articles.total + len(events)

    return render_template(
        "search.html",
        query=q,
        listing_results=listing_results,
        place_results=place_results,
        article_results=article_results,
        event_results=event_results,
        total_results=total_results,
    )


@main_bp.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    if not q or len(q) < 2:
        return jsonify({"listings": [], "places": [], "articles": []})

    listings = (
        Listing.query.filter(Listing.status == "published", Listing.title.ilike(f"%{q}%"))
        .limit(10)
        .all()
    )
    places = (
        Place.query.filter(Place.status == "published", Place.approval_status == "approved", Place.title.ilike(f"%{q}%"))
        .limit(5)
        .all()
    )
    articles = (
        Article.query.filter(Article.status == "published", Article.title.ilike(f"%{q}%"))
        .limit(5)
        .all()
    )

    return jsonify({
        "listings": [l.to_dict() for l in listings],
        "places": [p.to_dict() for p in places],
        "articles": [a.to_dict() for a in articles],
    })


# ── PWA / TWA routes ──

@main_bp.route("/manifest.json")
def manifest():
    """Serve PWA manifest (required for TWA)."""
    return send_from_directory("static", "manifest.json", mimetype="application/manifest+json")


@main_bp.route("/sw.js")
def service_worker():
    """Serve service worker JS at root (required scope)."""
    return send_from_directory("static", "sw.js", mimetype="application/javascript")


@main_bp.route("/offline")
def offline():
    """Offline fallback page."""
    return render_template("offline.html")

@main_bp.route("/.well-known/assetlinks.json")
def assetlinks():
    """Digital Asset Links for TWA (hides Chrome address bar on Android)."""
    return send_from_directory("static/.well-known", "assetlinks.json", mimetype="application/json")

