"""Authentication & authorization guards."""
from functools import wraps
from flask import redirect, url_for, flash, request, jsonify
from flask_login import current_user


def verified_required(f):
    """Require WhatsApp-verified user (for marketplace)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Login diperlukan"}), 401
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("auth.login", next=request.url))
        if not current_user.phone_verified:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Verifikasi WhatsApp diperlukan", "redirect": "/profile"}), 403
            flash("Anda perlu verifikasi WhatsApp untuk membuat listing. Silakan isi di halaman profil.", "warning")
            return redirect(url_for("auth.profile"))
        return f(*args, **kwargs)
    return decorated


def contributor_required(f):
    """Require contributor role (for articles)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("auth.login"))
        if not current_user.is_contributor:
            flash("Anda perlu mendaftar sebagai kontributor untuk menulis artikel.", "warning")
            return redirect(url_for("auth.profile"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    """Require admin role."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Login diperlukan"}), 401
            return redirect(url_for("auth.login"))
        if not current_user.is_admin:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Akses ditolak — admin only"}), 403
            flash("Akses ditolak. Halaman ini hanya untuk admin.", "danger")
            return redirect(url_for("auth.profile"))
        return f(*args, **kwargs)
    return decorated


def api_or_html(f):
    """Route handler that returns JSON for API paths, HTML otherwise."""
    @wraps(f)
    def decorated(*args, **kwargs):
        is_api = request.path.startswith("/api/")
        result = f(*args, **kwargs)
        if is_api and isinstance(result, dict):
            return jsonify(result)
        elif isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], dict):
            return jsonify(result[0]), result[1]
        return result
    return decorated
