"""Suggestion / Saran routes."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user

from app.extensions import db
from app.models.suggestion import Suggestion
from app.services.r2 import upload_to_r2, get_allowed_folder
from app.middleware import admin_required

suggestion_bp = Blueprint("suggestion", __name__)


@suggestion_bp.route("/saran", methods=["GET", "POST"])
def create_suggestion():
    """Form saran — accessible from dashboard tab or standalone page."""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        city = request.form.get("city", "").strip()
        wa_number = request.form.get("wa_number", "").strip()
        photo = request.files.get("photo")

        if not name:
            flash("Nama harus diisi.", "warning")
            if current_user.is_authenticated:
                return redirect(url_for("auth.dashboard", tab="saran"))
            return render_template("suggestion/create.html")
        if not description:
            flash("Deskripsi saran harus diisi.", "warning")
            if current_user.is_authenticated:
                return redirect(url_for("auth.dashboard", tab="saran"))
            return render_template("suggestion/create.html")

        photo_url = None
        if photo and photo.filename:
            photo_url = upload_to_r2(photo, get_allowed_folder("suggestion"))

        suggestion = Suggestion(
            user_id=current_user.id if current_user.is_authenticated else None,
            name=name,
            description=description,
            photo=photo_url,
            city=city or None,
            wa_number=wa_number or None,
        )
        db.session.add(suggestion)
        db.session.commit()
        flash("Terima kasih! Saran Anda sudah kami terima.", "success")
        if current_user.is_authenticated:
            return redirect(url_for("auth.dashboard", tab="saran"))
        return redirect(url_for("suggestion.create_suggestion"))

    # Pre-fill name for logged-in users
    name = current_user.display_name if current_user.is_authenticated else ""
    return render_template("suggestion/create.html", name=name)


# ── Admin API ──

@suggestion_bp.route("/api/admin/suggestions")
@admin_required
def api_admin_suggestions():
    suggestions = Suggestion.query.order_by(db.desc("created_at")).all()
    return jsonify({"suggestions": [s.to_dict() for s in suggestions]})


@suggestion_bp.route("/api/admin/suggestions/<suggestion_id>/status", methods=["PUT"])
@admin_required
def api_update_suggestion_status(suggestion_id):
    suggestion = Suggestion.query.get_or_404(suggestion_id)
    data = request.get_json() or {}
    new_status = data.get("status", "dibaca")
    if new_status not in ("baru", "dibaca", "ditindaklanjuti"):
        return jsonify({"error": "Status tidak valid"}), 400
    suggestion.status = new_status
    db.session.commit()
    return jsonify({"success": True})
