"""Gowesan v2 — App Factory"""
import os
import logging
from logging.handlers import RotatingFileHandler

from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix
import redis as redis_lib

from app.config import config_map
from app.extensions import db, login_manager, migrate, limiter, cache


def create_app(config_name=None):
    """Application factory — creates and configures the Flask app."""
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "development")

    flask_app = Flask(__name__)
    flask_app.config.from_object(config_map.get(config_name, config_map["default"]))
    flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Initialize extensions
    db.init_app(flask_app)
    login_manager.init_app(flask_app)
    migrate.init_app(flask_app, db)
    limiter.init_app(flask_app)
    cache.init_app(flask_app, config={"CACHE_TYPE": "RedisCache", "CACHE_REDIS_URL": flask_app.config["REDIS_URL"]})

    # Setup structured logging
    setup_logging(flask_app)

    # Register blueprints
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.listing import listing_bp
    from app.routes.event import event_bp
    from app.routes.place import place_bp
    from app.routes.article import article_bp
    from app.routes.community import community_bp
    from app.routes.suggestion import suggestion_bp
    from app.routes.admin import admin_bp

    flask_app.register_blueprint(main_bp)
    flask_app.register_blueprint(auth_bp, url_prefix="/auth")
    flask_app.register_blueprint(listing_bp, url_prefix="/listings")
    flask_app.register_blueprint(event_bp, url_prefix="/events")
    flask_app.register_blueprint(place_bp, url_prefix="/places")
    flask_app.register_blueprint(article_bp, url_prefix="/articles")
    flask_app.register_blueprint(community_bp, url_prefix="/communities")
    flask_app.register_blueprint(suggestion_bp)
    flask_app.register_blueprint(admin_bp, url_prefix="/admin")

    # Context processors
    @flask_app.context_processor
    def inject_globals():
        return {
            "app_name": flask_app.config["APP_NAME"],
            "app_url": flask_app.config["APP_URL"],
            "r2_public_url": flask_app.config["R2_PUBLIC_URL"],
            "str": str,
            "len": len,
        }
    
    # Jinja2 filters & globals
    flask_app.jinja_env.filters["int"] = int
    flask_app.jinja_env.filters["float"] = float
    flask_app.jinja_env.globals["int"] = int
    flask_app.jinja_env.globals["round"] = round
    flask_app.jinja_env.globals["str"] = str

    # Price formatter — Indonesian style (dots as thousands separator)
    def format_price(value):
        try:
            return f"{int(value):,}".replace(",", ".")
        except (ValueError, TypeError):
            return "0"
    flask_app.jinja_env.filters["price"] = format_price

    # WhatsApp link formatter — convert local Indo number to international
    def wa_phone(value):
        if not value:
            return ""
        num = str(value).replace(" ", "").replace("-", "").replace("+", "")
        if num.startswith("0"):
            num = "62" + num[1:]
        elif not num.startswith("62"):
            num = "62" + num
        return num
    flask_app.jinja_env.filters["wa_phone"] = wa_phone

    # Health check endpoint (exempt from rate limiting)
    @limiter.exempt
    # WIB timezone filter (UTC+7 for Indonesia Western Time)
    @flask_app.template_filter("to_wib")
    def to_wib(dt):
        if dt is None:
            return "-"
        from datetime import timedelta, timezone as dt_timezone
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=dt_timezone.utc)
        wib = dt + timedelta(hours=7)
        return wib.strftime("%d %b %Y %H:%M") + " WIB"

    @flask_app.route("/health")
    def health():
        return jsonify({"status": "ok", "service": "gowesan"})

    # Error handlers
    @flask_app.errorhandler(404)
    def not_found(e):
        if is_api_request():
            return jsonify({"error": "Not found"}), 404
        return render_template("errors/404.html"), 404

    @flask_app.errorhandler(500)
    def server_error(e):
        flask_app.logger.error(f"500 error: {e}")
        if is_api_request():
            return jsonify({"error": "Internal server error"}), 500
        return render_template("errors/500.html"), 500

    @flask_app.errorhandler(429)
    def too_many_requests(e):
        return jsonify({"error": "Terlalu banyak permintaan. Coba lagi nanti."}), 429

    # Disable caching for development (avoids stale HTML/CSS/JS)
    @flask_app.after_request
    def no_cache(response):
        """Prevent browser caching for fresh content."""
        if not request.path.startswith("/static/"):  # keep static files cached
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    # Import models so Alembic can detect them
    with flask_app.app_context():
        import app.models  # noqa: F401

    return flask_app


def is_api_request():
    """Detect if request expects JSON response."""
    from flask import request
    return request.path.startswith("/api/") or request.headers.get("Accept") == "application/json"


def setup_logging(app):
    """Configure structured JSON logging."""
    if not app.debug and not os.path.exists("logs"):
        os.mkdir("logs")
    if not app.debug:
        file_handler = RotatingFileHandler("logs/gowesan.log", maxBytes=10240, backupCount=10)
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
        ))
        file_handler.setLevel(logging.INFO)
        app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)
    app.logger.info("Gowesan startup")
